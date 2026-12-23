"""Figures fed by one sample node share its particles, and never show old ones."""

from __future__ import annotations

import copy
import gc
import pickle

import pytest
from PySide6.QtWidgets import QApplication

from core.model import note_particles_changed
from tests.test_canvas_memory import LABELS, canvas, particles, plot_on  # noqa: F401
from widget.canvas_widgets import MultipleSampleSelectorNode, SampleSelectorNode, SharedParticles

ISOTOPES = [{"label": lab, "symbol": lab[2:], "mass": float(lab[:2]), "key": lab} for lab in LABELS]


class Window:
    """The main window as the sample nodes see it."""

    def __init__(self):
        self.sample_particle_data = {s: particles(200, s, i) for i, s in enumerate("ABC")}
        self.data_by_sample = {}
        self.sample_mean_signal = {}


def single(window):
    """A Single Sample node on sample A."""
    node = SampleSelectorNode(window)
    node.selected_sample = "A"
    node.selected_isotopes = ISOTOPES[:2]
    return node


def multi(window):
    """A Multi-Sample node on samples A and B."""
    node = MultipleSampleSelectorNode(window)
    node.selected_samples = ["A", "B"]
    node.sample_config = {s: {"included": s != "C", "sum_group": "", "custom_name": s} for s in "ABC"}
    node.selected_isotopes = ISOTOPES[:2]
    return node


def batch(count=100, factor=1.0):
    """What a Batch Windows node sends."""
    plist = particles(count, "A", 5) + particles(count, "B", 6)
    for p in plist:
        p["elements"] = {k: v * factor for k, v in p["elements"].items()}
    return {"type": "batch_sample_list", "sample_names": ["A", "B"], "particle_data": plist}


def sent(node):
    """The particles a node sends out."""
    return node.get_output_data()["particle_data"]


@pytest.fixture(params=[single, multi])
def node(request):
    QApplication.instance() or QApplication([])
    return request.param(Window())


def test_figures_share_the_same_particles(canvas):
    app, sc, source, owner, factories = canvas
    plots = [plot_on(sc, source, factories, owner, kind, x=400 + 100 * i)
             for i, kind in enumerate(("histogram_plot", "heatmap_plot", "correlation_plot"))]
    app.processEvents()
    first = plots[0].input_data["particle_data"]
    assert len(first) > 0
    assert all(p.input_data["particle_data"] is first for p in plots[1:])


def test_nothing_changed_gives_the_same_particles(node):
    held = sent(node)
    assert sent(node) is held


def test_new_detection_is_seen(node):
    old = sent(node)
    node.parent_window.sample_particle_data["A"] = particles(200, "A", 99)
    new = sent(node)
    assert new is not old and new != old


def test_removed_sample_is_seen(node):
    old = sent(node)
    node.parent_window.sample_particle_data["A"] = []
    out = node.get_output_data()
    assert out is None or len(out["particle_data"]) < len(old)


def test_new_calibration_is_seen(node):
    old = sent(node)
    before = old[0]["element_mass_fg"]
    for p in node.parent_window.sample_particle_data["A"]:
        for label in p["element_mass_fg"]:
            p["element_mass_fg"][label] *= 2
    note_particles_changed()
    after = sent(node)[0]["element_mass_fg"]
    assert after == {k: v * 2 for k, v in before.items()}


def test_mass_calculation_reports_the_change():
    import mainwindow
    from core.model import particles_revision

    class Cancelled:
        def setValue(self, _):
            pass

        def wasCanceled(self):
            return True

    before = particles_revision()
    win = mainwindow.MainWindow.__new__(mainwindow.MainWindow)
    mainwindow.MainWindow._calculate_mass_data_optimized(win, [{"elements": {}}], {}, "A", Cancelled())
    assert particles_revision() == before + 1


