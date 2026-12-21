"""The clustering helper process gives the same results as fitting in the app."""

from __future__ import annotations

import threading
import time
import types

import numpy as np
import pytest

from results.cluster import dialog as D
from results.cluster import helper as fit_helper

ALGOS = ["K-Means", "MiniBatch K-Means", "Hierarchical", "DBSCAN", "HDBSCAN", "OPTICS",
         "Gaussian Mixture", "Birch", "Mean Shift", "Spectral"]


@pytest.fixture(scope="module")
def helper():
    """One helper process shared by the tests in this file."""
    h = fit_helper.Helper()
    yield h
    h.kill()


@pytest.fixture(scope="module")
def data():
    """Three well-separated groups in four dimensions."""
    rng = np.random.default_rng(0)
    return np.vstack([rng.normal(c, 0.3, (60, 4)) for c in (0, 3, 6)])


def in_app(name, k, x):
    """Fit in this process with the app's own code and empty settings."""
    host = types.SimpleNamespace(node=types.SimpleNamespace(config={}),
                                 _fit_estimators={}, _last_gmm=None)
    for m in ("_keep_fit", "_fit_one", "_run_som"):
        setattr(host, m, types.MethodType(getattr(D.ClusteringDisplayDialog, m), host))
    return host._fit_one(name, k, x)


@pytest.mark.parametrize("name", ALGOS)
def test_helper_labels_match_the_app(helper, data, name):
    """Same data, same settings: identical labels, and the fitted model comes back."""
    labels, est, gmm = helper.call("fit", (name, 3, data, {}))
    expected = in_app(name, 3, data)
    if expected is None:
        assert labels is None
        return
    assert np.array_equal(labels, expected)
    if name == "Gaussian Mixture":
        assert gmm is not None


def test_helper_reduction_matches_the_app(helper, data):
    """PCA in the helper gives the same matrix as in the app."""
    from results.cluster.prep import apply_reduction
    out, fitted = helper.reduce("PCA", data, None)
    assert np.allclose(out, apply_reduction("PCA", data, None, keep={}))


def test_stop_ends_a_long_fit_at_once():
    """Stop during a long fit ends the helper within a fraction of a second."""
    h = fit_helper.Helper()
    rng = np.random.default_rng(1)
    x = rng.normal(size=(6000, 6))
    h.call("fit", ("K-Means", 2, x[:50], {}))
    stop = threading.Event()
    threading.Timer(1.0, stop.set).start()
    t0 = time.perf_counter()
    with pytest.raises(fit_helper.StopRequested):
        h.call("fit", ("Mean Shift", 3, x, {}), stop)
    assert time.perf_counter() - t0 < 2.0
    assert not h.alive()


def test_a_dead_helper_is_reported():
    """If the helper process dies, the call fails instead of hanging."""
    h = fit_helper.Helper()
    h.call("fit", ("K-Means", 2, np.random.default_rng(2).normal(size=(30, 3)), {}))
    h.proc.kill()
    h.proc.join(2)
    with pytest.raises(fit_helper.HelperFailed):
        h.call("fit", ("K-Means", 2, np.zeros((10, 2)), {}))


@pytest.mark.parametrize("key", ["silhouette_scores", "calinski_harabasz_scores", "davies_bouldin_scores"])
def test_helper_scores_match_the_app(helper, data, key):
    """A validity index computed in the helper equals the one computed in the app."""
    labels = in_app("K-Means", 3, data)
    assert helper.metric(key, data, labels) == pytest.approx(D.CVI_FUNCS[key](data, labels))


def test_same_matrix_is_sent_once(helper, data):
    """Requests on the same array reuse the copy the helper already holds."""
    helper.fit("K-Means", 3, data, {})
    assert helper._pack(data) == fit_helper.SAME_DATA
    other = data.copy()
    labels, _, _ = helper.fit("K-Means", 3, other, {})
    assert np.array_equal(labels, in_app("K-Means", 3, other))


def test_helper_som_matches_the_app(helper, data):
    """SOM in the helper: same labels, same neuron labels, same trained map."""
    cfg = {"som_rows": 4, "som_cols": 4, "som_n_iter": 500}
    labels, som, neuron_labels = helper.som(3, data, cfg)
    host = types.SimpleNamespace(node=types.SimpleNamespace(config=cfg),
                                 _fit_estimators={}, _last_gmm=None,
                                 _som_obj=None, _som_neuron_labels=None)
    host._run_som = types.MethodType(D.ClusteringDisplayDialog._run_som, host)
    expected = host._run_som(3, data, cfg)
    assert np.array_equal(labels, expected)
    assert np.array_equal(neuron_labels, host._som_neuron_labels)
    assert np.allclose(som.get_weights(), host._som_obj.get_weights())


def test_sweep_som_in_the_helper_matches_the_app(helper, data):
    """A sweep SOM fit with the window's settings gives the same labels in the helper."""
    from results.cluster import tools
    cfg = {"som_rows": 4, "som_cols": 4, "som_n_iter": 500}
    host = types.SimpleNamespace(node=types.SimpleNamespace(config=dict(cfg)),
                                 _fit_estimators={}, _last_gmm=None,
                                 _som_obj=None, _som_neuron_labels=None)
    host._run_som = types.MethodType(D.ClusteringDisplayDialog._run_som, host)
    params = tools.build_param_grid("SOM", {})[0]
    in_app, in_helper = {}, {}
    expected = tools.run_algorithm("SOM", params, data,
                                   som_runner=tools.make_host_som_runner(host),
                                   capture=in_app)
    got = helper.sweep_fit("SOM", params, data, cfg=cfg, capture=in_helper)
    assert expected is not None
    assert np.array_equal(got, expected)
    assert in_helper["som_quality"] == in_app["som_quality"]


def test_stop_ends_a_long_som_at_once():
    """Stop during a long SOM training ends it within a fraction of a second."""
    h = fit_helper.Helper()
    x = np.random.default_rng(4).normal(size=(3000, 6))
    h.som(2, x[:50], {"som_rows": 3, "som_cols": 3, "som_n_iter": 50})
    stop = threading.Event()
    threading.Timer(1.0, stop.set).start()
    t0 = time.perf_counter()
    with pytest.raises(fit_helper.StopRequested):
        h.som(3, x, {"som_rows": 20, "som_cols": 20, "som_n_iter": 3_000_000,
                   "som_size": "Manual", "som_training": "Sequential (one at a time)"}, stop)
    assert time.perf_counter() - t0 < 2.0
    assert not h.alive()


def test_stop_ends_a_long_batch_som_at_once():
    """Stop during many Batch rounds on a large map ends it within a fraction of a second."""
    h = fit_helper.Helper()
    x = np.random.default_rng(5).normal(size=(40_000, 20))
    h.som(2, x[:50], {"som_rows": 3, "som_cols": 3, "som_rounds": 2})
    stop = threading.Event()
    threading.Timer(1.0, stop.set).start()
    t0 = time.perf_counter()
    with pytest.raises(fit_helper.StopRequested):
        h.som(3, x, {"som_size": "Manual", "som_rows": 60, "som_cols": 60,
                     "som_rounds": 500}, stop)
    assert time.perf_counter() - t0 < 2.0
    assert not h.alive()
