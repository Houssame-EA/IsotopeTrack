"""In ③ Clusters only the ▶ Cluster button starts a run, and it always works."""

from __future__ import annotations

import time

import pytest

from results.cluster.live_qt.state import NEEDS_RUN_NOTE
from tests.test_cluster_stop import dlg  # noqa: F401


@pytest.fixture
def tab(dlg):
    """The clustering window opened on ③ Clusters, counting ② Cluster runs."""
    app, d = dlg
    d.k_combo.setCurrentText("3")
    runs = []
    real = d._run_clustering

    def counted():
        runs.append(d.node.config["selected_algorithm"])
        real()

    d._run_clustering = counted
    d.tabs.setCurrentIndex(d.live_tab_idx)
    _settle(app, d)
    return app, d, d._live_tab.view, runs


def _settle(app, d, quiet=0.6):
    """Process events until the window's workers have been idle for a while."""
    last = time.monotonic()
    end = last + 60
    while time.monotonic() < end:
        app.processEvents()
        backend = getattr(d._live_tab, "backend", None)
        workers = [d._cluster_worker, getattr(backend, "_proj_worker", None),
                   getattr(backend, "_detail_worker", None)]
        if any(w is not None and w.isRunning() for w in workers):
            last = time.monotonic()
        if time.monotonic() - last > quiet:
            return
        time.sleep(0.01)
    raise AssertionError("the clustering window never settled")


def test_first_click_runs_the_clustering(tab):
    """Before any run the tab is empty; the button produces the first result."""
    app, d, view, runs = tab
    assert runs == []
    view.panel.run_btn.click()
    _settle(app, d)
    assert len(runs) == 1
    assert view.S.result is not None
    assert not view.S.running


def test_a_setting_waits_for_the_button(tab):
    """Changing K runs nothing until ▶ Cluster is clicked."""
    app, d, view, runs = tab
    view.panel.run_btn.click()
    _settle(app, d)
    view._on_param("k", 4)
    _settle(app, d)
    assert len(runs) == 1
    assert view.note.text() == NEEDS_RUN_NOTE
    view.panel.run_btn.click()
    _settle(app, d)
    assert len(runs) == 2
    assert view.S.result["metrics"]["n_clusters"] == 4


def test_going_back_to_a_clustered_setting_shows_it(tab):
    """Returning to settings that have a result shows it without a run."""
    app, d, view, runs = tab
    view.panel.run_btn.click()
    _settle(app, d)
    view._on_param("k", 4)
    _settle(app, d)
    view._on_param("k", 3)
    _settle(app, d)
    assert len(runs) == 1
    assert view.note.text() != NEEDS_RUN_NOTE
    assert view.S.result is not None


def test_algorithm_and_scaling_wait_for_the_button(tab):
    """Neither the algorithm, the scaling nor the projection starts a run."""
    app, d, view, runs = tab
    view.panel.run_btn.click()
    _settle(app, d)
    view.panel.algo.setCurrentText("DBSCAN")
    _settle(app, d)
    view.request_config.emit({"scaling": "None"})
    _settle(app, d)
    view.request_projection.emit("t-SNE", 2)
    _settle(app, d)
    assert len(runs) == 1
    assert view.note.text() == NEEDS_RUN_NOTE


def test_a_stopped_run_clears_the_message(tab):
    """Stopping the run leaves the tab ready for another click."""
    app, d, view, runs = tab
    view.panel.run_btn.click()
    for _ in range(200):
        app.processEvents()
        if d._cluster_worker is not None:
            break
        time.sleep(0.005)
    d._stop_current()
    _settle(app, d)
    assert not view.S.running
    view.panel.run_btn.click()
    _settle(app, d)
    assert len(runs) == 2
    assert view.S.result is not None
