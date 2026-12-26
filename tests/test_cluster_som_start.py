"""SOM map size chosen from the data (Auto), linear start (PC1 × PC2), Batch training.

Auto gives the map about 5·√n neurons with sides in the ratio of the spread
along the first two principal components. Linear lays the starting grid flat on
that plane. Batch trains in rounds on every particle. New nodes use all three; a
project saved before them keeps the Manual size, Random start and Sequential
training it was fitted with.
"""
import types

import numpy as np
import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication, QComboBox, QMessageBox

from results.cluster import params
from results.cluster.fits import Fits
from results.cluster.fitter import Fitter
from results.cluster.node import ClusteringPlotNode
from results.cluster.som import SelfOrganizingMap, _principal_axes, som_auto_shape
from results.cluster.sweep.fit import make_host_som_runner, run_algorithm
from results.cluster.sweep.options import build_param_grid
from results.cluster.window.main import ClusteringDisplayDialog
from results.cluster.window.settings import ClusteringSettingsDialog
from save_export.project_manager import ProjectManager


@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


def _dispose(widget):
    widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)


def _stretched(n, sx=3.0, sy=1.0, d=6, seed=0):
    rng = np.random.default_rng(seed)
    x = np.zeros((n, d))
    x[:, 0] = rng.normal(0, sx, n)
    x[:, 1] = rng.normal(0, sy, n)
    x[:, 2:] = rng.normal(0, 0.1, (n, d - 2))
    return x + 5.0


def _host(cfg):
    host = Fits(types.SimpleNamespace(config=cfg))
    return host


def test_auto_size_follows_the_particle_count_and_the_data_shape():
    x = _stretched(30_000, sx=3.0, sy=1.0)
    rows, cols = som_auto_shape(x)
    assert rows >= cols
    assert abs(rows * cols - 5 * np.sqrt(len(x))) / (5 * np.sqrt(len(x))) < 0.05
    assert rows / cols == pytest.approx(3.0, rel=0.15)


def test_auto_size_is_square_for_round_data_and_never_below_three():
    rows, cols = som_auto_shape(_stretched(10_000, sx=1.0, sy=1.0))
    assert abs(rows - cols) <= 2
    assert som_auto_shape(_stretched(10))[1] >= 3
    big = som_auto_shape(_stretched(400, sx=1000.0, sy=0.001))
    assert big[0] <= params.SOM_MAX_SIDE and big[1] >= 3


def test_linear_start_lies_on_the_first_two_components_in_order():
    x = _stretched(2_000)
    som = SelfOrganizingMap(8, 5, x.shape[1], init=params.SOM_INIT_LINEAR)
    w = som.linear_weights(x).astype(np.float64).reshape(8, 5, -1)
    mean, var, axes = _principal_axes(x)
    centred = w - mean
    residual = centred - (centred @ axes.T) @ axes
    assert np.abs(residual).max() < 1e-4
    along1 = centred @ axes[0]
    along2 = centred @ axes[1]
    assert np.all(np.diff(along1, axis=0) > 0)
    assert np.all(np.diff(along2, axis=1) > 0)
    assert along1.max() == pytest.approx(np.sqrt(var[0]), rel=1e-4)
    assert along2.max() == pytest.approx(np.sqrt(var[1]), rel=1e-4)


def test_linear_start_puts_the_long_side_on_the_first_component():
    x = _stretched(2_000)
    w = SelfOrganizingMap(4, 9, x.shape[1]).linear_weights(x).astype(np.float64).reshape(4, 9, -1)
    _, _, axes = _principal_axes(x)
    along1 = (w - x.mean(axis=0)) @ axes[0]
    assert np.all(np.diff(along1, axis=1) > 0)


def test_linear_start_with_a_single_element():
    x = np.random.default_rng(1).normal(3, 1, (500, 1))
    som = SelfOrganizingMap(5, 4, 1, n_iter=200, init=params.SOM_INIT_LINEAR).fit(x)
    assert np.isfinite(som.get_weights()).all()
    assert len(som.predict(x)) == 500


def test_random_start_is_unchanged():
    x = _stretched(300)
    som = SelfOrganizingMap(6, 6, x.shape[1], n_iter=0)
    before = np.random.RandomState(42).randn(36, x.shape[1]).astype(np.float32)
    assert np.array_equal(som.weights, before)
    som.fit(x)
    assert np.array_equal(som.weights, before)


