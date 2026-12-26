"""The one list of clustering parameters every part of the app offers.

② Cluster reads these settings from the node configuration, the Settings
dialog edits them, the ③ Clusters side panel edits them too, and the custom
sweep varies them. They used to be described in three places; the side panel's
copy had drifted, showing defaults ② Cluster never used and offering options
it could not run. Every parameter is now described once, here: its
configuration key, the label the Settings dialog shows, the default ② Cluster
uses when the key is unset, its range, decimals and step, and its options.

The side panel is built from :func:`panel_params`. The Settings dialog keeps its
own hand-built form, and ``tests/test_cluster_param_sync.py`` fails if that form,
the defaults ② Cluster actually fits with, the sweep's options or the panel ever
differ from this list.
"""

METRIC_OPTIONS = ['euclidean', 'manhattan', 'cosine', 'chebyshev',
                  'canberra', 'braycurtis', 'correlation']
"""Distance metrics offered wherever an algorithm accepts one.

Shared by the Settings panel here and the custom-sweep grid in
:mod:`results.cluster.sweep.options`, so a metric can never be swept but not selectable
by hand, or the reverse. Only metrics scikit-learn accepts without a companion
parameter are listed: ``minkowski`` needs ``p``, ``seuclidean`` needs ``V`` and
``mahalanobis`` needs ``VI``.
"""

METRIC_ALIASES = {'l1': 'manhattan', 'l2': 'euclidean'}
"""Retired metric names mapped to the identical metric that replaced them."""

ON_OFF = ['off', 'on']
"""Option pair used for boolean estimator flags, resolved by :func:`as_flag`."""

SPECTRAL_AFFINITY_OPTIONS = ['rbf', 'nearest_neighbors']
"""Affinity kernels offered for spectral clustering.

``cosine`` used to be offered here and never worked: scikit-learn reads any
other string as a pairwise kernel name, and cosine similarity is signed, so the
embedding comes back as NaN and the fit raises before producing labels. It is
dropped rather than left as a control that always fails.
"""

SOM_FINAL_ALGO_OPTIONS = ['Hierarchical (Ward)', 'Hierarchical (Average)',
                          'Hierarchical (Complete)', 'Hierarchical (Single)',
                          'K-Means', 'MiniBatch K-Means', 'Spectral']
"""Algorithms available for grouping a trained map's neurons."""

SOM_SIZE_AUTO = 'Auto (5·√n)'
SOM_SIZE_MANUAL = 'Manual'
SOM_SIZE_OPTIONS = [SOM_SIZE_AUTO, SOM_SIZE_MANUAL]
"""How the map's grid is chosen.

``Auto`` sizes the map from the data each time it is trained: about 5·√n
neurons for n particles, with the sides in the ratio of the spread along the
first two principal components (the SOM Toolbox rule). ``Manual`` uses the
Grid rows and Grid cols settings.
"""

SOM_INIT_LINEAR = 'Linear (PC1 × PC2)'
SOM_INIT_RANDOM = 'Random'
SOM_INIT_OPTIONS = [SOM_INIT_LINEAR, SOM_INIT_RANDOM]
"""Where the map's neurons start before training.

``Linear`` lays the grid flat on the plane of the first two principal
components, spread over the data's range, so training starts from an ordered
map inside the real compositions. ``Random`` is the original start: normal
random numbers unrelated to the data.
"""

SOM_TRAIN_BATCH = 'Batch (all particles)'
SOM_TRAIN_SEQUENTIAL = 'Sequential (one at a time)'
SOM_TRAIN_OPTIONS = [SOM_TRAIN_BATCH, SOM_TRAIN_SEQUENTIAL]
"""How the map is trained.

``Batch`` works in rounds: every particle finds its closest neuron, then each
neuron moves to the average of the particles of its own and its neighbours'
neurons, weighted by grid distance. The neighbourhood starts at a quarter of
the map's longer side and shrinks to 1 over the rounds. It uses every particle
in every round and gives the same map every time. ``Sequential`` is the
original training: one randomly picked particle per step, with a learning rate.
"""

SOM_LEGACY = {'som_size': SOM_SIZE_MANUAL, 'som_init': SOM_INIT_RANDOM,
              'som_training': SOM_TRAIN_SEQUENTIAL}
