"""The canvas sample nodes send the particles of the chosen samples and isotopes."""

import gc

import pytest
from PySide6.QtWidgets import QApplication

from core.model import ParticleTable
from results import particle_reader as reader
from tests import one_by_one
from tests.test_canvas_memory import LABELS, particles
from results.canvas import batch as batch_module, batch_dialog, samples, selector_items, selectors
from results.canvas.samples import window_label

SAMPLES = ["A", "B", "C"]


class Window:
    """An open main window as the sample nodes see it."""

    def __init__(self, number=1):
        self.window_number = number
        self._project_filepath = f"/x/P{number}.itproj"
        self.selected_isotopes = {}
        self.data_by_sample = {s: {} for s in SAMPLES}
        self.sample_mean_signal = {}
        self.held = {}
        for i, sample in enumerate(SAMPLES):
            mine = self.held[sample] = particles(80, sample, number * 10 + i)
            mine[0]["elements"][LABELS[0]] = 0.0
            mine[1]["element_mass_fg"] = {}
            del mine[2]["source_sample"]
        self.sample_particle_data = {
            s: ParticleTable.from_dicts(mine) for s, mine in self.held.items()}


@pytest.fixture(autouse=True)
def app(monkeypatch):
    monkeypatch.setattr(selectors, "concentration_meta_of", lambda w, s: {"volume_ml": 1.0})
    monkeypatch.setattr(batch_module, "concentration_meta_of", lambda w, s: {"volume_ml": 1.0})
    return QApplication.instance() or QApplication([])


@pytest.mark.parametrize("labels", [[], LABELS[:1], LABELS])
def test_single_sample(labels):
    window = Window()
    node = selectors.SampleSelectorNode(window)
    node.selected_sample = "A"
    node.selected_isotopes = [{"label": e} for e in labels]
    sent = node.get_output_data()["particle_data"].to_dicts()
    held = window.held["A"]
    assert sent == (one_by_one.keep_isotopes(held, labels, above_zero=True) if labels else held)


@pytest.mark.parametrize("labels", [[], LABELS[:1]])
def test_single_sample_with_replicates_summed(labels):
    window = Window()
    node = selectors.SampleSelectorNode(window)
    node.selected_sample, node.sum_replicates = "A", True
    node.replicate_samples = ["A", "B"]
    node.selected_isotopes = [{"label": e} for e in labels]
    sent = node.get_output_data()["particle_data"].to_dicts()
    held = [{"original_sample": s, "source_sample": s, **p} for s in "AB" for p in window.held[s]]
    assert sent == (one_by_one.keep_isotopes(held, labels, above_zero=True) if labels else held)


def _multi(window, groups, labels, batch=None):
    node = selectors.MultipleSampleSelectorNode(window)
    names = SAMPLES
    if batch is not None:
        node.process_data(batch)
        names = batch["sample_names"]
    node.selected_samples = names
    node.selected_isotopes = [{"label": e} for e in labels]
    node.sample_config = {s: {"included": True, "sum_group": g, "custom_name": s}
                          for s, g in zip(names, groups * len(names))}
    return node


def _shown(sent):
    """What tells the particles of a node apart."""
    return [(p["start_time"], p["elements"], p["source_sample"], p["original_sample"])
            for p in sent["particle_data"].to_dicts()]


@pytest.mark.parametrize("labels", [[], LABELS[:1]])
@pytest.mark.parametrize("groups", [[""], ["", "G", "G"]])
@pytest.mark.parametrize("batched", [False, True])
def test_multi_sample_alone_or_behind_a_batch(monkeypatch, labels, groups, batched):
    windows = [Window(1), Window(2)]
    if batched:
        monkeypatch.setattr(samples, "main_windows", lambda: windows)
        monkeypatch.setattr(batch_module, "main_windows", lambda: windows)
        monkeypatch.setattr(batch_dialog, "main_windows", lambda: windows)
        monkeypatch.setattr(selector_items, "main_windows", lambda: windows)
        batch = batch_module.BatchSampleSelectorNode()
        batch.selected_windows = list(windows)
        sent = _multi(None, groups, labels, batch.get_output_data())
        held = [(f"{s} [{window_label(w)}]", w.held[s]) for w in windows for s in SAMPLES]
    else:
        sent = _multi(windows[0], groups, labels)
        held = list(windows[0].held.items())
    shown = {name: group or name for (name, _), group in zip(held, groups * len(held))}
    wanted = [(p["start_time"], p["elements"], shown[name],
               p.get("original_sample", name.split(" [")[0]))
              for wanted_name in dict.fromkeys(shown.values()) for name, mine in held
              if shown[name] == wanted_name
              for p in (one_by_one.keep_isotopes(mine, labels, above_zero=True)
                        if labels else mine)]
    assert sorted(map(repr, _shown(sent.get_output_data()))) == sorted(map(repr, wanted))


def test_batch_and_its_saved_copy(monkeypatch):
    """A batch, the parts it is split into when reopened, and the particle counts."""
    windows = [Window(1), Window(2)]
    monkeypatch.setattr(samples, "main_windows", lambda: windows)
    monkeypatch.setattr(batch_module, "main_windows", lambda: windows)
    monkeypatch.setattr(batch_dialog, "main_windows", lambda: windows)
    monkeypatch.setattr(selector_items, "main_windows", lambda: windows)
    node = batch_module.BatchSampleSelectorNode()
    node.selected_windows = list(windows)
    out = node.get_output_data()
    assert node.get_output_data()["particle_data"] is out["particle_data"]
    assert _shown(out) == [
        (p["start_time"], p["elements"], f"{s} [{window_label(w)}]", s)
        for w in windows for s in SAMPLES for p in w.held[s]]
    parts = node.split_snapshot(out)
    assert {k: reader.particle_values(part["particles"], "start_time")
            for k, part in parts.items()} == {
        window_label(w): [p["start_time"] for s in SAMPLES for p in w.held[s]]
        for w in windows}
    names = out["sample_names"] + ["missing"]
    assert samples.sample_particle_counts(None, names, out["particle_data"]) == {
        n: 0 if n == "missing" else 80 for n in names}


def test_a_table_is_shared_and_freed():
    """Every figure gets the same table, which is let go once none uses it."""
    window = Window()
    node = _multi(window, [""], LABELS[:2])
    held = node.get_output_data()["particle_data"]
    assert node.get_output_data()["particle_data"] is held
    window.sample_particle_data["A"] = ParticleTable.from_dicts(particles(5, "A", 1))
    new = node.get_output_data()["particle_data"]
    assert new is not held
    del held, new
    gc.collect()
    assert node._shared is None