def test_cluster_uses_auto_and_linear_by_default():
    x = _stretched(1_200)
    host = _host({'som_n_iter': 300})
    labels = host.run_som(3, x, host.node.config)
    assert len(labels) == len(x)
    assert (host.som.rows, host.som.cols) == som_auto_shape(x)
    assert host.som.init == params.SOM_INIT_LINEAR


def test_manual_and_random_reproduce_the_old_map():
    x = _stretched(800)
    cfg = dict(params.SOM_LEGACY, som_rows=7, som_cols=4, som_n_iter=300)
    host = _host(cfg)
    host.run_som(3, x, cfg)
    old = SelfOrganizingMap(7, 4, x.shape[1], n_iter=300).fit(x)
    assert (host.som.rows, host.som.cols) == (7, 4)
    assert np.array_equal(host.som.get_weights(), old.get_weights())


def test_new_nodes_start_with_auto_and_linear(app):
    node = ClusteringPlotNode()
    assert node.config['som_size'] == params.SOM_SIZE_AUTO
    assert node.config['som_init'] == params.SOM_INIT_LINEAR
    assert node.config['som_training'] == params.SOM_TRAIN_BATCH
    assert node.config['som_rounds'] == 20


def test_an_old_project_keeps_its_manual_random_map(app):
    node = ClusteringPlotNode()
    old_cfg = {k: v for k, v in node.config.items()
               if k not in ('som_size', 'som_init', 'som_training', 'som_rounds')}
    old_sweep = {'algos': {'SOM': {'enabled': True, 'params': {'som_rows': [10]}}}}
    pm = ProjectManager.__new__(ProjectManager)
    pm._deserialize_node_config(node, {'config': old_cfg, '_cluster_test_state': old_sweep})
    assert node.config['som_size'] == params.SOM_SIZE_MANUAL
    assert node.config['som_init'] == params.SOM_INIT_RANDOM
    assert node.config['som_training'] == params.SOM_TRAIN_SEQUENTIAL
    som_params = node._cluster_test_state['algos']['SOM']['params']
    assert som_params['som_size'] == [params.SOM_SIZE_MANUAL]
    assert som_params['som_init'] == [params.SOM_INIT_RANDOM]


def test_a_new_project_keeps_its_own_choice_when_reopened(app):
    node = ClusteringPlotNode()
    cfg = dict(node.config, som_size=params.SOM_SIZE_AUTO, som_init=params.SOM_INIT_RANDOM)
    pm = ProjectManager.__new__(ProjectManager)
    pm._deserialize_node_config(node, {'config': cfg})
    assert node.config['som_size'] == params.SOM_SIZE_AUTO
    assert node.config['som_init'] == params.SOM_INIT_RANDOM


def test_settings_lock_the_grid_while_auto(app):
    dlg = ClusteringSettingsDialog({'som_rows': 12, 'som_cols': 8},
                                     som_shape=(34, 26, 30_412))
    assert not dlg.som_rows.isEnabled() and not dlg.som_cols.isEnabled()
    assert (dlg.som_rows.value(), dlg.som_cols.value()) == (34, 26)
    assert '34 × 26 = 884 neurons (30,412 particles)' in dlg.som_size_hint.text()
    out = dlg.collect()
    assert (out['som_rows'], out['som_cols']) == (12, 8)
    dlg.som_size.setCurrentText(params.SOM_SIZE_MANUAL)
    assert dlg.som_rows.isEnabled()
    assert (dlg.som_rows.value(), dlg.som_cols.value()) == (12, 8)
    dlg.som_rows.setValue(15)
    out = dlg.collect()
    assert out['som_size'] == params.SOM_SIZE_MANUAL
    assert out['som_rows'] == 15
    _dispose(dlg)


def test_settings_without_a_trained_map_explain_auto(app):
    dlg = ClusteringSettingsDialog({})
    assert '5·√n' in dlg.som_size_hint.text()
    assert dlg.collect()['som_init'] == params.SOM_INIT_LINEAR
    _dispose(dlg)