"""SOM settings that reproduce maps from projects saved before Auto, Linear and Batch.

A project saved before these settings existed has none of these keys; opening it
fills them with these values, so its maps come out exactly as they were.
"""

SOM_SIGMA_MAX = 25.0
"""Largest neighbourhood width, a quarter of the largest map side."""


def som_batch_sigma(rows, cols):
    """Return the neighbourhood width Batch training starts from.

    Args:
        rows (int): Map rows.
        cols (int): Map columns.

    Returns:
        float: A quarter of the longer side, at least 1.
    """
    return max(1.0, max(int(rows), int(cols)) / 4.0)

SOM_MAX_SIDE = 100
"""Largest number of rows or columns a map may have."""

SOM_AUTO_WHY = 'Set automatically — choose Manual to edit'
"""Shown under Grid rows and Grid cols while Map size is Auto."""

SOM_BATCH_SIGMA_WHY = 'Set automatically — map size ÷ 4, shrinks to 1'
"""Shown under Sigma while Training is Batch."""

SOM_SEQUENTIAL_ONLY = {'key': 'som_training', 'not': [SOM_TRAIN_BATCH],
                       'why': 'Only used by Sequential'}
"""Greys a setting out while Training is Batch."""

K_LABELS = {
    'K-Means': 'Clusters (k)',
    'MiniBatch K-Means': 'Clusters (k)',
    'Gaussian Mixture': 'Components (k)',
    'Hierarchical': 'Clusters (k)',
    'Birch': 'Final clusters (k)',
    'Spectral': 'Clusters (k)',
    'SOM': 'Final clusters (k)',
}
"""Algorithms that take a cluster count, with the label the side panel gives it."""

K_RANGE = (2, 100)
"""Range of the side panel's cluster-count slider."""


def _int(key, cfg, label, default, lo, hi, step=1, **extra):
    """Describe an integer parameter."""
    return dict(key=key, cfg=cfg, label=label, type='int', default=default,
                min=lo, max=hi, step=step, decimals=0, **extra)


def _float(key, cfg, label, default, lo, hi, step, decimals, **extra):
    """Describe a floating-point parameter."""
    return dict(key=key, cfg=cfg, label=label, type='float', default=default,
                min=lo, max=hi, step=step, decimals=decimals, **extra)


def _choice(key, cfg, label, default, options, **extra):
    """Describe a parameter chosen from a list."""
    return dict(key=key, cfg=cfg, label=label, type='choice', default=default,
                options=list(options), **extra)


def _bool(key, cfg, label, default, **extra):
    """Describe an on/off parameter."""
    return dict(key=key, cfg=cfg, label=label, type='bool', default=default, **extra)


