"""Numbered selector nodes, Insights searching one of them, and plots wired straight to it."""

from __future__ import annotations

import random

import pytest
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication, QMainWindow

from results.insights.context import gather_scope_data
from results.insights.scope import resolve_scope
from results.insights.suggestion import Suggestion
from results.insights.worker import SearchWorker


def particles(n, seed, shift=1.0):
    """Particles with Fe, Ti and Pb, Fe scaled by *shift*."""
    rng = random.Random(seed)
    out = []
    for i in range(n):
        fe = rng.lognormvariate(3, 0.5) * shift
        out.append({"elements": {"56Fe": fe, "48Ti": fe * 0.5, "208Pb": rng.lognormvariate(2, 0.4)},
                    "element_mass_fg": {"56Fe": fe * 0.01, "48Ti": fe * 0.005},
                    "start_time": i * 0.01, "end_time": i * 0.01 + 0.0005})
    return out


@pytest.fixture
def canvas():
    """A real canvas with a Multi-Sample node (two sum groups) and a Single Sample node."""
    app = QApplication.instance() or QApplication([])
    from results.canvas.kinds import NODE_KINDS
    from results.canvas.window import CanvasResultsDialog
    owner = QMainWindow()
    owner.sample_particle_data = {
        "A_1": particles(120, 1), "A_2": particles(120, 2),
        "B_1": particles(120, 3, 3.0), "B_2": particles(120, 4, 3.0), "C": particles(120, 5),
    }
    dlg = CanvasResultsDialog(owner)
    sc = dlg.canvas.scene
    multi = NODE_KINDS["multiple_sample_selector"](owner)
    multi.selected_samples = ["A_1", "A_2", "B_1", "B_2"]
    multi.sample_config = {s: {"included": True, "sum_group": s[0], "custom_name": s}
                           for s in multi.selected_samples}
    multi.selected_isotopes = [{"label": "56Fe"}, {"label": "48Ti"}]
    single = NODE_KINDS["sample_selector"](owner)
    single.selected_sample = "C"
    sc.add_node(multi, QPointF(300, 100))
    sc.add_node(single, QPointF(300, 400))
    app.processEvents()
    yield app, dlg, sc, multi, single, owner
    dlg.done(0)
    dlg.deleteLater()
    owner.deleteLater()


def test_selector_nodes_get_numbers_that_stay_put(canvas):
    """Numbers start at 1, survive removing a node, and fill the gap for the next one."""
    app, _dlg, sc, multi, single, owner = canvas
    from results.canvas.kinds import NODE_KINDS
    assert (multi.insights_number, single.insights_number) == (1, 2)
    third = NODE_KINDS["sample_selector"](owner)
    sc.add_node(third, QPointF(300, 700))
    assert third.insights_number == 3
    sc.delete_node(sc.node_items[multi])
    assert (single.insights_number, third.insights_number) == (2, 3)
    fourth = NODE_KINDS["multiple_sample_selector"](owner)
    sc.add_node(fourth, QPointF(300, 900))
    assert fourth.insights_number == 1
    plot = NODE_KINDS["histogram_plot"](owner)
    sc.add_node(plot, QPointF(600, 100))
    assert not getattr(plot, "insights_number", 0)


def test_saved_numbers_are_kept_and_clashes_resolved(canvas):
    """A node arriving with a free number keeps it; one clashing with another gets a new one."""
    _app, _dlg, sc, _multi, _single, owner = canvas
    from results.canvas.kinds import NODE_KINDS
    kept = NODE_KINDS["sample_selector"](owner)
    kept.insights_number = 7
    sc.add_node(kept, QPointF(0, 0))
    clash = NODE_KINDS["sample_selector"](owner)
    clash.insights_number = 7
    sc.add_node(clash, QPointF(0, 200))
    assert kept.insights_number == 7 and clash.insights_number == 3


def test_number_is_saved_with_the_project():
    """The project file keeps each node's number."""
    import inspect

    from save_export import project_manager as pm
    source = inspect.getsource(pm)
    assert source.count("'insights_number'") == 2


def test_scope_follows_one_node_with_its_groups_and_elements(canvas):
    """Node 1 is searched as it sends data on: two sum groups, two elements."""
    _app, _dlg, sc, multi, single, owner = canvas
    scope = resolve_scope(sc, owner, multi.insights_number)
    assert scope.origin == "node" and scope.node_number == 1
    assert scope.sample_names == ("A_1", "A_2", "B_1", "B_2")
    assert sorted(g.name for g in scope.groups) == ["A", "B"]
    assert scope.labels == ("56Fe", "48Ti")
    parts, _idx = gather_scope_data(sc, owner, scope)
    assert parts and parts.labels_with("elements") <= {"56Fe", "48Ti"}
    assert "208Pb" in owner.sample_particle_data["A_1"][0]["elements"]
    other = resolve_scope(sc, owner, single.insights_number)
    assert other.sample_names == ("C",) and other.labels == ()
    assert resolve_scope(sc, owner, 99).origin == "canvas"


@pytest.fixture
def panel(canvas):
    """The Insights panel on that canvas, searching synchronously."""
    app, _dlg, sc, multi, single, owner = canvas
    from results.insights.panel.main import InsightsPanel
    p = InsightsPanel(sc, owner)
    p._poll.stop()
    yield p
    p._teardown()
    p.deleteLater()


