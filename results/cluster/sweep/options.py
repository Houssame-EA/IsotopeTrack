"""The settings that the sweep can go through, and the grids made of them."""

from __future__ import annotations

import itertools

from results.cluster.options import DATA_KEY_MAP, DIM_REDUCTION_OPTIONS
from results.cluster.params import (
    METRIC_OPTIONS,
    ON_OFF,
    SOM_FINAL_ALGO_OPTIONS,
    SOM_INIT_LINEAR,
    SOM_INIT_OPTIONS,
    SOM_MAX_SIDE,
    SOM_SIGMA_MAX,
    SOM_SIZE_AUTO,
    SOM_SIZE_OPTIONS,
    SOM_TRAIN_BATCH,
    SOM_TRAIN_OPTIONS,
    SPECTRAL_AFFINITY_OPTIONS,
)
from results.cluster.prep import DR_PARAM_SPECS

ALGO_PARAM_SPECS = {
    'K-Means': {
        'density': False, 'needs_k': True,
        'params': {
            'k':         {'kind': 'int_range', 'label': 'Clusters (K)',
                          'default': list(range(2, 11)), 'min': 2, 'max': 100},
            'n_init':    {'kind': 'int_range', 'label': 'n_init',
                          'default': [10], 'min': 1, 'max': 50},
            'max_iter':  {'kind': 'int_range', 'label': 'max_iter',
                          'default': [300], 'min': 10, 'max': 2000},
            'tol':       {'kind': 'float_range', 'label': 'tol',
                          'default': [0.0001], 'min': 0.000001, 'max': 0.01,
                          'decimals': 6},
            'algorithm': {'kind': 'choice', 'label': 'algorithm',
                          'options': ['lloyd', 'elkan'], 'default': ['lloyd']},
        },
    },
    'MiniBatch K-Means': {
        'density': False, 'needs_k': True,
        'params': {
            'k':                  {'kind': 'int_range', 'label': 'Clusters (K)',
                                   'default': list(range(2, 11)), 'min': 2, 'max': 100},
            'n_init':             {'kind': 'int_range', 'label': 'n_init',
                                   'default': [3], 'min': 1, 'max': 50},
            'batch_size':         {'kind': 'int_range', 'label': 'batch_size',
                                   'default': [1024], 'min': 32, 'max': 8192},
            'max_iter':           {'kind': 'int_range', 'label': 'max_iter',
                                   'default': [100], 'min': 10, 'max': 2000},
            'max_no_improvement': {'kind': 'int_range', 'label': 'max_no_improvement',
                                   'default': [10], 'min': 1, 'max': 100},
            'reassignment_ratio': {'kind': 'float_range', 'label': 'reassignment_ratio',
                                   'default': [0.01], 'min': 0.0, 'max': 1.0,
                                   'decimals': 3},
        },
    },
    'Hierarchical': {
        'density': False, 'needs_k': True,
        'params': {
            'k':       {'kind': 'int_range', 'label': 'Clusters (K)',
                        'default': list(range(2, 11)), 'min': 2, 'max': 100},
            'linkage': {'kind': 'choice', 'label': 'linkage',
                        'options': ['ward', 'complete', 'average', 'single'],
                        'default': ['ward']},
            'metric':  {'kind': 'choice', 'label': 'metric',
                        'options': METRIC_OPTIONS, 'default': ['euclidean']},
        },
    },
    'Spectral': {
        'density': False, 'needs_k': True,
        'params': {
            'k':             {'kind': 'int_range', 'label': 'Clusters (K)',
                              'default': list(range(2, 11)), 'min': 2, 'max': 60},
            'affinity':      {'kind': 'choice', 'label': 'affinity',
                              'options': SPECTRAL_AFFINITY_OPTIONS,
                              'default': ['rbf']},
            'n_neighbors':   {'kind': 'int_range', 'label': 'n_neighbors',
                              'default': [10], 'min': 2, 'max': 50},
            'gamma':         {'kind': 'float_range', 'label': 'gamma (rbf)',
                              'default': [1.0], 'min': 0.001, 'max': 100.0,
                              'decimals': 3},
            'n_init':        {'kind': 'int_range', 'label': 'n_init',
                              'default': [10], 'min': 1, 'max': 50},
            'assign_labels': {'kind': 'choice', 'label': 'assign_labels',
                              'options': ['kmeans', 'discretize', 'cluster_qr'],
                              'default': ['kmeans']},
        },
    },
    'Birch': {
        'density': False, 'needs_k': True,
        'params': {
            'k':                {'kind': 'int_range', 'label': 'Clusters (K)',
                                 'default': list(range(2, 11)), 'min': 2, 'max': 100},
            'threshold':        {'kind': 'float_range', 'label': 'threshold',
                                 'default': [0.5], 'min': 0.05, 'max': 5.0},
            'branching_factor': {'kind': 'int_range', 'label': 'branching_factor',
                                 'default': [50], 'min': 10, 'max': 200},
        },
    },
    'Gaussian Mixture': {
        'density': False, 'needs_k': True,
        'params': {
            'k':               {'kind': 'int_range', 'label': 'Components (K)',
                                'default': list(range(2, 11)), 'min': 2, 'max': 60},
            'covariance_type': {'kind': 'choice', 'label': 'covariance_type',
                                'options': ['full', 'tied', 'diag', 'spherical'],
                                'default': ['full']},
            'n_init':          {'kind': 'int_range', 'label': 'n_init',
                                'default': [1], 'min': 1, 'max': 20},
            'init_params':     {'kind': 'choice', 'label': 'init_params',
                                'options': ['kmeans', 'k-means++', 'random',
                                            'random_from_data'],
                                'default': ['kmeans']},
            'tol':             {'kind': 'float_range', 'label': 'tol',
                                'default': [0.001], 'min': 0.000001, 'max': 0.1,
                                'decimals': 6},
            'reg_covar':       {'kind': 'float_range', 'label': 'reg_covar',
                                'default': [0.000001], 'min': 0.000000001,
                                'max': 0.01, 'decimals': 9},
        },
    },
    'DBSCAN': {
        'density': True, 'needs_k': False,
        'params': {
            'eps':         {'kind': 'float_range', 'label': 'eps',
                            'default': [0.3, 0.5, 0.7, 1.0], 'min': 0.01, 'max': 50.0},
            'min_samples': {'kind': 'int_range', 'label': 'min_samples',
                            'default': [5], 'min': 1, 'max': 100},
            'metric':      {'kind': 'choice', 'label': 'metric',
                            'options': METRIC_OPTIONS, 'default': ['euclidean']},
            'algorithm':   {'kind': 'choice', 'label': 'algorithm',
                            'options': ['auto', 'ball_tree', 'kd_tree', 'brute'],
                            'default': ['auto']},
            'leaf_size':   {'kind': 'int_range', 'label': 'leaf_size',
                            'default': [30], 'min': 5, 'max': 200},
        },
    },
    'HDBSCAN': {
        'density': True, 'needs_k': False,
        'params': {
            'min_cluster_size':          {'kind': 'int_range', 'label': 'min_cluster_size',
                                          'default': [5, 10, 25], 'min': 2, 'max': 500},
            'min_samples':               {'kind': 'int_range', 'label': 'min_samples',
                                          'default': [5], 'min': 1, 'max': 100},
            'metric':                    {'kind': 'choice', 'label': 'metric',
                                          'options': METRIC_OPTIONS,
                                          'default': ['euclidean']},
            'cluster_selection_method':  {'kind': 'choice',
                                          'label': 'cluster_selection_method',
                                          'options': ['eom', 'leaf'],
                                          'default': ['eom']},
            'cluster_selection_epsilon': {'kind': 'float_range',
                                          'label': 'cluster_selection_epsilon',
                                          'default': [0.0], 'min': 0.0, 'max': 10.0},
            'alpha':                     {'kind': 'float_range', 'label': 'alpha',
                                          'default': [1.0], 'min': 0.1, 'max': 5.0},
            'max_cluster_size':          {'kind': 'int_range',
                                          'label': 'max_cluster_size (0 = none)',
                                          'default': [0], 'min': 0, 'max': 100000},
            'allow_single_cluster':      {'kind': 'choice',
                                          'label': 'allow_single_cluster',
                                          'options': ON_OFF, 'default': ['off']},
        },
    },
    'OPTICS': {
        'density': True, 'needs_k': False,
        'params': {
            'min_samples':             {'kind': 'int_range', 'label': 'min_samples',
                                        'default': [5, 10], 'min': 2, 'max': 100},
            'metric':                  {'kind': 'choice', 'label': 'metric',
                                        'options': METRIC_OPTIONS,
                                        'default': ['euclidean']},
            'cluster_method':          {'kind': 'choice', 'label': 'cluster_method',
                                        'options': ['xi', 'dbscan'], 'default': ['xi']},
            'xi':                      {'kind': 'float_range', 'label': 'xi',
                                        'default': [0.05], 'min': 0.001, 'max': 0.999},
            'max_eps':                 {'kind': 'float_range',
                                        'label': 'max_eps (0 = inf)',
                                        'default': [0.0], 'min': 0.0, 'max': 1000.0},
            'min_cluster_size':        {'kind': 'int_range',
                                        'label': 'min_cluster_size (0 = auto)',
                                        'default': [0], 'min': 0, 'max': 10000},
            'predecessor_correction':  {'kind': 'choice',
                                        'label': 'predecessor_correction',
                                        'options': ON_OFF, 'default': ['on']},
        },
    },
    'Mean Shift': {
        'density': True, 'needs_k': False,
        'params': {
            'bandwidth':    {'kind': 'float_range', 'label': 'bandwidth (0 = auto)',
                             'default': [0.0], 'min': 0.0, 'max': 50.0},
            'min_bin_freq': {'kind': 'int_range', 'label': 'min_bin_freq',
                             'default': [1], 'min': 1, 'max': 100},
            'max_iter':     {'kind': 'int_range', 'label': 'max_iter',
                             'default': [300], 'min': 50, 'max': 2000},
            'cluster_all':  {'kind': 'choice', 'label': 'cluster_all',
                             'options': ON_OFF, 'default': ['on']},
        },
    },
    'SOM': {
        'density': False, 'needs_k': True, 'needs_som': True,
        'som_param_keys': ('som_size', 'som_init', 'som_rows', 'som_cols',
                           'som_training', 'som_rounds', 'som_sigma', 'som_lr',
                           'som_n_iter', 'som_final_algo'),
        'params': {
            'k':              {'kind': 'int_range', 'label': 'Final clusters (K)',
                              'default': list(range(2, 11)), 'min': 2, 'max': 100},
            'som_size':       {'kind': 'choice', 'label': 'Map size',
                              'options': SOM_SIZE_OPTIONS,
                              'default': [SOM_SIZE_AUTO]},
            'som_rows':       {'kind': 'int_range', 'label': 'Grid rows (Manual size)',
                              'default': [10], 'min': 3, 'max': SOM_MAX_SIDE},
            'som_cols':       {'kind': 'int_range', 'label': 'Grid cols (Manual size)',
                              'default': [10], 'min': 3, 'max': SOM_MAX_SIDE},
            'som_init':       {'kind': 'choice', 'label': 'Start',
                              'options': SOM_INIT_OPTIONS,
                              'default': [SOM_INIT_LINEAR]},
            'som_training':   {'kind': 'choice', 'label': 'Training',
                              'options': SOM_TRAIN_OPTIONS,
                              'default': [SOM_TRAIN_BATCH]},
            'som_rounds':     {'kind': 'int_range', 'label': 'Rounds (Batch)',
                              'default': [20], 'min': 1, 'max': 500},
            'som_sigma':      {'kind': 'float_range', 'label': 'Sigma (σ) start (Sequential)',
                              'default': [1.0], 'min': 0.1, 'max': SOM_SIGMA_MAX},
            'som_lr':         {'kind': 'float_range', 'label': 'Learning rate (Sequential)',
                              'default': [0.5], 'min': 0.01, 'max': 1.0},
            'som_n_iter':     {'kind': 'int_range', 'label': 'Iterations (Sequential)',
                              'default': [2000], 'min': 100, 'max': 20000},
            'som_final_algo': {'kind': 'choice', 'label': 'Final algorithm',
                              'options': SOM_FINAL_ALGO_OPTIONS,
                              'default': ['Hierarchical (Ward)']},
        },
    },
}