def test_sweep_does_not_repeat_auto_maps_for_each_grid_size():
    grid = build_param_grid('SOM', {
        'k': [3], 'som_size': [params.SOM_SIZE_AUTO, params.SOM_SIZE_MANUAL],
        'som_rows': [5, 10], 'som_cols': [5]})
    auto = [g for g in grid if g['som_size'] == params.SOM_SIZE_AUTO]
    manual = [g for g in grid if g['som_size'] == params.SOM_SIZE_MANUAL]
    assert len(auto) == 1 and len(manual) == 2


def _panel(param_values):
    from results.cluster import live_engine
    from results.cluster.live_qt.panel import AlgoParams
    from results.cluster.live_qt.state import LiveState
    S = LiveState()
    S.schema = {'algorithms': live_engine.algorithm_schema()}
    S.algo = 'SOM'
    S.param_values = {'SOM': param_values}
    panel = AlgoParams(S)
    panel.build()
    return S, panel


def _box(panel, key):
    from PySide6.QtWidgets import QSpinBox
    return panel._fields[key].findChild(QSpinBox)


def test_side_panel_explains_auto_and_shows_the_real_size(app):
    S, panel = _panel({})
    field = panel._fields['som_rows']
    assert not field.isEnabled()
    assert field._inert.text() == params.SOM_AUTO_WHY
    S.auto_values = {'som_rows': 34, 'som_cols': 27}
    panel.sync_availability()
    assert (_box(panel, 'som_rows').value(), _box(panel, 'som_cols').value()) == (34, 27)
    assert (S.params['som_rows'], S.params['som_cols']) == (10, 10)
    _dispose(panel)


def test_side_panel_gives_back_the_users_size_under_manual(app):
    S, panel = _panel({'som_rows': 12, 'som_cols': 8})
    S.auto_values = {'som_rows': 34, 'som_cols': 27}
    panel.sync_availability()
    seen = []
    panel.changed.connect(lambda k, v: seen.append((k, v)))
    panel._fields['som_size'].findChild(QComboBox).setCurrentText(params.SOM_SIZE_MANUAL)
    assert panel._fields['som_rows'].isEnabled()
    assert (_box(panel, 'som_rows').value(), _box(panel, 'som_cols').value()) == (12, 8)
    assert seen == [('som_size', params.SOM_SIZE_MANUAL)]
    _dispose(panel)


def test_fit_description_carries_the_trained_map_size():
    from results.cluster import live
    x = _stretched(600)
    host = _host({'som_n_iter': 200})
    labels = host.run_som(3, x, host.node.config)
    out = live.describe_fit({'selected_algorithm': 'SOM'}, 3, labels,
                            {'matrix': x}, som=host.som)
    rows, cols = som_auto_shape(x)
    assert out['auto_params'] == {'som_rows': rows, 'som_cols': cols,
                                  'som_sigma': params.som_batch_sigma(rows, cols)}


def test_fit_description_leaves_a_manual_map_out():
    from results.cluster import live
    x = _stretched(300)
    cfg = dict(params.SOM_LEGACY, som_rows=5, som_cols=4, som_n_iter=100)
    host = _host(cfg)
    labels = host.run_som(3, x, cfg)
    out = live.describe_fit(dict(cfg, selected_algorithm='SOM'), 3, labels,
                            {'matrix': x}, som=host.som)
    assert 'auto_params' not in out


def test_the_auto_size_is_known_before_any_run():
    from results.cluster import live
    x = _stretched(2_000)
    dlg = Fitter(types.SimpleNamespace(config={}, input_data=None))
    ctrl = types.SimpleNamespace(_dialog=types.SimpleNamespace(fitter=dlg, node=dlg.node))
    assert live.ClusterLiveController._auto_params(ctrl) == {}
    dlg.matrix = x
    want = som_auto_shape(x)
    assert live.ClusterLiveController._auto_params(ctrl) == {
        'som_rows': want[0], 'som_cols': want[1],
        'som_sigma': params.som_batch_sigma(*want)}
    assert dlg.predicted_som_shape() == (want[0], want[1], 2_000)


def test_side_panel_shows_the_auto_size_as_soon_as_auto_is_picked(app):
    S, panel = _panel({'som_size': params.SOM_SIZE_MANUAL, 'som_rows': 12, 'som_cols': 8})
    S.auto_values = {'som_rows': 31, 'som_cols': 24}
    panel.sync_availability()
    assert (_box(panel, 'som_rows').value(), _box(panel, 'som_cols').value()) == (12, 8)
    panel._fields['som_size'].findChild(QComboBox).setCurrentText(params.SOM_SIZE_AUTO)
    assert (_box(panel, 'som_rows').value(), _box(panel, 'som_cols').value()) == (31, 24)
    _dispose(panel)