def test_panel_searches_all_nodes_until_told_otherwise(canvas, panel):
    """Every node is searched first; picking 1, 2 or all switches, and the button says which."""
    _app, _dlg, sc, multi, single, owner = canvas
    panel.scan(force=True)
    assert panel.current_node() == 0 and panel._scope.origin == "all"
    assert panel._node_btn.text().startswith("Node: all")
    assert [a.text() for a in panel._node_menu.actions() if a.text()][0] == "All"
    panel.set_node(1)
    assert panel.current_node() == 1 and panel._scope.node_number == 1
    assert panel._node_btn.text().startswith("Node: 1")
    panel.set_node(2)
    assert panel._scope.sample_names == ("C",)
    panel.set_node(0)
    assert panel._scope.origin == "all"
    assert panel._node_btn.text().startswith("Node: all")


def test_all_searches_every_loaded_sample(canvas, panel):
    """"All" covers every loaded sample, also the ones no node has checked."""
    panel.set_node(0)
    assert set(panel._scope.sample_names) == {"A_1", "A_2", "B_1", "B_2", "C"}


def test_node_menu_is_not_rebuilt_while_open(canvas, panel):
    """Nodes changing while the menu is open rebuild it only after it closes."""
    app = canvas[0]
    panel.set_node(0)
    panel._node_menu.popup(panel.mapToGlobal(panel.rect().center()))
    app.processEvents()
    first = panel._node_menu.actions()[0]
    panel._fill_node_menu()
    assert panel._node_menu.actions()[0] is first and panel._node_menu_stale
    panel._node_menu.hide()
    for _ in range(5):
        app.processEvents()
    assert not panel._node_menu_stale


def test_add_connects_straight_to_the_node(canvas, panel):
    """With node 1 picked, a card's plot hangs off node 1 itself; no new selector is created."""
    _app, _dlg, sc, multi, single, owner = canvas
    panel.set_node(1)
    before = len(sc.workflow_nodes)
    s = Suggestion("Fe by group", "r", "comparison", 0.8, "box_plot", elements=("56Fe",))
    panel._add_suggestion(s)
    added = sc.workflow_nodes[before:]
    assert [n.node_type for n in added] == ["box_plot"]
    assert any(lk.source_node is multi and lk.sink_node is added[0] for lk in sc.workflow_links)
    assert panel._card_source(s).startswith("Node 1")


def test_replicate_findings_still_get_their_own_selector(canvas, panel):
    """A replicate check needs the replicates apart, so it keeps a selector of its own."""
    _app, _dlg, sc, multi, single, owner = canvas
    panel.set_node(1)
    before = len(sc.workflow_nodes)
    s = Suggestion("A replicates", "r", "replicate", 0.8, "box_plot", elements=("56Fe",),
                   samples=("A_1", "A_2"))
    panel._add_suggestion(s)
    kinds = [n.node_type for n in sc.workflow_nodes[before:]]
    assert "box_plot" in kinds and any(k.endswith("sample_selector") for k in kinds)
    assert "replicates apart" in panel._card_source(s)


def _settle(app, until, seconds=20.0):
    """Process events until *until* is true or the time runs out."""
    import time
    end = time.time() + seconds
    while time.time() < end and not until():
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()


def test_switching_nodes_while_searching_does_not_abort(canvas, panel):
    """Stopped searches are released on the GUI thread once their thread has ended."""
    app, _dlg, sc, multi, single, owner = canvas
    for number in (1, 2, 0, 1, 2, 1):
        panel.set_node(number)
        app.processEvents()
    _settle(app, lambda: not panel._retired and (panel._worker is None
                                                 or not panel._worker.isRunning()))
    assert panel._retired == []


def test_node_calculation_worker_is_released_after_it_ends(canvas):
    """A selector's background calculation is released on the GUI thread when it finishes."""
    app, _dlg, sc, multi, single, owner = canvas
    from results.canvas.kinds import NODE_KINDS
    plot = NODE_KINDS["histogram_plot"](owner)
    sc.add_node(plot, QPointF(700, 400))
    sc.add_link(single, "output", plot, "input")
    item = sc.node_items[single]
    for _ in range(3):
        item._run_calculation_async()
    _settle(app, lambda: not getattr(item, "_calc_workers", None))
    assert not item._calc_workers



def test_a_finished_search_keeps_its_worker_until_the_thread_ends(canvas, panel, monkeypatch):
    """When results arrive the worker's thread is still running; the panel must still hold it.

    The worker is made to linger after sending its results, the window in
    which dropping it made the thread free itself and abort the application.
    """
    import time
    app, _dlg, sc, multi, single, owner = canvas
    run = SearchWorker.run

    def lingering(self):
        """Run the search, then stay alive a moment after the results are sent."""
        run(self)
        time.sleep(0.3)

    monkeypatch.setattr(SearchWorker, "run", lingering)
    held = []
    original = panel._on_done

    def watch(keys=frozenset(), scope_key=""):
        """Record whether the finishing worker is still referenced by the panel."""
        w = panel._worker
        original(keys, scope_key)
        if w is not None:
            held.append(w.isFinished() or w in panel._retired)

    panel._on_done = watch
    for number in (1, 2, 1):
        panel.set_node(number)
        _settle(app, lambda: panel._worker is None and not panel._retired, seconds=30)
    assert held and all(held)
    assert panel._retired == []
