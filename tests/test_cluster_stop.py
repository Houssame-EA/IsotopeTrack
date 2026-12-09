"""The one Stop button ends ① Evaluate K and ② Cluster and keeps earlier results."""

from __future__ import annotations

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from results.cluster import dialog as D
from results.cluster import eta


@pytest.fixture
def dlg(monkeypatch):
    """A clustering window over three well-separated particle groups."""
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(eta, "_save", lambda: None)
    rng = np.random.default_rng(0)
    parts = []
    for centre in ({"Fe": 50, "Si": 5}, {"Ti": 40, "Al": 8}, {"Ce": 30, "Fe": 2}):
        for _ in range(400):
            parts.append({"elements": {k: float(v * rng.lognormal(0, 0.1)) for k, v in centre.items()},
                          "source_sample": "S1"})
    node = D.ClusteringPlotNode(None)
    node.config["enabled_algorithms"] = ["K-Means", "Hierarchical"]
    node.config["dim_reduction"] = "None"
    node.input_data = {"type": "sample_data", "particle_data": parts, "sample_names": ["S1"],
                       "selected_isotopes": [{"label": e} for e in ("Al", "Si", "Ti", "Fe", "Ce")]}
    monkeypatch.setattr(D.QMessageBox, "warning", lambda *a, **k: None)
    monkeypatch.setattr(D.QMessageBox, "critical", lambda *a, **k: None)
    monkeypatch.setattr(D.QMessageBox, "information", lambda *a, **k: None)
    d = D.ClusteringDisplayDialog(node, None)
    d.show()
    app.processEvents()
    yield app, d
    import gc
    import shiboken6
    d._bar_timer.stop()
    d.close()
    shiboken6.delete(d)
    del d
    gc.collect()


def _wait(app, worker):
    """Let the worker finish and its signals arrive."""
    for _ in range(400):
        app.processEvents()
        if worker is None or worker.isFinished():
            break
        worker.wait(25)
    for _ in range(20):
        app.processEvents()


def test_stop_ends_evaluate_k_without_results(dlg):
    """Stop pressed as ① Evaluate K starts: nothing is scored, Stop greys out again."""
    app, d = dlg
    finished_runs = []
    d._on_eval_done = lambda payload: finished_runs.append(payload)
    d._run_evaluation()
    assert d.stop_btn.isEnabled()
    d._stop_current()
    _wait(app, d._eval_worker)
    assert finished_runs == []
    assert not d.eval_results
    assert d._job is None
    assert not d.stop_btn.isEnabled()
    assert d.status.text().startswith("Stopped by you")


def test_stop_keeps_the_previous_clustering(dlg):
    """A finished ② Cluster survives a second run that is stopped."""
    app, d = dlg
    d.k_combo.setCurrentText("3")
    d._run_clustering()
    _wait(app, d._cluster_worker)
    first = {a: r["labels"].copy() for a, r in d.final_results.items()}
    assert first
    finished_runs = []
    d._on_cluster_done = lambda payload: finished_runs.append(payload)
    d._run_clustering()
    d._stop_current()
    _wait(app, d._cluster_worker)
    assert finished_runs == []
    assert set(d.final_results) == set(first)
    for algo, labels in first.items():
        assert np.array_equal(d.final_results[algo]["labels"], labels)
    assert d.status.text().startswith("Stopped by you")


def test_k_picker_changes_the_k_used(dlg):
    """Choosing a K from the Optimal K menu sets the K ② Cluster will use."""
    app, d = dlg
    d.optimal_k = 4
    d._fill_k_menu()
    pick = next(a for a in d._k_menu.actions() if a.text().startswith("6"))
    pick.trigger()
    assert d.k_combo.currentText() == "6"
    assert d.optimal_label.text().startswith("K: 6  (optimal 4)")
    suggested = next(a for a in d._k_menu.actions() if "suggested" in a.text())
    assert suggested.text().startswith("4")