def test_other_isotopes_are_seen(node):
    old = sent(node)
    node.selected_isotopes = ISOTOPES[2:]
    new = sent(node)
    assert new is not old
    assert {label for p in new for label in p["elements"]} == {LABELS[2]}


def test_another_sample_is_seen():
    QApplication.instance() or QApplication([])
    node = single(Window())
    old = sent(node)
    node.selected_sample = "B"
    assert sent(node) != old
    node.replicate_samples, node.sum_replicates = ["A", "B"], True
    assert {p["source_sample"] for p in sent(node)} == {"A", "B"}


def test_summing_samples_into_a_group_is_seen():
    QApplication.instance() or QApplication([])
    node = multi(Window())
    old = sent(node)
    assert {p["source_sample"] for p in old} == {"A", "B"}
    for s in "AB":
        node.sample_config[s]["sum_group"] = "Both"
    assert {p["source_sample"] for p in sent(node)} == {"Both"}


def test_new_batch_is_seen(node):
    node.process_data(batch())
    old = sent(node)
    node.process_data(batch(factor=3.0))
    assert sent(node) != old


def test_the_node_does_not_keep_unused_particles_alive(node):
    held = sent(node)
    remembered = node._shared[0]
    assert remembered() is held
    del held
    gc.collect()
    assert remembered() is None and node._shared is None


def test_saved_and_copied_as_a_plain_list(node):
    held = sent(node)
    assert type(held) is SharedParticles
    for again in (pickle.loads(pickle.dumps(held)), copy.deepcopy(held)):
        assert type(again) is list and again == list(held)


def test_no_figure_changes_the_shared_particles(canvas):
    """Every node of the palette can receive them without altering them."""
    app, sc, source, owner, factories = canvas
    shared = source.get_output_data()["particle_data"]
    original = copy.deepcopy(shared)
    for i, kind in enumerate(factories):
        if "selector" in kind:
            continue
        node = factories[kind](owner)
        if hasattr(node, "process_data"):
            plot_on(sc, source, factories, owner, kind, x=400 + 50 * i)
            app.processEvents()
    for node in list(sc.workflow_nodes):
        if node is not source and hasattr(node, "get_output_data"):
            node.get_output_data()
    assert source.get_output_data()["particle_data"] is shared
    assert list(shared) == original


def test_filter_keeps_only_positive_values_of_chosen_isotopes(node):
    """0, negative and NaN values are left out; a field that was there stays."""
    chosen, other = LABELS[0], LABELS[2]
    source = [
        {"elements": {chosen: 5.0, other: 9.0}, "element_mass_fg": {chosen: float("nan"), other: 1.0},
         "particle_mass_fg": {}, "start_time": 1.0},
        {"elements": {chosen: 0.0, other: 9.0}},
        {"elements": {chosen: float("nan")}},
        {"elements": {chosen: -2.0}},
        {"start_time": 2.0},
    ]
    before = copy.deepcopy(source[0]["elements"])
    assert node._filter(source) == [
        {"elements": {chosen: 5.0}, "element_mass_fg": {}, "particle_mass_fg": {}, "start_time": 1.0}]
    assert source[0]["elements"] == before


def test_garbage_collection_is_back_on_even_after_an_error(node):
    assert gc.isenabled()
    held = sent(node)
    assert gc.isenabled() and held
    node.parent_window.sample_particle_data["A"] = [{"elements": {LABELS[0]: "not a number"}}]
    with pytest.raises(TypeError):
        node.get_output_data()
    assert gc.isenabled()


def test_a_batch_is_split_into_its_samples():
    QApplication.instance() or QApplication([])
    node = multi(Window())
    data = batch()
    node.process_data(data)
    held = node._raw_particles(["B", "missing", "A"])
    assert {s: len(p) for s, p in held.items()} == {"B": 100, "missing": 0, "A": 100}
    assert all(p["source_sample"] == s for s, plist in held.items() for p in plist)
    assert node.get_output_data()["total_particles"] == 200
