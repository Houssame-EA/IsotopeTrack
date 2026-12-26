"""The one Stop button ends ① Evaluate K and ② Cluster and keeps earlier results."""

from __future__ import annotations

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from results.cluster import eta
from results.cluster.node import ClusteringPlotNode
from results.cluster.window.main import ClusteringDisplayDialog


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
    node = ClusteringPlotNode(None)
    node.config["enabled_algorithms"] = ["K-Means", "Hierarchical"]
    node.config["dim_reduction"] = "None"
    node.input_data = {"type": "sample_data", "particle_data": parts, "sample_names": ["S1"],
                       "selected_isotopes": [{"label": e} for e in ("Al", "Si", "Ti", "Fe", "Ce")]}
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: None)
    monkeypatch.setattr(QMessageBox, "critical", lambda *a, **k: None)
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    d = ClusteringDisplayDialog(node, None)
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


def test_stop_ends_a_long_cluster_fit_at_once(dlg):
    """Stop in the middle of a slow ② Cluster fit ends it within a second."""
    import time
    app, d = dlg
    d.node.config["enabled_algorithms"] = ["Mean Shift"]
    rng = np.random.default_rng(3)
    d.node.input_data["particle_data"] = [
        {"elements": {"Fe": float(rng.lognormal(3, 0.6)), "Si": float(rng.lognormal(2, 0.6)),
                      "Ti": float(rng.lognormal(2.5, 0.6))}, "source_sample": "S1"}
        for _ in range(6000)]
    d.fitter.matrix = None
    before = dict(d.final_results)
    finished_runs = []
    d._on_cluster_done = lambda payload: finished_runs.append(payload)
    d.k_combo.setCurrentText("3")
    d._run_clustering()
    t_end = time.perf_counter() + 4.0
    while time.perf_counter() < t_end:
        app.processEvents()
        time.sleep(0.02)
    assert d._cluster_worker is not None and d._cluster_worker.isRunning()
    t0 = time.perf_counter()
    d._stop_current()
    _wait(app, d._cluster_worker)
    assert time.perf_counter() - t0 < 1.5
    assert finished_runs == []
    assert d.final_results == before
    assert d.status.text().startswith("Stopped by you")


def test_evaluate_k_is_the_same_with_the_helper(dlg):
    """Scoring every K in the helper gives the same table as in the app."""
    import threading
    app, d = dlg
    data = d.fitter.prepare(d.fitter.elements())
    d.node.config["max_clusters"] = 6
    plain = d.fitter.evaluate(data, collect_som=False)
    out = {}
    t = threading.Thread(target=lambda: d.fitter.run_with_helper(
        lambda: out.setdefault("r", d.fitter.evaluate(data, collect_som=False))))
    t.start()
    t.join(120)
    helped = out["r"]
    assert set(helped) == set(plain)
    for algo, res in plain.items():
        assert helped[algo]["k_values"] == res["k_values"]
        for key, vals in res.items():
            if key != "k_values":
                assert np.allclose(helped[algo][key], vals, equal_nan=True), (algo, key)


def _slow_dataset(d, n=6000):
    """Swap in enough particles that a Mean Shift fit takes several seconds."""
    rng = np.random.default_rng(3)
    d.node.config["enabled_algorithms"] = ["Mean Shift"]
    d.node.input_data["particle_data"] = [
        {"elements": {"Fe": float(rng.lognormal(3, 0.6)), "Si": float(rng.lognormal(2, 0.6)),
                      "Ti": float(rng.lognormal(2.5, 0.6))}, "source_sample": "S1"}
        for _ in range(n)]
    d.fitter.matrix = None


def _pump(app, seconds):
    import time
    t_end = time.perf_counter() + seconds
    while time.perf_counter() < t_end:
        app.processEvents()
        time.sleep(0.02)


def test_stop_ends_evaluate_k_in_the_middle_of_a_fit(dlg):
    """Stop during a slow ① Evaluate K fit ends it within a second."""
    import time
    app, d = dlg
    _slow_dataset(d)
    d.node.config["min_clusters"], d.node.config["max_clusters"] = 2, 3
    d._run_evaluation()
    _pump(app, 4.0)
    assert d._eval_worker is not None and d._eval_worker.isRunning()
    t0 = time.perf_counter()
    d._stop_current()
    _wait(app, d._eval_worker)
    assert time.perf_counter() - t0 < 1.5
    assert not d.eval_results


def test_stop_ends_bootstrap_at_once_and_keeps_finished_passes(dlg):
    """Stop during Bootstrap K ends the fit in progress; passes already done are reported."""
    import time
    app, d = dlg
    d.node.config["max_clusters"] = 4
    d._run_evaluation()
    _wait(app, d._eval_worker)
    assert d.eval_results
    _slow_dataset(d, n=4000)
    d.fitter.matrix = d.fitter.prepare(d.fitter.elements())
    d.node.config["enabled_algorithms"] = ["K-Means", "Mean Shift"]
    d.node.config["bootstrap_n"] = 20
    got = []
    d._on_bootstrap_done = lambda payload: got.append(payload)
    d._run_bootstrap()
    _pump(app, 5.0)
    assert d._bootstrap_worker is not None and d._bootstrap_worker.isRunning()
    t0 = time.perf_counter()
    d._stop_current()
    _wait(app, d._bootstrap_worker)
    assert time.perf_counter() - t0 < 1.5
    assert got and got[0].get("cancelled")


def test_stop_ends_a_clusters_tab_projection_at_once(dlg):
    """Stop during a ③ Clusters t-SNE ends it within a second; no new view is drawn."""
    import time

    from results.cluster import live
    app, d = dlg
    _slow_dataset(d, n=6000)
    d.fitter.arm_stop(raises=True)
    d._start_job("③ Clusters", 30.0)
    got = {"done": [], "stopped": 0}
    w = live._ProjWorker(d.node.input_data, d.node.config, d.fitter.elements(), "t-SNE", 2,
                         dialog=d)
    w.done.connect(lambda v: got["done"].append(v))
    w.stopped.connect(lambda: got.__setitem__("stopped", got["stopped"] + 1))
    w.start()
    _pump(app, 3.0)
    assert w.isRunning()
    t0 = time.perf_counter()
    d._stop_current()
    _wait(app, w)
    assert time.perf_counter() - t0 < 1.5
    assert got["stopped"] == 1 and got["done"] == []


def test_som_cluster_fills_the_som_tab_and_stops_at_once(dlg):
    """② Cluster with SOM keeps the trained map for the SOM tab; a long SOM stops at once."""
    import time
    app, d = dlg
    d.node.config["enabled_algorithms"] = ["SOM"]
    d.node.config.update({"som_rows": 4, "som_cols": 4, "som_n_iter": 400})
    d.k_combo.setCurrentText("3")
    d._run_clustering()
    _wait(app, d._cluster_worker)
    assert "SOM" in d.final_results
    assert d.fitter.som is not None and d.fitter.som_labels is not None
    before = d.final_results["SOM"]["labels"].copy()

    d.node.config.update({"som_rows": 25, "som_cols": 25, "som_n_iter": 3_000_000,
                          "som_size": "Manual", "som_training": "Sequential (one at a time)"})
    d._run_clustering()
    _pump(app, 4.0)
    assert d._cluster_worker is not None and d._cluster_worker.isRunning()
    t0 = time.perf_counter()
    d._stop_current()
    _wait(app, d._cluster_worker)
    assert time.perf_counter() - t0 < 1.5
    assert np.array_equal(d.final_results["SOM"]["labels"], before)