@pytest.fixture
def window(monkeypatch):
    from results.cluster import eta
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(eta, "_save", lambda: None)
    rng = np.random.default_rng(0)
    parts = []
    for centre in ({"Fe": 50, "Si": 5}, {"Ti": 40, "Al": 8}, {"Ce": 30, "Fe": 2}):
        for _ in range(400):
            parts.append({"elements": {k: float(v * rng.lognormal(0, 0.1)) for k, v in centre.items()},
                          "source_sample": "S1"})
    node = ClusteringPlotNode(None)
    node.config.update({"dim_reduction": "None", "selected_algorithm": "SOM",
                        "enabled_algorithms": ["SOM"], "som_n_iter": 300})
    node.input_data = {"type": "sample_data", "particle_data": parts, "sample_names": ["S1"],
                       "selected_isotopes": [{"label": e} for e in ("Al", "Si", "Ti", "Fe", "Ce")]}
    for name in ("warning", "critical", "information"):
        monkeypatch.setattr(QMessageBox, name, lambda *a, **k: None)
    d = ClusteringDisplayDialog(node, None)
    d.show()
    app.processEvents()
    yield app, d
    import gc

    import shiboken6
    d._bar_timer.stop()
    d.close()
    shiboken6.delete(d)
    gc.collect()


def test_the_window_knows_the_auto_size_before_and_after_cluster(window):
    app, d = window
    before = d.fitter.predicted_som_shape()
    assert before is not None and before[2] == 1200
    d.tabs.setCurrentWidget(d._live_tab)
    for _ in range(50):
        app.processEvents()
    assert d._live_tab.view.S.auto_values == {
        'som_rows': before[0], 'som_cols': before[1],
        'som_sigma': params.som_batch_sigma(before[0], before[1])}
    d.k_combo.setCurrentText("3")
    d._run_clustering()
    for _ in range(400):
        app.processEvents()
        if d._cluster_worker is None or d._cluster_worker.isFinished():
            break
        d._cluster_worker.wait(25)
    for _ in range(20):
        app.processEvents()
    assert (d.fitter.som.rows, d.fitter.som.cols) == before[:2]



def _dense_batch(x, rows, cols, rounds):
    """Textbook batch SOM with the full neuron-by-neuron neighbourhood."""
    som = SelfOrganizingMap(rows, cols, x.shape[1])
    w = som.linear_weights(x.astype(np.float32)).astype(float)
    coords = som._coords.astype(float)
    start = params.som_batch_sigma(rows, cols)
    for t in range(rounds):
        sig = start + (1.0 - start) * t / max(rounds - 1, 1)
        bmu = ((x ** 2).sum(1)[:, None] - 2 * x @ w.T + (w ** 2).sum(1)).argmin(1)
        h = np.exp(-((coords[:, None, :] - coords[None, :, :]) ** 2).sum(-1) / (2 * sig ** 2))
        hb = h[:, bmu]
        w = (hb @ x) / hb.sum(1)[:, None]
    return w


def test_batch_training_matches_the_textbook_batch_som():
    x = _stretched(1_500)
    som = SelfOrganizingMap(9, 6, x.shape[1], init=params.SOM_INIT_LINEAR,
                 training=params.SOM_TRAIN_BATCH, rounds=12).fit(x)
    assert np.allclose(som.weights, _dense_batch(x, 9, 6, 12), atol=1e-4)
    assert som.sigma == params.som_batch_sigma(9, 6)


def test_batch_training_gives_the_same_map_every_time():
    x = _stretched(1_000)
    a = SelfOrganizingMap(8, 8, x.shape[1], init=params.SOM_INIT_RANDOM, training=params.SOM_TRAIN_BATCH).fit(x)
    b = SelfOrganizingMap(8, 8, x.shape[1], init=params.SOM_INIT_RANDOM, training=params.SOM_TRAIN_BATCH).fit(x)
    assert np.array_equal(a.weights, b.weights)


