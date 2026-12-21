"""Every place that sets a clustering parameter must offer the same parameter.

``results/cluster/params.py`` describes each algorithm parameter once. These
tests hold every other description to it:

* the configuration-key map the side panel and ② Cluster write through;
* the Settings dialog's hand-built form (default, range, decimals, step, options);
* the defaults ② Cluster actually fits with when a key is unset;
* the ③ Clusters side panel, which is built from the list;
* the options the custom sweep offers.

The side panel once showed defaults ② Cluster never used and offered a Spectral
affinity that cannot run; a drift like that now fails here.
"""
import types

import numpy as np
import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDoubleSpinBox,
                               QSlider, QSpinBox)

from results.cluster import dialog as D
from results.cluster import live, live_engine, params, tools
from results.cluster.live_qt.panel import AlgoParams

SETTINGS_WIDGETS = {
    'kmeans_n_init': 'km_n_init', 'kmeans_max_iter': 'km_max_iter',
    'kmeans_tol': 'km_tol', 'kmeans_algorithm': 'km_algorithm',
    'mbkm_n_init': 'mbkm_n_init', 'mbkm_batch_size': 'mbkm_batch',
    'mbkm_max_iter': 'mbkm_max_iter', 'mbkm_max_no_improvement': 'mbkm_no_improve',
    'mbkm_reassignment_ratio': 'mbkm_reassign',
    'gmm_covariance_type': 'gmm_cov', 'gmm_n_init': 'gmm_n_init',
    'gmm_init_params': 'gmm_init_params', 'gmm_tol': 'gmm_tol',
    'gmm_reg_covar': 'gmm_reg_covar',
    'hier_linkage': 'hier_linkage', 'hier_metric': 'hier_metric',
    'dbscan_eps': 'dbscan_eps', 'dbscan_min_samples': 'dbscan_min_samp',
    'dbscan_metric': 'dbscan_metric', 'dbscan_algorithm': 'dbscan_algorithm',
    'dbscan_leaf_size': 'dbscan_leaf_size',
    'meanshift_auto_bw': 'ms_auto_bw', 'meanshift_bandwidth': 'ms_bandwidth',
    'meanshift_min_bin_freq': 'ms_min_bin_freq', 'meanshift_max_iter': 'ms_max_iter',
    'meanshift_cluster_all': 'ms_cluster_all',
    'optics_min_samples': 'optics_min_samp', 'optics_metric': 'optics_metric',
    'optics_cluster_method': 'optics_cluster_method', 'optics_xi': 'optics_xi',
    'optics_max_eps': 'optics_max_eps', 'optics_min_cluster_size': 'optics_min_cluster',
    'optics_predecessor_correction': 'optics_pred_corr',
    'birch_threshold': 'birch_threshold', 'birch_branching_factor': 'birch_branching',
    'spectral_n_neighbors': 'spec_n_neighbors', 'spectral_affinity': 'spec_affinity',
    'spectral_gamma': 'spec_gamma', 'spectral_n_init': 'spec_n_init',
    'spectral_assign_labels': 'spec_assign_labels',
    'hdbscan_min_cluster_size': 'hdbscan_min_cluster', 'hdbscan_min_samples': 'hdbscan_min_samp',
    'hdbscan_metric': 'hdbscan_metric', 'hdbscan_cluster_selection_method': 'hdbscan_selection',
    'hdbscan_cluster_selection_epsilon': 'hdbscan_sel_eps', 'hdbscan_alpha': 'hdbscan_alpha',
    'hdbscan_max_cluster_size': 'hdbscan_max_size',
    'hdbscan_allow_single_cluster': 'hdbscan_single',
    'som_size': 'som_size', 'som_init': 'som_init',
    'som_training': 'som_training', 'som_rounds': 'som_rounds',
    'som_rows': 'som_rows', 'som_cols': 'som_cols', 'som_sigma': 'som_sigma',
    'som_lr': 'som_lr', 'som_n_iter': 'som_n_iter', 'som_final_algo': 'som_final_algo',
}

FIT_PARAMS = {
    'K-Means': ['n_init', 'max_iter', 'tol', 'algorithm'],
    'MiniBatch K-Means': ['n_init', 'batch_size', 'max_iter', 'max_no_improvement',
                          'reassignment_ratio'],
    'Gaussian Mixture': ['covariance_type', 'n_init', 'init_params', 'tol', 'reg_covar'],
    'Hierarchical': ['linkage', 'metric'],
    'DBSCAN': ['eps', 'min_samples', 'metric', 'algorithm', 'leaf_size'],
    'Mean Shift': ['min_bin_freq', 'max_iter', 'cluster_all'],
    'OPTICS': ['min_samples', 'metric', 'cluster_method', 'xi', 'predecessor_correction'],
    'Birch': ['threshold', 'branching_factor'],
    'Spectral': ['affinity', 'gamma', 'n_init', 'assign_labels'],
    'HDBSCAN': ['min_cluster_size', 'min_samples', 'metric', 'cluster_selection_method',
                'cluster_selection_epsilon', 'alpha', 'allow_single_cluster'],
}
"""Parameters that reach the scikit-learn estimator unchanged, per algorithm."""

ALL = [(algo, p) for algo, specs in params.ALGO_SETTINGS.items() for p in specs]


@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


def _dispose(widget):
    """Delete a widget now, so no deletion is left queued for a later test."""
    widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)


@pytest.fixture(scope='module')
def settings(app):
    dlg = D.ClusteringSettingsDialog({})
    yield dlg
    _dispose(dlg)


def _ids(pairs):
    return [f"{a}:{p['key']}" for a, p in pairs]


