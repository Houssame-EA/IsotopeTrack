"""The canvas sample nodes send the same particles from dictionaries or tables."""

import gc

import pytest
from PySide6.QtWidgets import QApplication

from core.model import ParticleTable
from results import particle_reader as reader
from tests.test_canvas_memory import LABELS, particles
from widget import canvas_widgets as cw

SAMPLES = ["A", "B", "C"]


class Window:
    """An open main window as the sample nodes see it."""

    def __init__(self, store, number=1):
        self.window_number = number
        self._project_filepath = f"/x/P{number}.itproj"
        self.selected_isotopes = {}
        self.data_by_sample = {s: {} for s in SAMPLES}
        self.sample_mean_signal = {}
        self.sample_particle_data = {}
        for i, sample in enumerate(SAMPLES):
            mine = particles(80, sample, number * 10 + i)
            mine[0]["elements"][LABELS[0]] = 0.0
            mine[1]["element_mass_fg"] = {}
            del mine[2]["source_sample"]
            self.sample_particle_data[sample] = store(mine)


@pytest.fixture(autouse=True)
def app(monkeypatch):
    monkeypatch.setattr(cw, "_sample_concentration_meta", lambda w, s: {"volume_ml": 1.0})
    return QApplication.instance() or QApplication([])


def _plain(data):
    """What a node sent, with its particles as dictionaries."""
    held = data["particle_data"]
    held = held.to_dicts() if isinstance(held, ParticleTable) else list(held)
    return {**data, "particle_data": held, "parent_window": None}


def _both(make):
    """What a node sends for each way of storing the particles."""
    from_dicts, from_table = make(list), make(ParticleTable.from_dicts)
    assert isinstance(from_table["particle_data"], ParticleTable)
    assert from_dicts["particle_data"]
    return _plain(from_dicts), _plain(from_table)


@pytest.mark.parametrize("labels", [[], LABELS[:1], LABELS])
@pytest.mark.parametrize("summed", [False, True])
def test_single_sample(labels, summed):
    def make(store):
        node = cw.SampleSelectorNode(Window(store))
        node.selected_sample = "A"
        node.selected_isotopes = [{"label": e} for e in labels]
        node.sum_replicates, node.replicate_samples = summed, ["A", "B"] if summed else []
        return node.get_output_data()
    a, b = _both(make)
    assert a == b


def _multi(window, groups, labels, batch=None):
    node = cw.MultipleSampleSelectorNode(window)
    names = SAMPLES
    if batch is not None:
        node.process_data(batch)
        names = batch["sample_names"]
    node.selected_samples = names
    node.selected_isotopes = [{"label": e} for e in labels]
    node.sample_config = {s: {"included": True, "sum_group": g, "custom_name": s}
                          for s, g in zip(names, groups * len(names))}
    return node


@pytest.mark.parametrize("labels", [[], LABELS[:1]])
@pytest.mark.parametrize("groups", [[""], ["", "G", "G"]])
def test_multi_sample_alone_or_behind_a_batch(monkeypatch, labels, groups):
    a, b = _both(lambda store: _multi(Window(store), groups, labels).get_output_data())
    assert a == b

    def behind_a_batch(store):
        windows = [Window(store, 1), Window(store, 2)]
        monkeypatch.setattr(cw, "_collect_main_windows", lambda: windows)
        batch = cw.BatchSampleSelectorNode()
        batch.selected_windows = list(windows)
        return _multi(None, groups, labels, batch.get_output_data()).get_output_data()
    a, b = _both(behind_a_batch)
    assert a == b


def test_batch_and_its_saved_copy(monkeypatch):
    """A batch, the parts it is split into when reopened, and the particle counts."""
    seen = []
    for store in (list, ParticleTable.from_dicts):
        windows = [Window(store, 1), Window(store, 2)]
        monkeypatch.setattr(cw, "_collect_main_windows", lambda w=windows: w)
        node = cw.BatchSampleSelectorNode()
        node.selected_windows = list(windows)
        out = node.get_output_data()
        assert node.get_output_data()["particle_data"] is out["particle_data"]
        parts = node.split_snapshot(out)
        names = out["sample_names"] + ["missing"]
        seen.append((_plain(out),
                     {k: reader.particle_values(p["particles"], "start_time")
                      for k, p in parts.items()},
                     cw.sample_particle_counts(None, names, out["particle_data"])))
    assert seen[0] == seen[1] and len(seen[0][1]) == 2


def test_a_table_is_shared_and_freed():
    """Every figure gets the same table, which is let go once none uses it."""
    window = Window(ParticleTable.from_dicts)
    node = _multi(window, [""], LABELS[:2])
    held = node.get_output_data()["particle_data"]
    assert node.get_output_data()["particle_data"] is held
    window.sample_particle_data["A"] = ParticleTable.from_dicts(particles(5, "A", 1))
    new = node.get_output_data()["particle_data"]
    assert new is not held
    del held, new
    gc.collect()
    assert node._shared is None
