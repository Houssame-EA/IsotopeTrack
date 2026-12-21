"""The sweep and the ③ Clusters projection run in a helper process that Stop ends at once."""

from __future__ import annotations

import threading
import time

import numpy as np
import pytest

from results.cluster import helper as fit_helper
from results.cluster import tools


def _particles(n, seed=0):
    """Two particle types, Ag-only and Ag+Au, with some spread."""
    rng = np.random.default_rng(seed)
    out = []
    for i in range(n):
        ag = float(rng.lognormal(3, 0.5))
        els = {'107Ag': ag} if i % 2 else {'107Ag': ag, '197Au': ag * float(rng.uniform(0.3, 0.7))}
        out.append({'elements': els})
    return out


def _kwargs(n=200, **over):
    base = dict(
        particle_data=_particles(n),
        elements=['107Ag', '197Au'],
        components=tools.parse_components("107Ag, 107Ag+197Au"),
        data_types=['Counts', 'Element Mass %'],
        scalings=['CLR', 'None'],
        dr_selections={'None': {}, 'PCA': {}},
        algo_selections={'K-Means': {'k': [2, 3]}, 'Hierarchical': {'k': [2, 3]},
                         'DBSCAN': {}},
        internal_metrics=['Silhouette', 'Davies-Bouldin'],
        external_metrics=['ARI'],
        min_clusters=1,
        max_clusters=100,
    )
    base.update(over)
    return base


@pytest.fixture
def runner():
    """A sweep runner on its own helper process."""
    h = fit_helper.Helper()
    r = tools.HelperRunner(h, threading.Event())
    yield r
    h.kill()


def _rows(out):
    keys = ('algorithm', 'data_type', 'scaling', 'dim_reduction', 'params_str')
    return {tuple(r[k] for k in keys): r for r in out['results']}


def test_sweep_in_the_helper_gives_the_same_table(runner):
    """Every row, and every score in it, matches the sweep run in the app."""
    plain = tools.run_sweep(**_kwargs())
    helped = tools.run_sweep(runner=runner, **_kwargs())
    a, b = _rows(plain), _rows(helped)
    assert a.keys() == b.keys() and a
    for key, row in a.items():
        for m in ('ARI', 'Silhouette', 'Davies-Bouldin', 'n_clusters'):
            if m in row:
                assert np.allclose(row[m], b[key][m], equal_nan=True), (key, m)
    assert not helped['cancelled']


def test_stop_ends_the_sweep_at_once_and_keeps_finished_rows():
    """Stop during a slow fit ends the sweep within a second; earlier rows stay."""
    stop = threading.Event()
    h = fit_helper.Helper()
    runner = tools.HelperRunner(h, stop)
    rows_seen = []

    def progress(done, total, msg):
        rows_seen.append(done)
        if done >= 2 and not stop.is_set():
            threading.Timer(2.0, stop.set).start()

    kw = _kwargs(n=8000, data_types=['Counts'], scalings=['CLR'], dr_selections={'None': {}},
                 algo_selections={'K-Means': {'k': [2, 3]}, 'Mean Shift': {}},
                 internal_metrics=[])
    t0 = time.perf_counter()
    out = tools.run_sweep(runner=runner, cancel_event=stop, progress_cb=progress, **kw)
    elapsed = time.perf_counter() - t0
    assert out['cancelled']
    assert len(out['results']) == 2
    assert elapsed < 6.0
    assert not h.alive()


def test_projection_runs_in_the_helper_and_matches():
    """The ③ Clusters t-SNE computed in the helper equals the one in the app."""
    from results.cluster.live import _embed
    rng = np.random.default_rng(0)
    xs = np.vstack([rng.normal(c, 0.3, (80, 4)) for c in (0, 3)])
    h = fit_helper.Helper()
    try:
        P, var, used, _ = h.embed(xs, "t-SNE", 2, None)
        P2, _, used2, _ = _embed(xs, "t-SNE", 2, None)
        assert used == used2 == "t-SNE"
        assert np.allclose(P, P2)
    finally:
        h.kill()


def test_som_rows_carry_qe_and_te_in_the_app_and_the_helper():
    """A sweep with SOM fills SOM QE and SOM TE for SOM rows only, the same in both places."""
    import types
    from results.cluster import dialog as D
    cfg = {"som_rounds": 4}
    host = types.SimpleNamespace(node=types.SimpleNamespace(config=dict(cfg)),
                                 _som_obj=None, _som_neuron_labels=None)
    host._run_som = types.MethodType(D.ClusteringDisplayDialog._run_som, host)
    kw = dict(data_types=['Counts'], scalings=['CLR'], dr_selections={'None': {}},
              algo_selections={'K-Means': {'k': [2]}, 'SOM': {'k': [2]}},
              som_runner=tools.make_host_som_runner(host))
    plain = tools.run_sweep(**_kwargs(**kw))
    h = fit_helper.Helper()
    try:
        helped = tools.run_sweep(runner=tools.HelperRunner(h, threading.Event(), cfg),
                                 **_kwargs(**kw))
    finally:
        h.kill()
    for out in (plain, helped):
        by_algo = {r['algorithm']: r for r in out['results']}
        assert set(tools.SOM_QUALITY_COLS) <= set(by_algo['SOM'])
        assert not set(tools.SOM_QUALITY_COLS) & set(by_algo['K-Means'])
        assert 0.0 <= by_algo['SOM']['SOM TE'] <= 1.0 and by_algo['SOM']['SOM QE'] > 0
    a = {r['algorithm']: r for r in plain['results']}['SOM']
    b = {r['algorithm']: r for r in helped['results']}['SOM']
    assert a['SOM QE'] == b['SOM QE'] and a['SOM TE'] == b['SOM TE']