DATA_TYPES = list(DATA_KEY_MAP.keys())


SCALINGS = ['None', 'Robust Z-score', 'CLR', 'ILR']


DEFAULT_DATA_TYPES = ['Counts']


DEFAULT_SCALINGS = ['None']


DEFAULT_DIM_REDUCTIONS = ['None']


DEFAULT_ALGORITHMS = ['K-Means']


def freeze_params(params):
    """Return a hashable, order-independent key for a parameter dict."""
    return tuple(sorted((str(k), str(v)) for k, v in (params or {}).items()))


def build_param_grid(name, selections):
    """Expand per-parameter value lists into concrete parameter dicts.

    Numeric parameters carry a list of values to test; categorical parameters
    carry a list of selected options.  The grid is the Cartesian product of all
    those lists.

    Ward linkage is the one place where the product overcounts. Ward minimises
    the increase in within-cluster variance, which is defined only against
    squared Euclidean distance, so :func:`effective_metric` already reports
    ``'euclidean'`` for it whatever the user selected. Left alone, the Cartesian
    product would still emit one combination per offered metric, and every one
    of them would fit the identical model and land on the leaderboard as a
    separate row. That is wasted time during the sweep and, worse, a trap when
    reading the results: seven identical scores across seven metric labels look
    like evidence that Ward is insensitive to the metric, when in fact the
    parameter was never in play. Ward combinations are therefore collapsed onto
    ``metric='euclidean'`` and de-duplicated here, so one Ward configuration
    yields exactly one fit. Every other linkage keeps the full metric list.

    A SOM ignores some of its settings depending on others: an Auto map size
    ignores Grid rows and Grid cols, Batch training ignores Sigma, Learning
    rate and Iterations, and Sequential training ignores Rounds. Those
    combinations are collapsed onto the first value selected for each ignored
    setting and de-duplicated the same way.

    Args:
        name (str): Algorithm key.
        selections (dict): ``{param_name: [values...]}``; missing parameters use
            their spec default list.

    Returns:
        list[dict]: One parameter dict per combination, with redundant Ward
            metric variants removed.
    """
    spec = ALGO_PARAM_SPECS[name]['params']
    keys, value_lists = [], []
    for pname, pspec in spec.items():
        vals = selections.get(pname)
        if not vals:
            vals = pspec['default']
        keys.append(pname)
        value_lists.append(list(vals))
    grid = [dict(zip(keys, combo)) for combo in itertools.product(*value_lists)]
    if name in ('Hierarchical', 'SOM'):
        first = {k: v[0] for k, v in zip(keys, value_lists) if v}
        seen, deduped = set(), []
        for params in grid:
            if params.get('linkage') == 'ward':
                params = dict(params, metric='euclidean')
            ignored = []
            if str(params.get('som_size', '')).startswith('Auto'):
                ignored += ['som_rows', 'som_cols']
            if str(params.get('som_training', '')).startswith('Batch'):
                ignored += ['som_sigma', 'som_lr', 'som_n_iter']
            elif str(params.get('som_training', '')).startswith('Sequential'):
                ignored += ['som_rounds']
            if ignored:
                params = dict(params, **{k: first.get(k) for k in ignored})
            sig = tuple(sorted(params.items()))
            if sig in seen:
                continue
            seen.add(sig)
            deduped.append(params)
        grid = deduped
    return grid