def _topographic_error(som, x):
    w = som.get_weights().astype(float)
    d = (x ** 2).sum(1)[:, None] - 2 * x @ w.T + (w ** 2).sum(1)[None]
    two = np.argsort(d, axis=1)[:, :2]
    r, c = two // som.cols, two % som.cols
    return np.mean(np.maximum(abs(r[:, 0] - r[:, 1]), abs(c[:, 0] - c[:, 1])) > 1)


def test_batch_unfolds_the_map_better_than_two_thousand_single_steps():
    rng = np.random.default_rng(3)
    centres = rng.normal(0, 2, (4, 12))
    x = np.vstack([c + rng.normal(0, 0.5, (1_500, 12)) for c in centres])
    rows, cols = som_auto_shape(x)
    batch = SelfOrganizingMap(rows, cols, 12, init=params.SOM_INIT_LINEAR,
                   training=params.SOM_TRAIN_BATCH).fit(x)
    single = SelfOrganizingMap(rows, cols, 12, init=params.SOM_INIT_LINEAR,
                    training=params.SOM_TRAIN_SEQUENTIAL).fit(x)
    assert _topographic_error(batch, x) < _topographic_error(single, x)


def test_batch_reports_progress_every_round():
    x = _stretched(300)
    seen = []
    SelfOrganizingMap(5, 5, x.shape[1], training=params.SOM_TRAIN_BATCH, rounds=7).fit(
        x, progress_cb=lambda t, n, w: seen.append((t, n, w.shape)))
    assert [t for t, _, _ in seen] == list(range(1, 8))
    assert all(n == 7 and shape == (25, x.shape[1]) for _, n, shape in seen)


def test_cluster_trains_in_batch_by_default():
    x = _stretched(800)
    host = _host({'som_rounds': 5})
    host.run_som(3, x, host.node.config)
    assert host.som.training == params.SOM_TRAIN_BATCH
    assert host.som.rounds == 5


def test_settings_enable_only_what_the_training_reads(app):
    dlg = ClusteringSettingsDialog({'som_sigma': 1.5}, som_shape=(33, 27, 32_000))
    assert dlg.som_rounds.isEnabled()
    assert not any(w.isEnabled() for w in (dlg.som_sigma, dlg.som_lr, dlg.som_n_iter))
    assert dlg.som_sigma.value() == pytest.approx(8.25)
    assert dlg.collect()['som_sigma'] == pytest.approx(1.5)
    dlg.som_size.setCurrentText(params.SOM_SIZE_MANUAL)
    dlg.som_rows.setValue(40)
    assert dlg.som_sigma.value() == pytest.approx(10.0)
    dlg.som_training.setCurrentText(params.SOM_TRAIN_SEQUENTIAL)
    assert not dlg.som_rounds.isEnabled()
    assert all(w.isEnabled() for w in (dlg.som_sigma, dlg.som_lr, dlg.som_n_iter))
    assert dlg.som_sigma.value() == pytest.approx(1.5)
    out = dlg.collect()
    assert out['som_training'] == params.SOM_TRAIN_SEQUENTIAL and out['som_rounds'] == 20
    assert out['som_sigma'] == pytest.approx(1.5)
    _dispose(dlg)


def test_side_panel_greys_out_what_batch_does_not_use(app):
    from PySide6.QtWidgets import QDoubleSpinBox
    S, panel = _panel({})
    S.auto_values = {'som_rows': 33, 'som_cols': 27, 'som_sigma': 8.25}
    panel.sync_availability()
    assert panel._fields['som_rounds'].isEnabled()
    for key in ('som_sigma', 'som_lr', 'som_n_iter'):
        assert not panel._fields[key].isEnabled()
    assert panel._fields['som_sigma']._inert.text() == params.SOM_BATCH_SIGMA_WHY
    assert panel._fields['som_lr']._inert.text() == 'Only used by Sequential'
    assert panel._fields['som_sigma'].findChild(QDoubleSpinBox).value() == pytest.approx(8.25)
    assert S.params['som_sigma'] == pytest.approx(1.0)
    panel._fields['som_training'].findChild(QComboBox).setCurrentText(params.SOM_TRAIN_SEQUENTIAL)
    assert not panel._fields['som_rounds'].isEnabled()
    assert panel._fields['som_sigma'].findChild(QDoubleSpinBox).value() == pytest.approx(1.0)
    _dispose(panel)


