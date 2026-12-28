"""A Batch Windows node copies its windows' particles once for all it feeds."""

from __future__ import annotations

import pytest

from core.model import ParticleTable
from tests.test_batch_kept_windows import app  # noqa: F401
from tests.test_canvas_memory import particles
from results.canvas import batch as batch_module, batch_dialog, samples, selector_items, selectors


def table(count, sample, seed):
    """Particles of one sample."""
    return ParticleTable.from_dicts(particles(count, sample, seed))


class Window:
    """An open main window as the batch sees it."""

    def __init__(self, number, samples):
        self.window_number = number
        self._project_filepath = f"/x/P{number}.itproj"
        self.selected_isotopes = {"Fe": [55.9349]}
        self.data_by_sample = {s: {} for s in samples}
        self.sample_particle_data = {
            s: table(50, s, number + i) for i, s in enumerate(samples)}
        self.sample_mean_signal = {}


@pytest.fixture
def batch(app, monkeypatch):  # noqa: F811
    """A batch over two windows, and the list of windows that are open."""
    windows = [Window(1, ["a1", "a2"]), Window(2, ["b1"])]
    monkeypatch.setattr(samples, "main_windows", lambda: list(windows))
    monkeypatch.setattr(batch_module, "main_windows", lambda: list(windows))
    monkeypatch.setattr(batch_dialog, "main_windows", lambda: list(windows))
    monkeypatch.setattr(selector_items, "main_windows", lambda: list(windows))
    monkeypatch.setattr(selectors, "concentration_meta_of", lambda w, s: None)
    monkeypatch.setattr(batch_module, "concentration_meta_of", lambda w, s: None)
    node = batch_module.BatchSampleSelectorNode()
    node.selected_windows = list(windows)
    return node, windows


def sent(node):
    return node.get_output_data()["particle_data"]


def test_every_node_gets_the_same_particles(batch):
    node, windows = batch
    held = sent(node)
    assert len(held) == 150 and sent(node) is held
    assert set(windows[0].sample_particle_data["a1"].values("source_sample")) == {"a1"}
    assert set(held.values("source_sample")) == {"a1 [W1 (P1)]", "a2 [W1 (P1)]", "b1 [W2 (P2)]"}


def test_a_new_detection_copies_only_that_window_again(batch):
    node, windows = batch
    held = sent(node)
    first = node._window_parts[id(windows[0])]["particles"]
    windows[1].sample_particle_data["b1"] = table(20, "b1", 9)
    new = sent(node)
    assert len(new) == 120 and new.to_dicts()[:100] == held.to_dicts()[:100]
    assert node._window_parts[id(windows[0])]["particles"] is first


def test_new_values_of_the_same_particles_are_seen(batch):
    node, windows = batch
    held = sent(node)
    mine = windows[0].sample_particle_data
    mine["a1"] = mine["a1"].multiplied({"element_mass_fg": 2.0}, {})
    new = sent(node)
    assert new is not held
    assert new.matrix("element_mass_fg")[:50].tolist() == (
        held.matrix("element_mass_fg")[:50] * 2).tolist()


def test_removed_samples_and_windows_are_seen(batch):
    node, windows = batch
    held = sent(node)
    del windows[0].data_by_sample["a2"]
    assert len(sent(node)) == 100
    node.apply_selection([windows[1]], [])
    assert len(sent(node)) == 50 and len(held) == 150


def test_a_closed_window_keeps_its_last_particles(batch):
    node, windows = batch
    held = sent(node)
    windows.pop()
    again = sent(node)
    assert len(again) == 150
    assert "taken_from" not in node.kept_parts()["W2 (P2)"]
    assert sorted(again.values("start_time")) == sorted(held.values("start_time"))


def test_grouping_does_not_rename_the_batch_s_particles(batch):
    """Multi-Sample without chosen isotopes used to write into the batch itself."""
    node, _ = batch
    data = node.get_output_data()
    before = data["particle_data"].to_dicts()
    multi = selectors.MultipleSampleSelectorNode(None)
    multi.process_data(data)
    multi.selected_samples = data["sample_names"]
    multi.sample_config = {s: {"included": True, "sum_group": "All", "custom_name": s}
                           for s in data["sample_names"]}
    out = multi.get_output_data()["particle_data"]
    assert set(out.values("source_sample")) == {"All"}
    assert data["particle_data"].to_dicts() == before