def build_dr_param_grid(name, selections):
    """Expand one reduction's per-parameter value lists into parameter dicts.

    The mirror of :func:`build_param_grid` for dimensionality reduction.  A
    reduction with no parameters — ``'None'``, or an unknown key — yields a
    single empty dict, so callers can iterate uniformly.

    Args:
        name (str): Reduction key from :data:`DR_PARAM_SPECS`.
        selections (dict or None): ``{param_name: [values...]}``; missing
            parameters use their spec default list.

    Returns:
        list[dict]: One parameter dict per combination.
    """
    spec = DR_PARAM_SPECS.get(name, {}).get('params', {})
    if not spec:
        return [{}]
    selections = selections or {}
    keys, value_lists = [], []
    for pname, pspec in spec.items():
        vals = selections.get(pname)
        if not vals:
            vals = pspec['default']
        keys.append(pname)
        value_lists.append(list(vals))
    return [dict(zip(keys, combo)) for combo in itertools.product(*value_lists)]


def normalize_dr_selections(dim_reductions=None, dr_selections=None):
    """Return ``{reduction: {param: [values]}}`` from either calling style.

    The sweep accepted a plain list of reduction names long before reductions
    had parameters, and project files saved under that scheme must keep loading.
    A name given without selections runs at its spec defaults, which reproduce
    the old hard-coded behaviour exactly.

    Args:
        dim_reductions (list[str] or None): Reduction names.
        dr_selections (dict or None): ``{reduction: {param: [values]}}``. Takes
            precedence; names present here need not repeat in ``dim_reductions``.

    Returns:
        dict: ``{reduction: {param: [values]}}``, ordered as
        :data:`DIM_REDUCTION_OPTIONS`.
    """
    out = {}
    for name in (dim_reductions or []):
        out.setdefault(name, {})
    for name, sel in (dr_selections or {}).items():
        out[name] = dict(sel or {})
    order = {n: i for i, n in enumerate(DIM_REDUCTION_OPTIONS)}
    return {k: out[k] for k in sorted(out, key=lambda n: order.get(n, 999))}