def test_sweep_does_not_repeat_batch_maps_for_sequential_settings():
    grid = build_param_grid('SOM', {
        'k': [3], 'som_training': [params.SOM_TRAIN_BATCH, params.SOM_TRAIN_SEQUENTIAL],
        'som_sigma': [1.0, 2.0], 'som_rounds': [10, 20]})
    batch = [g for g in grid if g['som_training'] == params.SOM_TRAIN_BATCH]
    seq = [g for g in grid if g['som_training'] == params.SOM_TRAIN_SEQUENTIAL]
    assert len(batch) == 2 and len(seq) == 2


def _brute_quality(som, x):
    w = som.get_weights().astype(float)
    d = np.sqrt(np.maximum((x ** 2).sum(1)[:, None] - 2 * x @ w.T + (w ** 2).sum(1)[None], 0))
    two = np.argsort(d, axis=1)[:, :2]
    r, c = two // som.cols, two % som.cols
    steps = abs(r[:, 0] - r[:, 1]) + abs(c[:, 0] - c[:, 1])
    return d[np.arange(len(x)), two[:, 0]].mean(), np.mean(steps != 1)


def test_map_quality_matches_a_direct_count():
    x = _stretched(3_000)
    for training in (params.SOM_TRAIN_BATCH, params.SOM_TRAIN_SEQUENTIAL):
        som = SelfOrganizingMap(9, 7, x.shape[1], init=params.SOM_INIT_LINEAR, training=training,
                     rounds=8, n_iter=500).fit(x)
        q = som.map_quality(x, chunk=700)
        qe, te = _brute_quality(som, x)
        assert q['qe'] == pytest.approx(qe, rel=1e-9)
        assert q['te'] == pytest.approx(te)


def test_a_perfect_map_has_no_error():
    som = SelfOrganizingMap(1, 3, 2)
    som.weights = np.array([[0, 0], [1, 0], [2, 0]], np.float32)
    x = np.array([[0.0, 0.0], [0.9, 0.0], [2.0, 0.0]])
    q = som.map_quality(x)
    assert q['qe'] == pytest.approx(0.1 / 3)
    assert q['te'] == 0.0
    som.weights = np.array([[0, 0], [2, 0], [1, 0]], np.float32)
    assert som.map_quality(np.array([[0.4, 0.0]]))['te'] == 1.0


def test_cluster_keeps_the_map_quality():
    x = _stretched(800)
    host = _host({'som_rounds': 5})
    host.run_som(3, x, host.node.config)
    q = host.som.quality
    assert q == host.som.map_quality(x)


def test_som_detail_shows_qe_and_te():
    from results.cluster import detail
    x = _stretched(800)
    host = _host({'som_rounds': 5})
    labels = host.run_som(3, x, host.node.config)
    out = detail.build("SOM", host.node.config, x, labels, 3, som=host.som)
    rows = {line[0]: line[2] for line in out['equation']['lines']}
    q = host.som.quality
    assert rows['QE'] == detail._n(q['qe'], 4)
    assert rows['TE'] == f"{100 * q['te']:.1f}%"
    assert 'batch' in out['equation']['title']
    som = host.som
    del som.quality
    out = detail.build("SOM", host.node.config, x, labels, 3, som=som)
    assert {line[0] for line in out['equation']['lines']} >= {'QE', 'TE'}


def test_sweep_rows_carry_the_map_quality():
    x = _stretched(600)
    host = _host({'som_rounds': 4})
    runner = make_host_som_runner(host)
    captured = {}
    labels = run_algorithm('SOM', {'k': 3, 'som_rounds': 4}, x,
                                 som_runner=runner, capture=captured)
    assert labels is not None
    assert set(captured['som_quality']) == {'qe', 'te'}
    assert host.som is None


def test_clusters_tab_header_and_description_follow_the_algorithm(window):
    from results.cluster import live_engine
    app, d = window
    d.tabs.setCurrentWidget(d._live_tab)
    for _ in range(50):
        app.processEvents()
    v = d._live_tab.view
    blurb = live_engine.algorithm_schema()['SOM'].get('blurb', '')
    assert v.algo_title.text() == 'SOM'
    assert v.panel.blurb.text() == blurb
    v.panel.algo.setCurrentText('K-Means')
    app.processEvents()
    assert v.algo_title.text() == 'K-Means'
    assert v.panel.blurb.text() == live_engine.algorithm_schema()['K-Means'].get('blurb', '')