ALGO_SETTINGS = {
    'K-Means': [
        _int('n_init', 'kmeans_n_init', 'Restarts (n_init)', 10, 1, 50),
        _int('max_iter', 'kmeans_max_iter', 'Max iterations (max_iter)', 300, 50, 2000),
        _float('tol', 'kmeans_tol', 'Tolerance (tol)', 0.0001, 0.000001, 0.01, 0.0001, 6),
        _choice('algorithm', 'kmeans_algorithm', 'Method (algorithm)', 'lloyd', ['lloyd', 'elkan']),
    ],
    'MiniBatch K-Means': [
        _int('n_init', 'mbkm_n_init', 'Restarts (n_init)', 3, 1, 50),
        _int('batch_size', 'mbkm_batch_size', 'Batch size', 1024, 32, 10000, 64),
        _int('max_iter', 'mbkm_max_iter', 'Max iterations (max_iter)', 100, 10, 1000),
        _int('max_no_improvement', 'mbkm_max_no_improvement', 'Patience (max_no_improvement)', 10, 1, 100),
        _float('reassignment_ratio', 'mbkm_reassignment_ratio', 'Reassignment ratio',
               0.01, 0.0, 1.0, 0.01, 3),
    ],
    'Gaussian Mixture': [
        _choice('covariance_type', 'gmm_covariance_type', 'Covariance (covariance_type)', 'full',
                ['full', 'tied', 'diag', 'spherical']),
        _int('n_init', 'gmm_n_init', 'Restarts (n_init)', 1, 1, 20),
        _choice('init_params', 'gmm_init_params', 'Start from (init_params)', 'kmeans',
                ['kmeans', 'k-means++', 'random', 'random_from_data']),
        _float('tol', 'gmm_tol', 'Tolerance (tol)', 0.001, 0.000001, 0.1, 0.0001, 6),
        _float('reg_covar', 'gmm_reg_covar', 'Regularisation (reg_covar)', 0.000001,
               0.000000001, 0.01, 0.000001, 9),
    ],
    'Hierarchical': [
        _choice('linkage', 'hier_linkage', 'Linkage', 'ward',
                ['ward', 'complete', 'average', 'single']),
        _choice('metric', 'hier_metric', 'Distance metric', 'euclidean', METRIC_OPTIONS,
                only_if={'key': 'linkage', 'not': ['ward']},
                help='Ward is defined only for Euclidean distances, so the '
                     'metric applies to the other linkages.'),
    ],
    'DBSCAN': [
        _float('eps', 'dbscan_eps', 'Radius (eps)', 0.5, 0.01, 50.0, 0.05, 3),
        _int('min_samples', 'dbscan_min_samples', 'Min neighbours (min_samples)', 5, 2, 100),
        _choice('metric', 'dbscan_metric', 'Distance metric', 'euclidean', METRIC_OPTIONS),
        _choice('algorithm', 'dbscan_algorithm', 'Neighbour search (algorithm)', 'auto',
                ['auto', 'ball_tree', 'kd_tree', 'brute']),
        _int('leaf_size', 'dbscan_leaf_size', 'Leaf size', 30, 5, 200),
    ],
    'Mean Shift': [
        _bool('auto_bw', 'meanshift_auto_bw', 'Auto bandwidth (estimate_bandwidth)', True),
        _float('bandwidth', 'meanshift_bandwidth', 'Bandwidth', 1.0, 0.01, 100.0, 0.1, 3,
               only_if={'key': 'auto_bw', 'not': [True]}),
        _int('min_bin_freq', 'meanshift_min_bin_freq', 'Min bin count (min_bin_freq)', 1, 1, 20),
        _int('max_iter', 'meanshift_max_iter', 'Max iterations (max_iter)', 300, 50, 2000),
        _bool('cluster_all', 'meanshift_cluster_all', 'Assign every particle (cluster_all)', True),
    ],
    'OPTICS': [
        _int('min_samples', 'optics_min_samples', 'Min neighbours (min_samples)', 5, 2, 100),
        _choice('metric', 'optics_metric', 'Distance metric', 'euclidean', METRIC_OPTIONS),
        _choice('cluster_method', 'optics_cluster_method', 'Extraction (cluster_method)', 'xi',
                ['xi', 'dbscan']),
        _float('xi', 'optics_xi', 'Steepness (xi)', 0.05, 0.001, 0.999, 0.01, 3,
               only_if={'key': 'cluster_method', 'not': ['dbscan']}),
        _float('max_eps', 'optics_max_eps', 'Max radius (max_eps, 0 = ∞)', 0.0, 0.0, 1000.0, 0.5, 3),
        _int('min_cluster_size', 'optics_min_cluster_size', 'Min cluster size (0 = auto)',
             0, 0, 10000),
        _bool('predecessor_correction', 'optics_predecessor_correction',
              'Predecessor correction', True),
    ],
    'Birch': [
        _float('threshold', 'birch_threshold', 'Merge radius (threshold)', 0.5, 0.05, 5.0, 0.05, 3),
        _int('branching_factor', 'birch_branching_factor', 'Branching factor', 50, 10, 200),
    ],
    'Spectral': [
        _int('n_neighbors', 'spectral_n_neighbors', 'Neighbours (n_neighbors)', 10, 2, 50,
             only_if={'key': 'affinity', 'not': ['rbf']}),
        _choice('affinity', 'spectral_affinity', 'Affinity', 'rbf', SPECTRAL_AFFINITY_OPTIONS),
        _float('gamma', 'spectral_gamma', 'Kernel width γ (rbf)', 1.0, 0.001, 100.0, 0.1, 3,
               only_if={'key': 'affinity', 'not': ['nearest_neighbors']}),
        _int('n_init', 'spectral_n_init', 'Restarts (n_init)', 10, 1, 50),
        _choice('assign_labels', 'spectral_assign_labels', 'Label step (assign_labels)', 'kmeans',
                ['kmeans', 'discretize', 'cluster_qr']),
    ],
    'HDBSCAN': [
        _int('min_cluster_size', 'hdbscan_min_cluster_size', 'Min cluster size', 5, 2, 200),
        _int('min_samples', 'hdbscan_min_samples', 'Min neighbours (min_samples)', 5, 1, 100),
        _choice('metric', 'hdbscan_metric', 'Distance metric', 'euclidean', METRIC_OPTIONS),
        _choice('cluster_selection_method', 'hdbscan_cluster_selection_method',
                'Selection (eom or leaf)', 'eom', ['eom', 'leaf']),
        _float('cluster_selection_epsilon', 'hdbscan_cluster_selection_epsilon',
               'Merge distance (ε)', 0.0, 0.0, 10.0, 0.05, 3),
        _float('alpha', 'hdbscan_alpha', 'Alpha', 1.0, 0.1, 5.0, 0.1, 3),
        _int('max_cluster_size', 'hdbscan_max_cluster_size', 'Max cluster size (0 = none)',
             0, 0, 100000),
        _bool('allow_single_cluster', 'hdbscan_allow_single_cluster',
              'Allow one cluster', False),
    ],
    'SOM': [
        _choice('som_size', 'som_size', 'Map size', SOM_SIZE_AUTO, SOM_SIZE_OPTIONS),
        _int('som_rows', 'som_rows', 'Grid rows', 10, 3, SOM_MAX_SIDE,
             only_if={'key': 'som_size', 'not': [SOM_SIZE_AUTO], 'why': SOM_AUTO_WHY}),
        _int('som_cols', 'som_cols', 'Grid cols', 10, 3, SOM_MAX_SIDE,
             only_if={'key': 'som_size', 'not': [SOM_SIZE_AUTO], 'why': SOM_AUTO_WHY}),
        _choice('som_init', 'som_init', 'Start', SOM_INIT_LINEAR, SOM_INIT_OPTIONS),
        _choice('som_training', 'som_training', 'Training', SOM_TRAIN_BATCH,
                SOM_TRAIN_OPTIONS),
        _int('som_rounds', 'som_rounds', 'Rounds', 20, 1, 500,
             only_if={'key': 'som_training', 'not': [SOM_TRAIN_SEQUENTIAL],
                      'why': 'Only used by Batch'}),
        _float('som_sigma', 'som_sigma', 'Sigma (σ) start', 1.0, 0.1, SOM_SIGMA_MAX, 0.1, 2,
               only_if={'key': 'som_training', 'not': [SOM_TRAIN_BATCH],
                        'why': SOM_BATCH_SIGMA_WHY}),
        _float('som_lr', 'som_lr', 'Learning rate', 0.5, 0.01, 1.0, 0.05, 3,
               only_if=dict(SOM_SEQUENTIAL_ONLY)),
        _int('som_n_iter', 'som_n_iter', 'Iterations', 2000, 100, 20000, 500,
             only_if=dict(SOM_SEQUENTIAL_ONLY)),
        _choice('som_final_algo', 'som_final_algo', 'Final clustering',
                'Hierarchical (Ward)', SOM_FINAL_ALGO_OPTIONS),
    ],
}
"""Every algorithm's parameters, in the order the Settings dialog shows them."""


def defaults():
    """Return the default of every parameter, keyed by configuration key.

    Returns:
        dict: ``{cfg_key: default}`` for every algorithm parameter.
    """
    return {p['cfg']: p['default'] for specs in ALGO_SETTINGS.values() for p in specs}


def panel_params(algo):
    """Return the side-panel specs for ``algo``: the cluster count, then every parameter.

    The cluster count is drawn as a slider, as before; every other number
    gets a number box with the Settings dialog's range, step and decimals.

    Args:
        algo (str): Algorithm name.

    Returns:
        list[dict]: Parameter specs in the side panel's schema format.
    """
    out = []
    if algo in K_LABELS:
        out.append(dict(key='k', label=K_LABELS[algo], type='int', default=4,
                        min=K_RANGE[0], max=K_RANGE[1], step=1, widget='slider',
                        help='', applies=True, only_if=None))
    for p in ALGO_SETTINGS.get(algo, []):
        spec = {k: v for k, v in p.items() if k != 'cfg'}
        spec.setdefault('help', '')
        spec.setdefault('only_if', None)
        spec['applies'] = True
        if p['type'] in ('int', 'float'):
            spec['widget'] = 'spin'
        out.append(spec)
    return out