@pytest.mark.parametrize('algo,p', ALL, ids=_ids(ALL))
def test_config_key_matches_the_shared_map(algo, p):
    assert live.ALGO_PARAM_MAP[algo][p['key']] == p['cfg']


def test_every_algorithm_is_described(app):
    assert set(params.ALGO_SETTINGS) == set(D.ALGORITHMS)
    assert set(params.ALGO_SETTINGS) == set(live_engine.ALGORITHMS)


@pytest.mark.parametrize('algo,p', ALL, ids=_ids(ALL))
def test_settings_dialog_default(settings, algo, p):
    got = settings.collect()[p['cfg']]
    if p['type'] == 'bool':
        got = D.as_flag(got, not p['default'])
    if p['type'] == 'float':
        assert got == pytest.approx(p['default'])
    else:
        assert got == p['default']


@pytest.mark.parametrize('algo,p', ALL, ids=_ids(ALL))
def test_settings_dialog_control(settings, algo, p):
    w = getattr(settings, SETTINGS_WIDGETS[p['cfg']])
    if p['type'] == 'choice':
        assert isinstance(w, QComboBox)
        assert [w.itemText(i) for i in range(w.count())] == p['options']
    elif p['type'] == 'bool':
        assert isinstance(w, QCheckBox)
    elif p['type'] == 'int':
        assert isinstance(w, QSpinBox)
        assert (w.minimum(), w.maximum(), w.singleStep()) == (p['min'], p['max'], p['step'])
    else:
        assert isinstance(w, QDoubleSpinBox)
        assert w.decimals() == p['decimals']
        assert w.minimum() == pytest.approx(p['min'])
        assert w.maximum() == pytest.approx(p['max'])
        assert w.singleStep() == pytest.approx(p['step'])


def _fit_with_empty_config(algo):
    host = types.SimpleNamespace(node=types.SimpleNamespace(config={}),
                                 _fit_estimators={}, _last_gmm=None)
    for name in ('_keep_fit', '_run_algo', '_fit_one', '_fit_where_stoppable',
                 '_helper_for_this_thread', '_check_stop', '_run_som'):
        setattr(host, name, types.MethodType(getattr(D.ClusteringDisplayDialog, name), host))
    rng = np.random.default_rng(0)
    x = np.vstack([rng.normal(c, 0.3, (30, 4)) for c in (0, 3, 6)])
    labels = host._run_algo(algo, 3, x)
    assert labels is not None
    return host._fit_estimators[algo]


@pytest.mark.parametrize('algo', list(FIT_PARAMS))
def test_cluster_run_uses_the_shared_defaults(algo):
    est = _fit_with_empty_config(algo).get_params()
    spec = {p['key']: p for p in params.ALGO_SETTINGS[algo]}
    for key in FIT_PARAMS[algo]:
        want = spec[key]['default']
        if spec[key]['type'] == 'float':
            assert est[key] == pytest.approx(want), key
        else:
            assert est[key] == want, key


def test_cluster_run_special_defaults():
    assert _fit_with_empty_config('Mean Shift').get_params()['bandwidth'] is None
    optics = _fit_with_empty_config('OPTICS').get_params()
    assert optics['max_eps'] == np.inf
    assert _fit_with_empty_config('HDBSCAN').get_params()['max_cluster_size'] is None


@pytest.mark.parametrize('algo', list(params.ALGO_SETTINGS))
def test_side_panel_is_built_from_the_list(app, algo):
    S = types.SimpleNamespace(schema={'algorithms': live_engine.algorithm_schema()},
                              algo=algo, param_values={}, params={})
    panel = AlgoParams(S)
    panel.build()
    for p in params.ALGO_SETTINGS[algo]:
        field = panel._fields[p['key']]
        if p['type'] == 'choice':
            box = field.findChild(QComboBox)
            assert [box.itemText(i) for i in range(box.count())] == p['options']
            assert box.currentText() == str(p['default'])
        elif p['type'] == 'bool':
            assert field.findChild(QCheckBox).isChecked() is p['default']
        elif p['type'] == 'int':
            box = field.findChild(QSpinBox)
            assert (box.minimum(), box.maximum(), box.value()) == (p['min'], p['max'], p['default'])
        else:
            box = field.findChild(QDoubleSpinBox)
            assert box.decimals() == p['decimals']
            assert box.value() == pytest.approx(p['default'])
    if algo in params.K_LABELS:
        assert panel._fields['k'].findChild(QSlider) is not None
    else:
        assert 'k' not in panel._fields
    _dispose(panel)


def test_side_panel_reads_sweep_style_flags(app):
    S = types.SimpleNamespace(schema={'algorithms': live_engine.algorithm_schema()},
                              algo='HDBSCAN', param_values={'HDBSCAN': {'allow_single_cluster': 'off'}},
                              params={})
    panel = AlgoParams(S)
    panel.build()
    assert panel._fields['allow_single_cluster'].findChild(QCheckBox).isChecked() is False
    _dispose(panel)


@pytest.mark.parametrize('algo,p', [(a, p) for a, p in ALL if p['type'] == 'choice'],
                         ids=_ids([(a, p) for a, p in ALL if p['type'] == 'choice']))
def test_sweep_offers_the_same_options(algo, p):
    sweep = tools.ALGO_PARAM_SPECS[algo]['params']
    key = next((k for k in sweep if live.ALGO_PARAM_MAP[algo].get(k) == p['cfg']), None)
    assert key is not None, f"the sweep cannot vary {p['cfg']}"
    assert list(sweep[key]['options']) == p['options']