def expand_pre_combos(data_types, scalings, dr_map):
    """Build the preprocessing axis as ``(data_type, scaling, reduction, params)``.

    Args:
        data_types (list[str]): Selected data types.
        scalings (list[str]): Selected scalings.
        dr_map (dict): Output of :func:`normalize_dr_selections`.

    Returns:
        list[tuple]: One tuple per preprocessing pipeline.
    """
    return [(dt, sc, dr, params)
            for dt in data_types
            for sc in scalings
            for dr, sel in dr_map.items()
            for params in build_dr_param_grid(dr, sel)]


def count_combinations(pre_combos, algo_selections):
    """Return the total number of fits a sweep would perform.

    Args:
        pre_combos (list): Preprocessing tuples, as built by
            :func:`expand_pre_combos`.
        algo_selections (dict): ``{algo: {param: [values]}}``.

    Returns:
        int: Total fit count for the pre-run estimate.
    """
    total = 0
    for name, sel in algo_selections.items():
        total += len(pre_combos) * len(build_param_grid(name, sel))
    return total


def params_str(algo, params):
    """Return a compact human-readable parameter string for a result row."""
    order = list(ALGO_PARAM_SPECS[algo]['params'].keys())
    return ', '.join(f"{k}={params[k]}" for k in order if k in params)
