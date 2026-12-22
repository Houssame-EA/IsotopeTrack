"""A Batch Windows node copies its windows' particles once for all it feeds."""

from __future__ import annotations

import copy

import pytest

from core.model import note_particles_changed
from tests.test_batch_kept_windows import app  # noqa: F401
from tests.test_canvas_memory import particles
from widget import canvas_widgets as cw


class Window:
    """An open main window as the batch sees it."""

    def __init__(self, number, samples):
        self.window_number = number
        self._project_filepath = f"/x/P{number}.itproj"
        self.selected_isotopes = {"Fe": [55.9349]}
        self.data_by_sample = {s: {} for s in samples}
        self.sample_particle_data = {s: particles(50, s, number + i) for i, s in enumerate(samples)}
        self.sample_mean_signal = {}


@pytest.fixture
def batch(app, monkeypatch):  # noqa: F811
    """A batch over two windows, and the list of windows that are open."""
    windows = [Window(1, ["a1", "a2"]), Window(2, ["b1"])]
    monkeypatch.setattr(cw, "_collect_main_windows", lambda: list(windows))
    monkeypatch.setattr(cw, "_sample_concentration_meta", lambda w, s: None)
    node = cw.BatchSampleSelectorNode()
    node.selected_windows = list(windows)
    return node, windows


def sent(node):
    return node.get_output_data()["particle_data"]


def test_every_node_gets_the_same_particles(batch):
    node, windows = batch
    held = sent(node)
    assert len(held) == 150 and sent(node) is held
    assert held[0] is not windows[0].sample_particle_data["a1"][0]
    assert {p["source_sample"] for p in held} == {"a1 [W1 (P1)]", "a2 [W1 (P1)]", "b1 [W2 (P2)]"}


def test_a_new_detection_copies_only_that_window_again(batch):
    node, windows = batch
    held = sent(node)
    windows[1].sample_particle_data["b1"] = particles(20, "b1", 9)
    new = sent(node)
    assert len(new) == 120
    assert all(a is b for a, b in zip(held[:100], new))


def test_new_values_in_the_same_particles_are_seen(batch):
    node, windows = batch
    held = sent(node)
    windows[0].sample_particle_data["a1"][0]["totals"] = {"mass": 5.0}
    note_particles_changed()
    new = sent(node)
    assert new is not held and new[0]["totals"] == {"mass": 5.0}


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
    assert sorted(id(p) for p in again) == sorted(id(p) for p in held)


def test_grouping_does_not_rename_the_batch_s_particles(batch):
    """Multi-Sample without chosen isotopes used to write into the batch itself."""
    node, _ = batch
    data = node.get_output_data()
    before = copy.deepcopy(list(data["particle_data"]))
    multi = cw.MultipleSampleSelectorNode(None)
    multi.process_data(data)
    multi.selected_samples = data["sample_names"]
    multi.sample_config = {s: {"included": True, "sum_group": "All", "custom_name": s}
                           for s in data["sample_names"]}
    out = multi.get_output_data()["particle_data"]
    assert {p["source_sample"] for p in out} == {"All"}
    assert list(data["particle_data"]) == before
