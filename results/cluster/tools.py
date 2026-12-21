"""Custom Cluster Test — exhaustive pipeline search against known components.

Standalone companion to ``dialog.py``.  It reads the same input data
and re-uses a few side-effect-free helpers when importable, but never modifies
the existing clustering behaviour.

You provide the components you prepared (for example ``Ag ; Ti ; Ce ; FeNiCo``)
and the tool sweeps a grid of complete pipelines — data type, scaling,
dimensionality reduction, algorithm and that algorithm's own hyper-parameters
(including the cluster count, left open) — scoring every result against the
ground truth derived from your component list, using external validity indices
(Adjusted Rand Index, AMI, V-measure, …) alongside the usual internal indices
(Silhouette, Calinski-Harabasz, …).

It answers two questions: which complete pipeline best reproduces your known
components, and which scoring metric to trust when no ground truth is available
(by correlating each internal metric against the external truth across the grid).

Ground truth is decided by each particle's elemental combination: a particle
belongs to a named component when the set of elements it contains is exactly the
set that component names, so ``107Ag``, ``197Au`` and ``107Ag+197Au`` are three
separate truth groups.  Everything else is the ``"other"`` group (unnamed
combinations, coincidences, outliers, background).  Nothing is excluded; a
pipeline that parks ``"other"`` particles in a noise label or its own cluster is
rewarded for it.

The engine (everything above the GUI guard) has no Qt dependency and is fully
usable and testable on its own.  The GUI is defined only when PySide6 imports.
"""

from __future__ import annotations

import re
import time
import threading
import itertools

import numpy as np

from sklearn.cluster import (
    KMeans, MiniBatchKMeans, AgglomerativeClustering, SpectralClustering,
    Birch, DBSCAN, OPTICS, MeanShift,
)
from sklearn.mixture import GaussianMixture
from sklearn.decomposition import PCA
from sklearn.manifold import TSNE
from sklearn.metrics import (
    adjusted_rand_score, adjusted_mutual_info_score,
    normalized_mutual_info_score, fowlkes_mallows_score,
    homogeneity_completeness_v_measure,
)
import logging
from results.utils_sort import sort_isotopes_by_mass
from results.cluster import eta
from results.cluster import helper as fit_helper
_itk_log = logging.getLogger("IsotopeTrack.results.cluster.tools")

try:
    import os as _os
    _os.environ.setdefault('NUMBA_THREADING_LAYER', 'workqueue')
    from umap import UMAP as _UMAP_CLS
    _UMAP_OK = True
except ImportError:
    _itk_log.debug("Handled exception in <module>")
    _UMAP_CLS = None
    _UMAP_OK = False

from utils.numba_guard import numba_serial

try:
    from results.cluster import prep as _prep
except ImportError:
    from . import prep as _prep

reduction_components = _prep.reduction_components
EMBED_DIMS = _prep.EMBED_DIMS
KEEP_ALL = _prep.KEEP_ALL
DR_METRIC_OPTIONS = _prep.DR_METRIC_OPTIONS
DR_PARAM_SPECS = _prep.DR_PARAM_SPECS
apply_reduction = _prep.apply_reduction
reduction_kwargs = _prep.reduction_kwargs
dr_defaults = _prep.dr_defaults
_supported_kwargs = _prep.supported_kwargs
_n_components_value = _prep.n_components_value
_learning_rate_value = _prep.learning_rate_value
_dr_params_str = _prep.dr_params_str
_non_default_dr_params = _prep.non_default_dr_params

try:
    from sklearn.cluster import HDBSCAN as _HDBSCAN_CLS
    _HDBSCAN_OK = True
except ImportError:
    _itk_log.debug("Handled exception in <module>")
    try:
        import hdbscan as _hm
        _HDBSCAN_CLS = _hm.HDBSCAN
        _HDBSCAN_OK = True
    except ImportError:
        _itk_log.debug("Handled exception in <module>")
        _HDBSCAN_CLS = None
        _HDBSCAN_OK = False

from results.compositional import (
    _apply_clr, _apply_ilr, _apply_robust_zscore,
)
from results.cluster.params import (
    SOM_INIT_LINEAR, SOM_INIT_OPTIONS, SOM_MAX_SIDE, SOM_SIGMA_MAX, SOM_SIZE_AUTO,
    SOM_SIZE_OPTIONS, SOM_TRAIN_BATCH, SOM_TRAIN_OPTIONS,
)

try:
    from results.cluster.dialog import (
        DATA_KEY_MAP, DENSITY_BASED_ALGOS, CVI_FUNCS, METRIC_REGISTRY,
        METRIC_OPTIONS, ON_OFF, SPECTRAL_AFFINITY_OPTIONS,
        SOM_FINAL_ALGO_OPTIONS, as_flag, effective_metric,
    )
    _HOST_OK = True
except Exception:
    _HOST_OK = False

    METRIC_OPTIONS = ['euclidean', 'manhattan', 'cosine', 'chebyshev',
                      'canberra', 'braycurtis', 'correlation']
    ON_OFF = ['off', 'on']
    SPECTRAL_AFFINITY_OPTIONS = ['rbf', 'nearest_neighbors']
    SOM_FINAL_ALGO_OPTIONS = ['Hierarchical (Ward)', 'Hierarchical (Average)',
                              'Hierarchical (Complete)',
                              'Hierarchical (Single)',
                              'K-Means', 'MiniBatch K-Means', 'Spectral']

    def as_flag(value, default):
        """Resolve a boolean estimator flag when the host dialog is absent.

        Args:
            value: ``'on'`` / ``'off'``, a boolean, or None.
            default (bool): Result when ``value`` is None or unrecognised.

        Returns:
            bool: The resolved flag.
        """
        if value is None:
            return default
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        if text in ('on', 'true', '1', 'yes'):
            return True
        if text in ('off', 'false', '0', 'no'):
            return False
        return default

    def effective_metric(name, params):
        """Return the metric a fit really uses when the host dialog is absent.

        Args:
            name (str): Algorithm key from :data:`ALGO_PARAM_SPECS`.
            params (dict): Concrete parameter values for one fit.

        Returns:
            str: Lower-case metric name, or ``''`` when none applies.
        """
        metric = str(params.get('metric', '') or '').lower()
        if name == 'Hierarchical' and params.get('linkage', 'ward') == 'ward':
            return 'euclidean'
        return metric

    DATA_KEY_MAP = {
        'Counts': 'elements',
        'Element Mass (fg)': 'element_mass_fg',
        'Particle Mass (fg)': 'particle_mass_fg',
        'Element Moles (fmol)': 'element_moles_fmol',
        'Particle Moles (fmol)': 'particle_moles_fmol',
        'Element Mass %': 'element_mass_fg',
        'Particle Mass %': 'particle_mass_fg',
        'Element Mole %': 'element_moles_fmol',
        'Particle Mole %': 'particle_moles_fmol',
    }
    DENSITY_BASED_ALGOS = {'DBSCAN', 'HDBSCAN', 'OPTICS', 'Mean Shift'}

    from sklearn.metrics import (
        silhouette_score, calinski_harabasz_score, davies_bouldin_score,
    )
    CVI_FUNCS = {
        'silhouette_scores':        lambda d, l: float(silhouette_score(d, l)),
        'calinski_harabasz_scores': lambda d, l: float(calinski_harabasz_score(d, l)),
        'davies_bouldin_scores':    lambda d, l: float(davies_bouldin_score(d, l)),
    }
    METRIC_REGISTRY = {
        'Silhouette':        {'key': 'silhouette_scores',        'direction': 'max'},
        'Calinski-Harabasz': {'key': 'calinski_harabasz_scores', 'direction': 'max'},
        'Davies-Bouldin':    {'key': 'davies_bouldin_scores',    'direction': 'min'},
    }


def _v_measure(truth, pred):
    """V-measure (harmonic mean of homogeneity and completeness)."""
    return float(homogeneity_completeness_v_measure(truth, pred)[2])


def _homogeneity(truth, pred):
    """Homogeneity score: each cluster contains a single truth class."""
    return float(homogeneity_completeness_v_measure(truth, pred)[0])


def _completeness(truth, pred):
    """Completeness score: each truth class falls into a single cluster."""
    return float(homogeneity_completeness_v_measure(truth, pred)[1])


EXTERNAL_METRICS = {
    'ARI': {
        'display': 'Adjusted Rand Index',
        'func': lambda t, p: float(adjusted_rand_score(t, p)),
        'direction': 'max', 'range': (-0.5, 1.0),
    },
    'AMI': {
        'display': 'Adjusted Mutual Information',
        'func': lambda t, p: float(adjusted_mutual_info_score(t, p)),
        'direction': 'max', 'range': (0.0, 1.0),
    },
    'NMI': {
        'display': 'Normalized Mutual Information',
        'func': lambda t, p: float(normalized_mutual_info_score(t, p)),
        'direction': 'max', 'range': (0.0, 1.0),
    },
    'V-measure': {
        'display': 'V-measure',
        'func': _v_measure,
        'direction': 'max', 'range': (0.0, 1.0),
    },
    'Homogeneity': {
        'display': 'Homogeneity',
        'func': _homogeneity,
        'direction': 'max', 'range': (0.0, 1.0),
    },
    'Completeness': {
        'display': 'Completeness',
        'func': _completeness,
        'direction': 'max', 'range': (0.0, 1.0),
    },
    'FMI': {
        'display': 'Fowlkes-Mallows Index',
        'func': lambda t, p: float(fowlkes_mallows_score(t, p)),
        'direction': 'max', 'range': (0.0, 1.0),
    },
}

DEFAULT_EXTERNAL_METRICS = ['ARI', 'AMI', 'V-measure']
PRIMARY_EXTERNAL_METRIC = 'ARI'

OTHER_LABEL_NAME = 'other'

#: Tolerance, in percentage points, applied to a component that declares target
#: percentages without an explicit ``~`` tolerance.
DEFAULT_COMPOSITION_TOL = 10.0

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

ALGORITHMS = list(ALGO_PARAM_SPECS.keys())

SWEEP_SEED = 42

SOM_QUALITY_COLS = ('SOM QE', 'SOM TE')
"""Sweep columns for a SOM row's quantization error and topographic error.

Both are lower-is-better and only exist for SOM rows; other rows show a dash.
TE is a fraction (0–1) of particles whose two closest neurons are not grid
neighbours.
"""

DATA_TYPES = list(DATA_KEY_MAP.keys())
SCALINGS = ['None', 'Robust Z-score', 'CLR', 'ILR']
DIM_REDUCTIONS = ['None', 'PCA', 't-SNE'] + (['UMAP'] if _UMAP_OK else [])

DEFAULT_DATA_TYPES = ['Counts']
DEFAULT_SCALINGS = ['None']
DEFAULT_DIM_REDUCTIONS = ['None']
DEFAULT_ALGORITHMS = ['K-Means']

_TOL_RE = re.compile(r'\s*[~±]\s*([0-9]*\.?[0-9]+)\s*%?\s*$')


def parse_components(text):
    """Parse a component string into ``[(name, [elements], spec), ...]``.

    Groups are separated by ``;`` or newlines.  Within a group, elements may be
    joined with ``+`` (``Fe+Ni+Co``) or written fused (``FeNiCo``, split on
    capital-letter boundaries).  ``Name=El1+El2`` gives an explicit label; for a
    fused token the label is kept exactly as typed.

    An element token may carry a **target percentage** written after a colon,
    and the group may end with a tolerance in percentage points::

        AgAu(1) = 107Ag:80 + 197Au:20 ~5
        AgAu(2) = 107Ag:50 + 197Au:50 ~5

    This is what lets two standards made of the same elements stay separate:
    without percentages both entries describe the identical elemental
    combination and only one of them can survive :func:`resolve_components`.
    Targets are normalised to sum to 100, so ``Ag:8+Au:2`` means the same thing
    as ``Ag:80+Au:20``.  When no tolerance is written,
    :data:`DEFAULT_COMPOSITION_TOL` applies.  An unreadable percentage degrades
    that one token to presence-only rather than dropping the element.

    Args:
        text (str): The raw components field.

    Returns:
        list[tuple[str, list[str], dict | None]]: Ordered component definitions.
        ``spec`` is None for a presence-only component, otherwise
        ``{'targets': {token: percent}, 'tol': float, 'raw_sum': float}``.
    """
    comps = []
    raw = [c.strip() for c in re.split(r'[;\n]', text) if c.strip()]
    for token in raw:
        name = None
        body = token
        if '=' in token:
            name, body = token.split('=', 1)
            name = name.strip()
            body = body.strip()

        tol = None
        m = _TOL_RE.search(body)
        if m:
            tol = float(m.group(1))
            body = body[:m.start()].strip()

        if '+' in body or ':' in body:
            parts = [e.strip() for e in body.split('+') if e.strip()]
        else:
            parts = re.findall(r'\d*[A-Z][a-z]?', body)
            if not parts:
                parts = [body]

        elems, targets = [], {}
        for part in parts:
            if ':' in part:
                tok, pct = part.split(':', 1)
                tok = tok.strip()
                try:
                    targets[tok] = float(pct.strip().rstrip('%'))
                except ValueError:
                    pass
                elems.append(tok)
            else:
                elems.append(part)
        elems = [e for e in elems if e]

        spec = None
        if targets:
            raw_sum = float(sum(targets.values()))
            if raw_sum > 0:
                targets = {k: v / raw_sum * 100.0 for k, v in targets.items()}
            spec = {'targets': targets,
                    'tol': DEFAULT_COMPOSITION_TOL if tol is None else tol,
                    'raw_sum': raw_sum}

        if name is None:
            name = body
        comps.append((name, elems, spec))
    return comps


def _element_symbol(label):
    """Bare element symbol from a column or component token.

    ``107Ag`` -> ``Ag``, ``48Ti`` -> ``Ti``, ``Ce`` -> ``Ce``.

    Args:
        label (str): A column name or a component's element token.

    Returns:
        str: The element symbol, or the stripped input when none is found.
    """
    import re
    m = re.search(r'[A-Z][a-z]?', str(label))
    return m.group(0) if m else str(label).strip()


def resolve_components(components, elements):
    """Match parsed components to data columns and report what was dropped.

    A component's element tokens are matched to columns first by exact name
    (``107Ag`` to a ``107Ag`` column) and otherwise by bare symbol (``Ag`` to
    whichever silver column comes first), so isotope prefixes are optional.

    Three things cause a component — or part of one — to be discarded, and every
    one of them is recorded rather than applied silently:

    * an element token that matches no column in the data;
    * a component whose name was already used by an earlier entry;
    * a component whose element set is identical to an earlier component's **and
      neither declares target percentages**, since presence matching alone could
      never separate the two.

    Two components *may* share an element set when both declare percentages —
    that is how ``AgAu(1)`` and ``AgAu(2)`` coexist.  If one of a colliding pair
    declares percentages and the other does not, the bare one is rejected: it
    would swallow every particle of that combination before the composition
    stage ever ran.

    Args:
        components (list[tuple]): Output of :func:`parse_components`. Entries may
            be ``(name, elements)`` or ``(name, elements, spec)``; a 2-tuple is
            treated as presence-only.
        elements (list[str]): Active element column names.

    Returns:
        dict: ``{'names', 'colsets', 'specs', 'unknown_elements',
            'duplicate_names', 'duplicate_sets', 'empty_components',
            'partial_percentages', 'renormalised', 'issues'}``.  ``names``,
        ``colsets`` and ``specs`` are the accepted components, aligned; a
        ``specs`` entry is None for a presence-only component, otherwise
        ``{'targets': {column_index: percent}, 'tol': float}``.  ``issues`` is a
        list of human-readable strings suitable for showing under the input
        field.
    """
    elem_index = {e: i for i, e in enumerate(elements)}
    sym_index = {}
    for i, e in enumerate(elements):
        sym_index.setdefault(_element_symbol(e), i)

    names, colsets, specs = [], [], []
    unknown_elements, duplicate_names = [], []
    duplicate_sets, empty_components = [], []
    partial_percentages, renormalised = [], []
    seen_sets = {}

    for entry in components:
        if len(entry) >= 3:
            name, elems, spec = entry[0], entry[1], entry[2]
        else:
            name, elems, spec = entry[0], entry[1], None
        present, missing = [], []
        token_col = {}
        for e in elems:
            if e in elem_index:
                present.append(e)
                token_col[e] = elem_index[e]
            elif _element_symbol(e) in sym_index:
                col = sym_index[_element_symbol(e)]
                present.append(elements[col])
                token_col[e] = col
            else:
                missing.append(e)
        if not present:
            # The whole entry is unusable; naming it is clearer than listing
            # its element tokens separately.
            empty_components.append(name)
            continue
        if name in names:
            duplicate_names.append(name)
            continue
        cols = frozenset(elem_index[c] for c in present)
        prior = seen_sets.get(cols)
        if prior is not None and not (prior['spec'] and spec):
            duplicate_sets.append((name, prior['name']))
            continue
        for e in missing:
            if e not in unknown_elements:
                unknown_elements.append(e)

        resolved_spec = None
        if spec:
            targets = {}
            for tok, pct in spec.get('targets', {}).items():
                col = token_col.get(tok)
                if col is None:
                    col = elem_index.get(tok)
                    if col is None and _element_symbol(tok) in sym_index:
                        col = sym_index[_element_symbol(tok)]
                if col is not None and col in cols:
                    targets[col] = float(pct)
            uncovered = sorted(cols - set(targets))
            if uncovered:
                partial_percentages.append(
                    (name, [elements[c] for c in uncovered]))
                for c in uncovered:
                    targets[c] = 0.0
            raw_sum = float(spec.get('raw_sum') or 0.0)
            if raw_sum > 0 and abs(raw_sum - 100.0) > 0.5:
                renormalised.append((name, raw_sum))
            resolved_spec = {'targets': targets,
                             'tol': float(spec.get('tol',
                                                   DEFAULT_COMPOSITION_TOL))}

        seen_sets[cols] = {'name': name, 'spec': resolved_spec}
        names.append(name)
        colsets.append(cols)
        specs.append(resolved_spec)

    def _join(items):
        """Quote and comma-join a list of tokens for a message."""
        return ", ".join("'%s'" % i for i in items)

    issues = []
    if empty_components:
        issues.append("%s not in your data (ignored)" % _join(empty_components))
    if unknown_elements:
        issues.append("element%s %s not in your data (dropped from their group)"
                      % ('' if len(unknown_elements) == 1 else 's',
                         _join(unknown_elements)))
    if duplicate_names:
        issues.append("%s listed twice (ignored)" % _join(duplicate_names))
    if duplicate_sets:
        issues.append("; ".join(
            "'%s' has the same elements as '%s' with no percentages to tell "
            "them apart (ignored)" % (dup, first)
            for dup, first in duplicate_sets))
    if partial_percentages:
        issues.append("; ".join(
            "'%s' gives no percentage for %s (treated as 0%%)"
            % (nm, _join(cols)) for nm, cols in partial_percentages))
    if renormalised:
        issues.append("; ".join(
            "'%s' percentages sum to %g, rescaled to 100" % (nm, s)
            for nm, s in renormalised))
    return {
        'names': names,
        'colsets': colsets,
        'specs': specs,
        'composition_count': len([s for s in specs if s]),
        'unknown_elements': unknown_elements,
        'duplicate_names': duplicate_names,
        'duplicate_sets': duplicate_sets,
        'empty_components': empty_components,
        'partial_percentages': partial_percentages,
        'renormalised': renormalised,
        'issues': issues,
    }


def build_ground_truth(raw_matrix, elements, components, other_flags=None,
                       presence_threshold=0.0, composition_matrix=None):
    """Assign each particle to a named component or to ``"other"``.

    Matching runs in two stages.

    **Stage one — elemental combination.** The set of elements actually present
    in a particle must equal the set of elements named by the component.  This is
    what makes single-metal and alloy standards separable — ``107Ag`` matches
    particles carrying silver and nothing else, while ``107Ag+197Au`` matches
    particles carrying both.  An element counts as present when its share of that
    particle's total signal reaches ``presence_threshold``; the default of 0
    accepts any non-zero value.

    **Stage two — composition.** When several components claim the same elemental
    combination, every one of them declares target percentages (see
    :func:`parse_components`), and each particle in that combination goes to the
    nearest target — provided it lies inside that component's tolerance.  The
    distance is the largest absolute deviation, in percentage points, across the
    component's elements, so ``~5`` reads as "every element within 5 points of
    its target".  Percentages are taken over the component's **own** elements
    only, renormalised to 100, so a trace of an unrelated element cannot shift
    an alloy's ratio.  A particle inside no candidate's tolerance becomes
    ``"other"`` rather than being forced into the closer of two wrong answers.

    Particles matching no component — and particles with no signal — become
    ``"other"``.  An optional boolean ``other_flags`` mask forces rows to
    ``"other"`` regardless of composition; this is where a future
    coincidence/outlier tag plugs in.  Nothing is dropped.

    Args:
        raw_matrix (np.ndarray): Pre-scaling matrix ``(n_particles, n_elements)``
            of non-negative element intensities, used for presence matching.
        elements (list[str]): Column names aligned to ``raw_matrix`` columns.
        components (list[tuple]): Output of :func:`parse_components`.
        other_flags (np.ndarray or None): Optional boolean mask forcing rows to
            ``"other"``.
        presence_threshold (float): Minimum fraction (0–1) of a particle's total
            signal an element must carry to count as present.
        composition_matrix (np.ndarray or None): Matrix the stage-two
            percentages are computed from, same shape as ``raw_matrix``. Pass the
            element-mass matrix so targets read as mass %. Defaults to
            ``raw_matrix``, in which case they read as signal %.

    Returns:
        dict: ``{'labels', 'names', 'name_to_id', 'other_id', 'counts',
                 'unmatched', 'specs', 'composition_basis',
                 'outside_tolerance'}``. ``outside_tolerance`` counts particles
        sent to ``"other"`` by stage two alone.
    """
    resolved = resolve_components(components, elements)
    comp_names = resolved['names']
    comp_colsets = resolved['colsets']
    comp_specs = resolved.get('specs') or [None] * len(comp_names)

    names = comp_names + [OTHER_LABEL_NAME]
    name_to_id = {n: i for i, n in enumerate(names)}
    other_id = name_to_id[OTHER_LABEL_NAME]

    n = raw_matrix.shape[0]
    outside = 0
    basis = 'none'

    if n == 0 or raw_matrix.shape[1] == 0:
        labels = np.full(n, other_id, dtype=int)
    else:
        # Which set of column indices does each particle actually contain?
        m = np.asarray(raw_matrix, dtype=float)
        m = np.where(np.isfinite(m) & (m > 0), m, 0.0)
        totals = m.sum(axis=1)
        with np.errstate(invalid='ignore', divide='ignore'):
            frac = np.where(totals[:, None] > 0, m / totals[:, None], 0.0)
        thr = max(float(presence_threshold), 0.0)
        mask = (m > 0) & (frac >= thr) if thr > 0 else (m > 0)
        # Guard: never let the threshold empty out a particle that had signal.
        empty = (~mask.any(axis=1)) & (totals > 0)
        if empty.any():
            mask[empty, np.argmax(m[empty], axis=1)] = True

        set_to_ids = {}
        for cid, cols in enumerate(comp_colsets):
            set_to_ids.setdefault(cols, []).append(cid)
        set_to_id = {cols: ids[0] for cols, ids in set_to_ids.items()}

        # Group identical presence patterns so the dict lookup runs once per
        # distinct combination rather than once per particle.
        patterns, inverse = np.unique(mask, axis=0, return_inverse=True)
        pat_ids = np.array(
            [set_to_id.get(frozenset(np.flatnonzero(row).tolist()), other_id)
             for row in patterns], dtype=int)
        labels = pat_ids[inverse.ravel()]
        labels[totals <= 0] = other_id

        if any(comp_specs):
            cm = m if composition_matrix is None else np.asarray(
                composition_matrix, dtype=float)
            if cm.shape != m.shape:
                cm, basis = m, 'presence matrix (shape mismatch)'
            else:
                cm = np.where(np.isfinite(cm) & (cm > 0), cm, 0.0)
                basis = ('presence matrix' if composition_matrix is None
                         else 'supplied matrix')
                if not cm.any():
                    cm, basis = m, 'presence matrix (supplied was empty)'

            for cols, cands in set_to_ids.items():
                specced = [c for c in cands if comp_specs[c]]
                if not specced:
                    continue
                rows = np.flatnonzero(np.isin(labels, cands))
                if rows.size == 0:
                    continue
                idx = sorted(cols)
                sub = cm[np.ix_(rows, idx)]
                sub_tot = sub.sum(axis=1)
                with np.errstate(invalid='ignore', divide='ignore'):
                    pct = np.where(sub_tot[:, None] > 0,
                                   sub / np.where(sub_tot[:, None] > 0,
                                                  sub_tot[:, None], 1.0) * 100.0,
                                   np.nan)
                best = np.full(rows.size, other_id, dtype=int)
                best_dev = np.full(rows.size, np.inf)
                for c in specced:
                    tgt = np.array([comp_specs[c]['targets'].get(col, 0.0)
                                    for col in idx], dtype=float)
                    dev = np.max(np.abs(pct - tgt[None, :]), axis=1)
                    take = (np.isfinite(dev)
                            & (dev <= float(comp_specs[c]['tol']))
                            & (dev < best_dev))
                    best[take] = c
                    best_dev[take] = dev[take]
                labels[rows] = best
                outside += int(np.sum(best == other_id))
    labels = np.asarray(labels, dtype=int)

    if other_flags is not None:
        labels[np.asarray(other_flags, dtype=bool)] = other_id

    counts = {nm: int(np.sum(labels == name_to_id[nm])) for nm in names}
    return {
        'labels': labels,
        'names': names,
        'name_to_id': name_to_id,
        'other_id': other_id,
        'counts': counts,
        'unmatched': counts[OTHER_LABEL_NAME],
        'specs': comp_specs,
        'composition_basis': basis,
        'outside_tolerance': outside,
        'issues': resolved['issues'],
    }


def _row_for_particle(p, data_type, elements):
    """Build one matrix row for a particle in the requested representation.

    Args:
        p (dict): A particle record.
        data_type (str): A key from :data:`DATA_TYPES`.
        elements (list[str]): Element columns, in order.

    Returns:
        list[float]: The row values for the requested data type.
    """
    dk = DATA_KEY_MAP.get(data_type, 'elements')
    raw = p.get(dk, {})
    d = raw if isinstance(raw, dict) else {}
    if data_type in ('Element Mass %', 'Particle Mass %',
                     'Element Mole %', 'Particle Mole %'):
        if 'Mass %' in data_type:
            total = (sum(d.get(e, 0) for e in elements)
                     if data_type == 'Element Mass %'
                     else p.get('particle_mass_fg', 0))
        else:
            total = (sum(d.get(e, 0) for e in elements)
                     if data_type == 'Element Mole %'
                     else p.get('particle_moles_fmol', 0))
        return [(d.get(e, 0) / total * 100 if total > 0 else 0) for e in elements]
    return [d.get(e, 0) for e in elements]


def _freeze_params(params):
    """Return a hashable, order-independent key for a parameter dict."""
    return tuple(sorted((str(k), str(v)) for k, v in (params or {}).items()))



class Preprocessor:
    """Builds and caches preprocessed matrices for the sweep.

    Each ``(data_type, scaling, dim_reduction, params)`` matrix is computed once
    and reused across every algorithm and cluster count, which is what keeps a large
    grid tractable.  The kept-row set is fixed once from the count matrix so
    ground-truth labels stay aligned across all data types.
    """

    def __init__(self, particle_data, elements, filter_zeros=True,
                 tsne_random_state=42, min_type_count=1):
        """Initialise the cache and the fixed kept-row mask.

        Args:
            particle_data (list[dict]): Particle records.
            elements (list[str]): Active element columns, in order.
            filter_zeros (bool): Drop all-zero rows to match the host pipeline.
            tsne_random_state (int): Seed for reproducible t-SNE.
            min_type_count (int): Minimum number of particles that must share an
                elemental combination (the set of elements present) for that
                combination to be kept. A particle is dropped when its
                combination occurs fewer than ``min_type_count`` times across
                the (zero-filtered) data. ``1`` disables the filter. This
                mirrors the host pipeline's "Min. particles per type" control.
        """
        self.elements = list(elements)
        self.tsne_rs = tsne_random_state
        self.min_type_count = max(1, int(min_type_count))
        self.runner = None

        counts = np.array([_row_for_particle(p, 'Counts', self.elements)
                           for p in particle_data], dtype=float)
        if counts.size == 0:
            self.keep_mask = np.zeros(len(particle_data), dtype=bool)
        elif filter_zeros:
            self.keep_mask = np.any(counts > 0, axis=1)
        else:
            self.keep_mask = np.ones(len(counts), dtype=bool)

        if self.min_type_count > 1 and counts.size and self.keep_mask.any():
            from collections import Counter
            kept_idx = np.where(self.keep_mask)[0]
            signatures = [frozenset(np.where(counts[i] > 0)[0]) for i in kept_idx]
            type_counts = Counter(signatures)
            for i, sig in zip(kept_idx, signatures):
                if type_counts[sig] < self.min_type_count:
                    self.keep_mask[i] = False

        self._particles = [p for p, k in zip(particle_data, self.keep_mask) if k]
        self._raw_cache = {}
        self._scaled_cache = {}
        self._reduced_cache = {}

    @property
    def n_rows(self):
        """Number of kept particles."""
        return len(self._particles)

    def raw_matrix(self, data_type):
        """Return the kept, unscaled matrix for ``data_type`` (cached)."""
        if data_type not in self._raw_cache:
            self._raw_cache[data_type] = np.array(
                [_row_for_particle(p, data_type, self.elements)
                 for p in self._particles], dtype=float)
        return self._raw_cache[data_type]

    def counts_matrix(self):
        """Return the kept count matrix used to build ground truth."""
        return self.raw_matrix('Counts')

    def _scaled(self, data_type, scaling):
        """Return the scaled matrix for one ``(data_type, scaling)`` (cached)."""
        key = (data_type, scaling)
        if key in self._scaled_cache:
            return self._scaled_cache[key]
        m = self.raw_matrix(data_type)
        if scaling == 'Robust Z-score':
            out = _apply_robust_zscore(m)
        elif scaling == 'CLR':
            out = _apply_clr(m)
        elif scaling == 'ILR':
            out = _apply_ilr(m)
        else:
            out = m.astype(np.float64)
        self._scaled_cache[key] = out
        return out

    def matrix(self, data_type, scaling, dim_reduction, params=None):
        """Return the fully preprocessed matrix for one pipeline (cached).

        Args:
            data_type (str): A key from :data:`DATA_TYPES`.
            scaling (str): A key from :data:`SCALINGS`.
            dim_reduction (str): A key from :data:`DIM_REDUCTIONS`.
            params (dict or None): Reduction parameters, as built by
                :func:`build_dr_param_grid`. None runs the reduction at its
                spec defaults, which reproduce the historical behaviour.

        Returns:
            np.ndarray: The reduced matrix.
        """
        params = dict(params or {})
        key = (data_type, scaling, dim_reduction, _freeze_params(params))
        if key in self._reduced_cache:
            return self._reduced_cache[key]
        m = self._scaled(data_type, scaling)
        if m.shape[1] > 1:
            if self.runner is not None:
                m = self.runner.reduce(dim_reduction, m, params, self.tsne_rs)
            else:
                m = apply_reduction(dim_reduction, m, params,
                                    default_random_state=self.tsne_rs)
        self._reduced_cache[key] = m
        return m


def zero_row_count(data):
    """Count rows that are zero in every column.

    Args:
        data (np.ndarray): A preprocessed data matrix.

    Returns:
        int: Number of all-zero rows.
    """
    arr = np.atleast_2d(np.asarray(data, dtype=float))
    if arr.size == 0:
        return 0
    return int(np.sum(~np.any(arr != 0, axis=1)))


def constant_row_count(data):
    """Count rows whose values are identical across every column.

    Args:
        data (np.ndarray): A preprocessed data matrix.

    Returns:
        int: Number of rows with zero variance, all-zero rows included.
    """
    arr = np.atleast_2d(np.asarray(data, dtype=float))
    if arr.size == 0 or arr.shape[1] < 2:
        return 0
    return int(np.sum(np.ptp(arr, axis=1) == 0))


def metric_undefined(name, params, data):
    """Return True when the chosen metric has no defined answer on ``data``.

    Three of the offered metrics are undefined for degenerate rows, and the
    failure modes differ in how loudly they announce themselves:

    * ``cosine`` measures the angle between two vectors, and the zero vector
      has no direction. Agglomerative clustering refuses the fit outright;
      the density algorithms quietly substitute a distance of exactly 1 to
      every other point, which is worse — a meaningless number that still
      produces a leaderboard entry.
    * ``correlation`` divides by each row's standard deviation, so any row
      that is constant across its columns yields NaN distances. scikit-learn
      does not raise; it clusters the NaNs.
    * ``braycurtis`` is a ratio whose denominator is the summed magnitude of
      both rows, so a pair of all-zero rows gives 0/0.

    A fourth case is about the sign of the data rather than degenerate rows.
    ``braycurtis`` and ``canberra`` are abundance measures: both were defined
    for non-negative compositions, and both divide a sum of absolute
    differences by a sum that is only guaranteed positive when the inputs are.
    On signed input the denominator can approach zero from either side or
    cancel outright, so the distance is unbounded, can fall outside its nominal
    range, and orders points by an artefact of the cancellation. Raw counts,
    masses and percentages are non-negative, so the pair is well defined there
    — but every dimensionality reduction offered here centres its output, and
    the t-SNE and UMAP embeddings are signed by construction. Those fits used
    to run and score, producing plausible-looking numbers with nothing behind
    them, which is exactly the failure this function exists to prevent, so a
    negative entry anywhere in the matrix now rules the metric out.

    All-zero and constant rows are ordinary here rather than a sign of bad
    data — a particle with no calibrated mass in a mass-based data type, a
    percentage row whose total is zero, a perfectly balanced composition under
    CLR, or a particle sitting exactly on the median under a robust z-score
    all produce one. Detecting this up front lets the sweep record a precise
    reason and move on, instead of paying for a fit that will raise or, worse,
    silently return nonsense. The check is structural rather than a full
    distance-matrix scan, so it costs one pass over the data.

    Args:
        name (str): Algorithm key from :data:`ALGO_PARAM_SPECS`.
        params (dict): Concrete parameter values for one fit.
        data (np.ndarray): The preprocessed matrix about to be clustered.

    Returns:
        bool: True when the configuration must be skipped.
    """
    metric = effective_metric(name, params)
    if metric in ('braycurtis', 'canberra'):
        arr = np.asarray(data)
        if arr.size and np.nanmin(arr) < 0:
            return True
    if metric in ('cosine', 'braycurtis'):
        return zero_row_count(data) > 0
    if metric == 'correlation':
        return constant_row_count(data) > 0
    return False


def run_algorithm(name, params, data, som_runner=None, capture=None):
    """Fit one algorithm with explicit ``params`` and return integer labels.

    Estimator construction is implemented here rather than delegated to the host
    so the host code stays untouched and parameters can vary freely from the
    sweep grid.

    Args:
        name (str): Algorithm key from :data:`ALGO_PARAM_SPECS`.
        params (dict): Concrete parameter values (includes ``k`` for K-based
            algorithms).
        data (np.ndarray): Preprocessed data matrix.
        som_runner (callable or None): Optional hook for the host's SOM. Called
            as ``som_runner(k, data, som_params)`` where ``som_params`` carries
            the per-fit map hyperparameters (``som_rows``, ``som_cols``,
            ``som_sigma``, ``som_lr``, ``som_n_iter``, ``som_final_algo``); a
            two-argument ``som_runner(k, data)`` is still accepted for backward
            compatibility. Required for ``name == 'SOM'``; without it that
            algorithm is silently skipped (returns ``None``).

    Returns:
        np.ndarray or None: Integer labels (``-1`` = noise) or ``None`` on
            failure / unsupported configuration.
    """
    def _go(est):
        """Fit ``est``, handing the fitted estimator back through ``capture``.

        The detail view beside the Cluster Lab scatter reads quantities the
        estimator keeps — the reachability ordering, the mixing weights, the
        merge heights — so it can describe the fit that produced the labels
        rather than approximating it from the labels alone.

        Args:
            est: An unfitted scikit-learn clusterer.

        Returns:
            np.ndarray: Integer labels.
        """
        labels = est.fit_predict(data)
        if capture is not None:
            capture['estimator'] = est
        return labels

    if metric_undefined(name, params, data):
        _itk_log.debug("Skipped %s: %s metric is undefined on this matrix",
                       name, effective_metric(name, params))
        return None

    try:
        k = int(params.get('k', 2))
        if name == 'K-Means':
            return _go(KMeans(n_clusters=k, random_state=42,
                              n_init=int(params.get('n_init', 10)),
                              max_iter=int(params.get('max_iter', 300)),
                              tol=float(params.get('tol', 1e-4)),
                              algorithm=params.get('algorithm', 'lloyd')
                              ))
        if name == 'MiniBatch K-Means':
            return _go(MiniBatchKMeans(
                n_clusters=k, random_state=42,
                n_init=int(params.get('n_init', 3)),
                batch_size=int(params.get('batch_size', 1024)),
                max_iter=int(params.get('max_iter', 100)),
                max_no_improvement=int(params.get('max_no_improvement', 10)),
                reassignment_ratio=float(params.get('reassignment_ratio', 0.01))
                ))
        if name == 'Hierarchical':
            linkage = params.get('linkage', 'ward')
            metric = effective_metric(name, params) or 'euclidean'
            return _go(AgglomerativeClustering(n_clusters=k, linkage=linkage,
                                               metric=metric,
                                               compute_distances=True))
        if name == 'Spectral':
            aff = params.get('affinity', 'rbf')
            kw = dict(n_clusters=k, random_state=42, affinity=aff,
                      n_init=int(params.get('n_init', 10)),
                      assign_labels=params.get('assign_labels', 'kmeans'))
            if aff == 'nearest_neighbors':
                kw['n_neighbors'] = int(params.get('n_neighbors', 10))
            else:
                kw['gamma'] = float(params.get('gamma', 1.0))
            return _go(SpectralClustering(**kw))
        if name == 'Birch':
            return _go(Birch(n_clusters=k,
                         threshold=float(params.get('threshold', 0.5)),
                         branching_factor=int(params.get('branching_factor', 50))
                         ))
        if name == 'Gaussian Mixture':
            return _go(GaussianMixture(
                n_components=k, random_state=42,
                covariance_type=params.get('covariance_type', 'full'),
                n_init=int(params.get('n_init', 1)),
                init_params=params.get('init_params', 'kmeans'),
                tol=float(params.get('tol', 1e-3)),
                reg_covar=float(params.get('reg_covar', 1e-6))
            ))
        if name == 'DBSCAN':
            return _go(DBSCAN(eps=float(params.get('eps', 0.5)),
                          min_samples=int(params.get('min_samples', 5)),
                          metric=params.get('metric', 'euclidean'),
                          algorithm=params.get('algorithm', 'auto'),
                          leaf_size=int(params.get('leaf_size', 30))))
        if name == 'HDBSCAN':
            if not _HDBSCAN_OK or _HDBSCAN_CLS is None:
                return None
            max_size = int(params.get('max_cluster_size', 0))
            with numba_serial("HDBSCAN (sweep)"):
                return _go(_HDBSCAN_CLS(
                    min_cluster_size=int(params.get('min_cluster_size', 5)),
                    min_samples=int(params.get('min_samples', 5)),
                    metric=params.get('metric', 'euclidean'),
                    cluster_selection_method=params.get(
                        'cluster_selection_method', 'eom'),
                    cluster_selection_epsilon=float(
                        params.get('cluster_selection_epsilon', 0.0)),
                    alpha=float(params.get('alpha', 1.0)),
                    max_cluster_size=max_size if max_size > 0 else None,
                    allow_single_cluster=as_flag(
                        params.get('allow_single_cluster'), False)))
        if name == 'OPTICS':
            max_eps = float(params.get('max_eps', 0.0))
            min_size = int(params.get('min_cluster_size', 0))
            kw = dict(min_samples=int(params.get('min_samples', 5)),
                      metric=params.get('metric', 'euclidean'),
                      cluster_method=params.get('cluster_method', 'xi'),
                      max_eps=max_eps if max_eps > 0 else np.inf,
                      predecessor_correction=as_flag(
                          params.get('predecessor_correction'), True))
            if kw['cluster_method'] == 'xi':
                kw['xi'] = float(params.get('xi', 0.05))
            if min_size > 0:
                kw['min_cluster_size'] = min(min_size, len(data))
            return _go(OPTICS(**kw))
        if name == 'Mean Shift':
            bw = float(params.get('bandwidth', 0.0))
            kw = {'min_bin_freq': int(params.get('min_bin_freq', 1)),
                  'max_iter': int(params.get('max_iter', 300)),
                  'cluster_all': as_flag(params.get('cluster_all'), True)}
            if bw > 0:
                kw['bandwidth'] = bw
            return _go(MeanShift(**kw))
        if name == 'SOM' and som_runner is not None:
            som_keys = ALGO_PARAM_SPECS['SOM'].get('som_param_keys', ())
            som_params = {key: params[key] for key in som_keys if key in params}
            try:
                labels = som_runner(k, data, som_params)
                if capture is not None:
                    capture['som_quality'] = getattr(som_runner, 'last_quality', None)
                return labels
            except TypeError:
                _itk_log.exception("Handled exception in run_algorithm")
                return som_runner(k, data)
    except Exception:
        _itk_log.exception("Handled exception in run_algorithm")
        return None
    return None


def make_host_som_runner(host_dialog):
    """Build a SOM runner that does not disturb the host's SOM tab state.

    The host's :meth:`_run_som` has a deliberate side effect: it stashes the
    trained map on ``host_dialog._som_obj`` and the per-neuron labels on
    ``host_dialog._som_neuron_labels`` so the SOM tab can redraw the U-matrix,
    hit-count and cluster grid without retraining. The host's own evaluation
    sweep (``_evaluate_data``) backs those two attributes up before it runs and
    restores them afterwards, precisely so a sweep does not overwrite the SOM
    produced by the user's actual ② Cluster run.

    A custom sweep fits a SOM for every cluster count and preprocessing combo,
    and the detail panel re-fits on row selection, so without the same guard the
    host's SOM tab would end up showing whichever arbitrary grid cell was fitted
    last. This wrapper reproduces the host's save/restore around every call, so
    the sweep can use the identical SOM implementation while leaving the host's
    displayed SOM untouched.

    The per-fit SOM hyperparameters (``som_rows``, ``som_cols``, ``som_sigma``,
    ``som_lr``, ``som_n_iter``, ``som_final_algo``) are overlaid onto a shallow
    copy of the host configuration for the duration of each call, so the sweep
    can vary the whole map geometry without mutating ``node.config``. Keys the
    sweep does not specify fall back to the host's current configuration values.

    After each call the runner's ``last_quality`` attribute holds the trained
    map's quantization and topographic errors (``{'qe', 'te'}``), for the
    sweep table.

    Args:
        host_dialog (QDialog): The owning clustering dialog exposing
            ``_run_som`` and ``node.config``.

    Returns:
        callable or None: ``f(k, data, som_params=None) -> labels`` mirroring the
            host's SOM, or ``None`` if the host cannot run a SOM.
    """
    if host_dialog is None or not hasattr(host_dialog, '_run_som'):
        return None

    def _runner(k, data, som_params=None):
        """Fit the host SOM for ``k`` clusters with optional per-fit params.

        Args:
            k (int): Final cluster count.
            data (np.ndarray): Preprocessed matrix to train the map on.
            som_params (dict or None): Optional overrides for the map
                hyperparameters; missing keys inherit the host configuration.

        Returns:
            np.ndarray or None: Cluster label per row.
        """
        obj_backup = getattr(host_dialog, '_som_obj', None)
        labels_backup = getattr(host_dialog, '_som_neuron_labels', None)
        cfg = dict(host_dialog.node.config)
        if som_params:
            cfg.update(som_params)
        _runner.last_quality = None
        try:
            labels = host_dialog._run_som(k, data, cfg)
            _runner.last_quality = getattr(getattr(host_dialog, '_som_obj', None),
                                           'quality', None)
            return labels
        finally:
            host_dialog._som_obj = obj_backup
            host_dialog._som_neuron_labels = labels_backup

    _runner.last_quality = None
    return _runner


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
        :data:`DIM_REDUCTIONS`.
    """
    out = {}
    for name in (dim_reductions or []):
        out.setdefault(name, {})
    for name, sel in (dr_selections or {}).items():
        out[name] = dict(sel or {})
    order = {n: i for i, n in enumerate(DIM_REDUCTIONS)}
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



def _best_dr_suffix(row):
    """Return ``" [perplexity=50, ...]"`` for a result row, or an empty string.

    Kept separate from :func:`_dr_params_str` because the summary line reads
    better without brackets when a pipeline used no reduction at all.

    Args:
        row (dict): A leaderboard result row.

    Returns:
        str: The bracketed parameter string, or ``''``.
    """
    txt = row.get('dr_params_str') or _dr_params_str(row.get('dim_reduction'),
                                                     row.get('dr_params'))
    return f" [{txt}]" if txt else ''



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


def _params_str(algo, params):
    """Return a compact human-readable parameter string for a result row."""
    order = list(ALGO_PARAM_SPECS[algo]['params'].keys())
    return ', '.join(f"{k}={params[k]}" for k in order if k in params)


class HelperRunner:
    """Run a sweep's fits, reductions and indices in a helper process.

    Pressing Stop ends the one in progress at once (it raises
    :class:`results.cluster.helper.StopRequested`), and :func:`run_sweep`
    returns everything finished before it. A SOM fit uses the clustering
    window's own SOM there, started from the window's settings; without them,
    or when the helper cannot run, the work happens in the app.

    Args:
        helper (results.cluster.helper.Helper): The helper process.
        stop_event (threading.Event): Set by Stop.
        host_config (dict or None): The clustering window's settings, for SOM.
    """

    def __init__(self, helper, stop_event, host_config=None):
        self.helper = helper
        self.stop_event = stop_event
        self.host_config = host_config

    def _failed(self, exc):
        """Stop using a helper that failed; later work runs in the app."""
        _itk_log.warning("Sweep helper unavailable, running in the app instead: %s", exc)
        if self.helper is not None:
            self.helper.kill()
        self.helper = None

    def fit(self, algo, params, data, som_runner=None, capture=None):
        """Fit one pipeline, as :func:`run_algorithm` would.

        Args:
            capture (dict or None): Receives ``'som_quality'`` for a SOM fit.
        """
        som_here = algo == 'SOM' and (self.host_config is None or som_runner is None)
        if self.helper is not None and not som_here:
            try:
                return self.helper.sweep_fit(algo, params, data, self.stop_event,
                                             cfg=self.host_config if algo == 'SOM' else None,
                                             capture=capture)
            except fit_helper.HelperFailed as exc:
                self._failed(exc)
        return run_algorithm(algo, params, data, som_runner=som_runner, capture=capture)

    def reduce(self, method, matrix, params, random_state):
        """Reduce a matrix, as :func:`apply_reduction` would."""
        if self.helper is not None:
            try:
                out, _ = self.helper.reduce(method, matrix, params, self.stop_event,
                                            default_random_state=random_state)
                return out
            except fit_helper.HelperFailed as exc:
                self._failed(exc)
        return apply_reduction(method, matrix, params, default_random_state=random_state)

    def score(self, key, data, labels):
        """One validity index on the non-noise particles."""
        if self.helper is not None:
            try:
                return self.helper.metric(key, data, labels, self.stop_event, drop_noise=True)
            except fit_helper.HelperFailed as exc:
                self._failed(exc)
        mask = labels >= 0
        return CVI_FUNCS[key](data[mask], labels[mask])


def run_sweep(particle_data, elements, components, *,
              data_types, scalings, dim_reductions=None, dr_selections=None,
              algo_selections, internal_metrics, external_metrics,
              other_flags=None, filter_zeros=True,
              truth_presence_threshold=0.0,
              min_type_count=1, min_clusters=2, max_clusters=30,
              som_runner=None, progress_cb=None, cancel_event=None, runner=None):
    """Run the full pipeline grid and score every result against ground truth.

    Args:
        particle_data (list[dict]): Particle records.
        elements (list[str]): Active element columns.
        components (list[tuple]): Parsed component definitions.
        data_types / scalings (list[str]): Axis selections.
        dim_reductions (list[str] or None): Reduction names to run at their
            default parameters. Kept for callers written before reductions were
            parameterised.
        dr_selections (dict or None): ``{reduction: {param: [values]}}``. Each
            reduction contributes one preprocessing pipeline per parameter
            combination, so a five-value perplexity list means five separate
            t-SNE embeddings per (data type, scaling) pair.

            Composition targets on ``components`` are written as mass %, so
            stage-two ground-truth matching reads from the element-mass matrix,
            falling back to counts (signal %) when the dataset carries no mass
            calibration.
        algo_selections (dict): ``{algo: {param: [values]}}``.
        internal_metrics (list[str]): Internal index names to compute.
        external_metrics (list[str]): External (truth) index names to compute.
        other_flags (np.ndarray or None): Optional coincidence/outlier mask over
            the original particle rows.
        filter_zeros (bool): Drop all-zero rows.
        truth_presence_threshold (float): Fraction (0–1) of a particle's total
            signal an element must carry to count as present when matching a
            particle to its named component. See :func:`build_ground_truth`.
        min_type_count (int): Minimum particles sharing an elemental combination
            for that combination to be kept (1 disables it). Mirrors the host's
            "Min. particles per type" filter.
        min_clusters / max_clusters (int): Accept only partitions whose cluster
            count falls in this inclusive range.
        som_runner (callable or None): Optional SOM hook.
        progress_cb (callable or None): ``f(done, total, message)``.
        cancel_event (threading.Event or None): Set to abort early.
        runner (HelperRunner or None): Runs the fits, reductions and indices
            in a helper process so Stop ends the one in progress at once;
            None runs them here, between which Stop is checked.

    Returns:
        dict: ``{'results', 'truth', 'completed', 'total', 'cancelled',
            'failures', 'attempts', 'n_particles', 'n_features', 'seed'}`` and
            an optional ``'error'`` string. ``'failures'`` lists every
            configuration that produced no usable partition, each carrying a
            ``'reason'`` and the ``'params_str'`` identifying which fit it was,
            so a failure can be matched back to the grid cell it came from
            rather than only counted; ``'attempts'`` maps each algorithm to the
            number of fits attempted, so silent wipe-outs are recoverable via
            :func:`summarize_sweep_failures`.

            ``'n_particles'``, ``'n_features'`` and ``'seed'`` describe the run
            rather than any single fit, and exist so an exported sweep can be
            interpreted without the session that produced it. Dataset size is
            needed because a score compared across files is otherwise
            confounded: when the number of particles changes from one sweep to
            the next, a trend read as "harder with more classes" may equally be
            "harder with more points", and nothing in the per-fit rows
            distinguishes the two. The seed is recorded because every
            stochastic estimator here is constructed with a fixed
            ``random_state``, which makes the sweep reproducible — a fact that
            is invisible in the exported parameter strings and therefore worth
            stating explicitly.
    """
    pre = Preprocessor(particle_data, elements, filter_zeros=filter_zeros,
                       min_type_count=min_type_count)
    pre.runner = runner
    if pre.n_rows < 2:
        return {'results': [], 'truth': {}, 'completed': 0, 'total': 0,
                'cancelled': False, 'failures': [], 'attempts': {},
                'error': 'Insufficient data after filtering.'}

    kept_other = None
    if other_flags is not None:
        of = np.asarray(other_flags, dtype=bool)
        if len(of) == len(pre.keep_mask):
            kept_other = of[pre.keep_mask]
    try:
        comp_mat = pre.raw_matrix('Element Mass (fg)')
    except Exception:
        _itk_log.exception("Handled exception building composition matrix")
        comp_mat = None
    truth = build_ground_truth(pre.counts_matrix(), elements, components,
                               other_flags=kept_other,
                               presence_threshold=truth_presence_threshold,
                               composition_matrix=comp_mat)
    truth_labels = truth['labels']

    dr_map = normalize_dr_selections(dim_reductions, dr_selections)
    pre_combos = expand_pre_combos(data_types, scalings, dr_map)
    total = count_combinations(pre_combos, algo_selections)
    done = 0
    results = []
    failures = []
    attempts = {a: 0 for a in algo_selections}
    cancelled = False

    for (dt, sc, dr, dr_params) in pre_combos:
        if cancel_event is not None and cancel_event.is_set():
            cancelled = True
            break
        drstr = _dr_params_str(dr, dr_params)
        tag = f"{dt} / {sc} / {dr}" + (f" [{drstr}]" if drstr else "")
        if progress_cb and dr != 'None':
            progress_cb(done, total, f"Reducing · {tag}")
        try:
            data = pre.matrix(dt, sc, dr, dr_params)
        except fit_helper.StopRequested:
            cancelled = True
            break
        except Exception:
            _itk_log.exception("Handled exception in run_sweep")
            for a, s in algo_selections.items():
                n_grid = len(build_param_grid(a, s))
                done += n_grid
                attempts[a] += n_grid
                for gp in build_param_grid(a, s):
                    failures.append({'algorithm': a, 'data_type': dt,
                                     'scaling': sc, 'dim_reduction': dr,
                                     'dr_params_str': drstr,
                                     'params_str': _params_str(a, gp),
                                     'reason': 'error'})
            if progress_cb:
                progress_cb(done, total,
                            f"{tag} — reduction failed, skipped")
            continue

        for algo, sel in algo_selections.items():
            for params in build_param_grid(algo, sel):
                if cancel_event is not None and cancel_event.is_set():
                    cancelled = True
                    break
                if metric_undefined(algo, params, data):
                    done += 1
                    attempts[algo] += 1
                    failures.append({'algorithm': algo, 'data_type': dt,
                                     'scaling': sc, 'dim_reduction': dr,
                                     'dr_params_str': drstr,
                                     'params_str': _params_str(algo, params),
                                     'reason': 'metric_undefined'})
                    if progress_cb:
                        pstr = _params_str(algo, params)
                        progress_cb(done, total,
                                    f"{algo} · {tag}"
                                    " — skipped (metric undefined)"
                                    + (f" · params: {pstr}" if pstr else ""))
                    continue
                t0 = time.perf_counter()
                captured = {}
                try:
                    if runner is not None:
                        labels = runner.fit(algo, params, data, som_runner=som_runner,
                                            capture=captured)
                    else:
                        labels = run_algorithm(algo, params, data, som_runner=som_runner,
                                               capture=captured)
                except fit_helper.StopRequested:
                    cancelled = True
                    break
                elapsed = time.perf_counter() - t0
                done += 1
                attempts[algo] += 1
                if progress_cb:
                    pstr = _params_str(algo, params)
                    progress_cb(done, total,
                                f"{algo} · {tag}"
                                + (f" · params: {pstr}" if pstr else ""))
                if labels is None:
                    failures.append({'algorithm': algo, 'data_type': dt,
                                     'scaling': sc, 'dim_reduction': dr,
                                     'dr_params_str': drstr,
                                     'params_str': _params_str(algo, params),
                                     'reason': 'no_labels'})
                    continue
                labels = np.asarray(labels)
                valid = labels[labels >= 0]
                n_clusters = int(len(np.unique(valid)))
                n_noise = int(np.sum(labels < 0))
                sizes = sorted((int(c) for c in np.unique(valid,
                                                          return_counts=True)[1]),
                               reverse=True)
                if n_clusters < min_clusters or n_clusters > max_clusters:
                    failures.append({'algorithm': algo, 'data_type': dt,
                                     'scaling': sc, 'dim_reduction': dr,
                                     'dr_params_str': drstr,
                                     'params_str': _params_str(algo, params),
                                     'reason': 'out_of_range'})
                    continue

                row = {
                    'algorithm': algo,
                    'data_type': dt,
                    'scaling': sc,
                    'dim_reduction': dr,
                    'dr_params': dict(dr_params),
                    'dr_params_str': drstr,
                    'params': dict(params),
                    'params_str': _params_str(algo, params),
                    'n_clusters': n_clusters,
                    'n_noise': n_noise,
                    'cluster_sizes': '|'.join(str(c) for c in sizes),
                    'largest_cluster_frac': (round(sizes[0] / len(labels), 4)
                                             if sizes else 0.0),
                    'runtime_s': round(elapsed, 4),
                }
                quality = captured.get('som_quality') if algo == 'SOM' else None
                if quality:
                    row['SOM QE'] = float(quality.get('qe', float('nan')))
                    row['SOM TE'] = float(quality.get('te', float('nan')))
                for m in external_metrics:
                    try:
                        row[m] = EXTERNAL_METRICS[m]['func'](truth_labels, labels)
                    except Exception:
                        _itk_log.exception("Handled exception in run_sweep")
                        row[m] = float('nan')
                for m in internal_metrics:
                    spec = METRIC_REGISTRY.get(m)
                    if not spec:
                        row[m] = float('nan')
                        continue
                    try:
                        mask = labels >= 0
                        if len(np.unique(labels[mask])) < 2:
                            row[m] = float('nan')
                        elif runner is not None:
                            row[m] = runner.score(spec['key'], data, labels)
                        else:
                            row[m] = CVI_FUNCS[spec['key']](data[mask], labels[mask])
                    except fit_helper.StopRequested:
                        cancelled = True
                        break
                    except Exception:
                        _itk_log.exception("Handled exception in run_sweep")
                        row[m] = float('nan')
                if cancelled:
                    break
                results.append(row)
            if cancelled:
                break
        if cancelled:
            break

    return {'results': results, 'truth': truth, 'completed': done,
            'total': total, 'cancelled': cancelled,
            'failures': failures, 'attempts': attempts,
            'n_particles': int(len(truth_labels)),
            'n_features': int(len(elements)),
            'truth_counts_str': '|'.join(
                f'{nm}:{truth["counts"][nm]}' for nm in truth['names']),
            'seed': SWEEP_SEED}


def rank_results(results, metric=PRIMARY_EXTERNAL_METRIC):
    """Return results sorted best-first by ``metric`` (NaNs last).

    Args:
        results (list[dict]): Result rows from :func:`run_sweep`.
        metric (str): Metric name to rank by.

    Returns:
        list[dict]: A new list sorted best-first.
    """
    spec = EXTERNAL_METRICS.get(metric) or METRIC_REGISTRY.get(metric)
    reverse = (spec.get('direction', 'max') == 'max') if spec else True

    def key(r):
        """Sort key placing NaNs last and ordering by the metric direction."""
        v = r.get(metric, float('nan'))
        if v != v:
            return (1, 0.0)
        return (0, -v if reverse else v)

    return sorted(results, key=key)


def _spearman(a, b):
    """Return the tie-corrected Spearman rank correlation of two sequences.

    Spearman's rho is Pearson's correlation computed on the ranks of the two
    inputs, measuring monotone (not merely linear) association. Across a
    clustering sweep many configurations collapse to identical or near-identical
    label assignments and therefore identical metric values, so ties are common;
    the midrank (average-rank) treatment of ties is used so that tied values do
    not bias the coefficient, as in the standard formulation. Non-finite pairs
    are dropped pairwise before ranking, and fewer than three valid pairs yields
    ``nan`` because the coefficient is then ill-determined.

    References:
        C. Spearman, "The proof and measurement of association between two
        things," *Am. J. Psychol.* 15(1), 1904, 72-101, doi:10.2307/1412159.
        M. G. Kendall, *Rank Correlation Methods*, 4th ed., Griffin, 1970
        (midrank tie correction).

    Args:
        a (Sequence[float]): First sequence of values.
        b (Sequence[float]): Second sequence of values, aligned to ``a``.

    Returns:
        float: Spearman rank correlation in ``[-1, 1]``, or ``nan`` when fewer
            than three finite pairs remain or either ranked vector is constant.
    """
    from scipy.stats import spearmanr

    a = np.asarray(a, float)
    b = np.asarray(b, float)
    ok = np.isfinite(a) & np.isfinite(b)
    if ok.sum() < 3:
        return float('nan')
    rho, _ = spearmanr(a[ok], b[ok])
    return float(rho) if rho == rho else float('nan')


def borda_count_rank(results, metrics, registry=None):
    """Rank results by Borda count across *metrics* (internal or external).

    Each metric independently ranks all N configurations best-first
    (direction from *registry*). Rank 1 earns N-1 points, rank N earns 0.
    NaN values tie for last place and earn 0 points.  Tied finite values
    receive averaged points.  Scores are summed; higher total = stronger
    consensus winner.

    Args:
        results (list[dict]): Result rows from :func:`run_sweep`.
        metrics (list[str]): Metric names to aggregate.
        registry (dict or None): Lookup for ``'direction'`` key.
            Defaults to merging METRIC_REGISTRY and EXTERNAL_METRICS.

    Returns:
        list[dict]: Copies of rows, each with ``'borda_score'`` added,
                    sorted best-first (highest score first).
    """
    if registry is None:
        registry = {**METRIC_REGISTRY, **EXTERNAL_METRICS}
    n = len(results)
    if n == 0 or not metrics:
        return [dict(r) for r in results]

    scores = np.zeros(n, dtype=float)

    for metric in metrics:
        direction = registry.get(metric, {}).get('direction', 'max')
        vals = np.array(
            [r.get(metric, float('nan')) for r in results], dtype=float)
        finite_idx = np.where(np.isfinite(vals))[0]
        n_fin = len(finite_idx)
        if n_fin == 0:
            continue

        fin_vals = vals[finite_idx]
        order = (np.argsort(-fin_vals, kind='stable')
                 if direction == 'max'
                 else np.argsort(fin_vals, kind='stable'))
        ranked_vals = fin_vals[order]

        pts = np.zeros(n_fin, dtype=float)
        i = 0
        while i < n_fin:
            j = i + 1
            while j < n_fin and ranked_vals[j] == ranked_vals[i]:
                j += 1
            avg = float(np.mean([n_fin - 1 - p for p in range(i, j)]))
            pts[i:j] = avg
            i = j

        for rank_pos, fin_pos in enumerate(order):
            scores[finite_idx[fin_pos]] += pts[rank_pos]

    out = [dict(r) for r in results]
    for i, row in enumerate(out):
        row['borda_score'] = float(scores[i])
    out.sort(key=lambda r: -r['borda_score'])
    return out


def analyze_metric_trust(results, internal_metrics,
                         reference=PRIMARY_EXTERNAL_METRIC):
    """Report how well each internal index tracks the ground-truth reference.

    For each internal metric this returns the external reference score of the
    configuration that metric ranks best, and the Spearman correlation between
    that metric and the reference across the whole grid.

    Args:
        results (list[dict]): Result rows from :func:`run_sweep`.
        internal_metrics (list[str]): Internal index names present in results.
        reference (str): External metric to validate against.

    Returns:
        list[dict]: One entry per internal metric, most trustworthy first.
    """
    out = []
    ref_vals = [r.get(reference, float('nan')) for r in results]
    for m in internal_metrics:
        spec = METRIC_REGISTRY.get(m, {})
        direction = spec.get('direction', 'max')
        vals = [r.get(m, float('nan')) for r in results]
        finite = [(i, v) for i, v in enumerate(vals) if v == v]
        if not finite:
            out.append({'metric': m, 'top_pick_ref': float('nan'),
                        'spearman': float('nan'), 'top_config': None})
            continue
        best_i = (max(finite, key=lambda iv: iv[1]) if direction == 'max'
                  else min(finite, key=lambda iv: iv[1]))[0]
        out.append({
            'metric': m,
            'top_pick_ref': ref_vals[best_i],
            'spearman': _spearman(vals, ref_vals),
            'top_config': results[best_i],
        })
    out.sort(key=lambda d: (d['top_pick_ref'] != d['top_pick_ref'],
                            -(d['top_pick_ref'] if d['top_pick_ref'] == d['top_pick_ref'] else 0)))
    return out




def summarize_sweep_failures(failures, total=None):
    """Summarise where a sweep produced no usable partition, per algorithm.

    :func:`run_sweep` wraps every fit in a broad guard and silently skips any
    configuration that raised, returned no labels, or produced a cluster count
    outside the accepted range. That robustness is desirable during a large grid
    search, but it hides a failure mode that matters for interpretation: if every
    Spectral-on-raw-counts fit died (a likely outcome, since an RBF affinity is
    ill-conditioned on data spanning many orders of magnitude), the algorithm
    looks like it merely "never won" rather than "could not run." This helper
    rolls the per-configuration failure tally into a per-algorithm report so such
    silent wipe-outs are visible and can be reported in the methods.

    Args:
        failures (list[dict]): Failure records from :func:`run_sweep`, each with
            keys ``'algorithm'``, ``'data_type'``, ``'scaling'``,
            ``'dim_reduction'`` and ``'reason'`` (``'error'``, ``'no_labels'``,
            ``'out_of_range'`` or ``'metric_undefined'``).
        total (dict or None): Optional ``{algorithm: attempted_fits}`` mapping so
            the report can express failures as a fraction of attempts.

    Returns:
        list[dict]: One entry per algorithm with the failure count, a breakdown
            by reason, the distinct preprocessing combinations affected and, when
            ``total`` is supplied, the failure fraction. Sorted by descending
            failure count.
    """
    by_algo = {}
    for f in failures:
        algo = f.get('algorithm', '?')
        entry = by_algo.setdefault(algo, {
            'algorithm': algo, 'n_failed': 0,
            'reasons': {}, 'combos': set(),
        })
        entry['n_failed'] += 1
        reason = f.get('reason', 'error')
        entry['reasons'][reason] = entry['reasons'].get(reason, 0) + 1
        entry['combos'].add((f.get('data_type'), f.get('scaling'),
                             f.get('dim_reduction')))
    out = []
    for algo, entry in by_algo.items():
        attempted = (total or {}).get(algo)
        out.append({
            'algorithm': algo,
            'n_failed': entry['n_failed'],
            'reasons': dict(entry['reasons']),
            'n_combos_affected': len(entry['combos']),
            'attempted': attempted,
            'failure_fraction': (entry['n_failed'] / attempted
                                 if attempted else float('nan')),
        })
    out.sort(key=lambda d: -d['n_failed'])
    return out


def compact_payload(payload):
    """Return a sweep payload trimmed for long-term storage.

    A sweep keeps one record per configuration that produced no usable
    partition, and on a large grid those out-of-range and skipped records can
    outnumber the results themselves. Nothing in the dialog reads them
    individually — only the per-algorithm rollup is ever shown — so the
    per-configuration list is replaced by :func:`summarize_sweep_failures`
    output under ``'failure_summary'`` before the snapshot is written into a
    project file. Everything the results tab redraws from (the scored results,
    the ground truth, the fit counts) is kept intact, so a reopened project
    shows exactly the leaderboard the sweep produced.

    Args:
        payload (dict or None): A :func:`run_sweep` return value, possibly
            already compacted by an earlier save.

    Returns:
        dict or None: A shallow copy with the failure list rolled up, or the
            input unchanged when it is empty.
    """
    if not payload:
        return payload
    out = dict(payload)
    failures = out.pop('failures', None)
    if failures:
        out['failure_summary'] = summarize_sweep_failures(
            failures, out.get('attempts'))
    return out


def per_cluster_silhouette(data, labels):
    """Return the mean silhouette width of each individual cluster.

    The silhouette width is defined per sample, so it decomposes naturally into
    a per-cluster mean: the average silhouette of the points assigned to one
    cluster measures how tight and well-separated that single cluster is, which
    is more diagnostic than the single global mean when one cluster is clean and
    another is smeared. Noise points (negative labels) are excluded, matching
    how the internal indices treat them elsewhere in this module.

    Reference:
        P. J. Rousseeuw, "Silhouettes: a graphical aid to the interpretation and
        validation of cluster analysis," *J. Comput. Appl. Math.* 20, 1987,
        53-65, doi:10.1016/0377-0427(87)90125-7.

    Args:
        data (np.ndarray): Preprocessed matrix the labels were produced on.
        labels (np.ndarray): Integer cluster label per row; negatives are noise.

    Returns:
        dict[int, float]: ``{cluster_id: mean_silhouette}``; empty when fewer
            than two non-noise clusters exist (silhouette is then undefined).
    """
    from sklearn.metrics import silhouette_samples

    labels = np.asarray(labels)
    mask = labels >= 0
    if mask.sum() < 2 or len(np.unique(labels[mask])) < 2:
        return {}
    try:
        sample_sil = silhouette_samples(data[mask], labels[mask])
    except Exception:
        _itk_log.exception("Handled exception in per_cluster_silhouette")
        return {}
    out = {}
    masked_labels = labels[mask]
    for c in np.unique(masked_labels):
        out[int(c)] = float(np.mean(sample_sil[masked_labels == c]))
    return out


try:
    from PySide6.QtWidgets import (
        QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton,
        QCheckBox, QGroupBox, QScrollArea, QWidget, QTableWidget,
        QTableWidgetItem, QProgressBar, QLineEdit, QSpinBox, QDoubleSpinBox,
        QComboBox, QTabWidget, QMessageBox, QFileDialog, QAbstractItemView,
        QTableView, QApplication,
    )
    from PySide6.QtCore import (Qt, Signal, QThread, QAbstractTableModel,
                                QModelIndex, QTimer)
    from PySide6.QtGui import QColor, QFont
    _QT_OK = True
except Exception:
    _itk_log.exception("Handled exception in <module>")
    _QT_OK = False


if _QT_OK:

    _BEST_ROW_COLOR = QColor("#57CB3A")

    class _RangeBuilder(QWidget):
        """A from / to / step selector, or an explicit list, for one parameter.

        The sweep tests every value the range produces; the values themselves
        are not displayed, only the bounds and the step (default derived from
        the parameter — 1 for integer cluster counts).

        Float parameters honour an optional ``decimals`` key on their spec,
        defaulting to 3. Tolerances and regularisation terms live at 1e-6 or
        below and would round to a flat zero at three decimals, which is not a
        value any estimator accepts.

        A from/to/step range is evenly spaced, which suits a cluster count
        swept one at a time but not a parameter whose effect is multiplicative.
        A neighbourhood radius, a merge threshold, a covariance regulariser and
        a perplexity all act on scale: the interesting values are spread over
        orders of magnitude, so the useful samples are 0.5, 1, 2, 5, 10, 20
        rather than anything a constant step produces. Reaching 20 from 0.5 by
        a step small enough to resolve the bottom of that span costs tens of
        fits per parameter, and the grid is multiplicative, so that waste is
        paid again for every other parameter and every preprocessing pipeline
        in the sweep. The practical outcome is a range chosen narrow enough to
        stay affordable, which then samples one decade and silently leaves the
        rest of the parameter untested.

        The ``values`` field accepts an explicit comma- or space-separated list
        and takes precedence over the range whenever it parses to at least one
        number in the spec's bounds, so a log-spaced set can be entered
        directly. Values outside the bounds, and text that is not a number, are
        ignored rather than rejected, which keeps a half-typed entry from
        blocking the dialog; an empty field falls back to the range, so the
        existing behaviour is unchanged for anyone who does not use it.
        """

        def __init__(self, spec, parent=None):
            """Build from/to/step spin boxes for a numeric parameter spec.

            Args:
                spec (dict): A numeric parameter spec from :data:`ALGO_PARAM_SPECS`.
                parent (QWidget or None): Optional parent.
            """
            super().__init__(parent)
            self._is_float = (spec['kind'] == 'float_range')
            self._decimals = int(spec.get('decimals', 3))
            self._min = spec.get('min', 0)
            self._max = spec.get('max', 10_000)
            lay = QHBoxLayout(self)
            lay.setContentsMargins(0, 0, 0, 0)
            mk = QDoubleSpinBox if self._is_float else QSpinBox
            self.f_from = mk()
            self.f_to = mk()
            self.f_step = mk()
            for sb in (self.f_from, self.f_to):
                sb.setMinimum(self._min if self._is_float else int(self._min))
                sb.setMaximum(self._max if self._is_float else int(self._max))
                if self._is_float:
                    sb.setDecimals(self._decimals)
                    sb.setSingleStep(10.0 ** -min(self._decimals, 3))
                sb.setFixedWidth(72)
            if self._is_float:
                smallest = 10.0 ** -self._decimals
                self.f_step.setRange(smallest, max(1.0, float(self._max)))
                self.f_step.setDecimals(self._decimals)
            else:
                self.f_step.setRange(1, max(1, int(self._max)))
            self.f_step.setFixedWidth(72)
            defaults = sorted(spec.get('default', [0]))
            self.f_from.setValue(defaults[0])
            self.f_to.setValue(defaults[-1])
            self.f_step.setValue(self._default_step(defaults))
            self.f_list = QLineEdit()
            self.f_list.setPlaceholderText("or list: 0.5, 1, 2, 5, 10")
            self.f_list.setToolTip(
                "Comma- or space-separated values. Overrides from/to/step "
                "when it contains at least one number.")
            self.f_list.setMinimumWidth(150)
            lay.addWidget(QLabel("from"))
            lay.addWidget(self.f_from)
            lay.addWidget(QLabel("to"))
            lay.addWidget(self.f_to)
            lay.addWidget(QLabel("step"))
            lay.addWidget(self.f_step)
            lay.addWidget(self.f_list, 1)

        def _default_step(self, sorted_defaults):
            """Return a sensible step: the smallest gap in the defaults, else 1/0.1."""
            if len(sorted_defaults) >= 2:
                gaps = [b - a for a, b in zip(sorted_defaults, sorted_defaults[1:]) if b > a]
                if gaps:
                    g = min(gaps)
                    return (round(g, self._decimals) if self._is_float
                            else max(1, int(round(g))))
            return (10.0 ** -min(self._decimals, 1)) if self._is_float else 1

        def _parse_list(self):
            """Return the values typed into the list field, in the order given.

            Returns:
                list: Parsed values within the spec's bounds, duplicates
                    removed and order preserved; empty when the field holds no
                    usable number.
            """
            text = self.f_list.text().replace(',', ' ').split()
            out = []
            for token in text:
                try:
                    v = float(token)
                except ValueError:
                    continue
                if not (self._min <= v <= self._max):
                    continue
                v = round(v, self._decimals) if self._is_float else int(round(v))
                if v not in out:
                    out.append(v)
            return out

        def values(self):
            """Return every value this parameter should be swept over.

            Returns:
                list: The explicit list when one was typed, otherwise every
                    value the from/to/step range produces.
            """
            listed = self._parse_list()
            if listed:
                return listed
            a, b, s = self.f_from.value(), self.f_to.value(), self.f_step.value()
            if s <= 0 or b < a:
                return [round(a, self._decimals) if self._is_float else int(a)]
            out, x, guard = [], a, 0
            while x <= b + 1e-9 and guard < 100000:
                out.append(round(x, self._decimals) if self._is_float
                           else int(round(x)))
                x += s
                guard += 1
            return out

        def set_values(self, vals):
            """Restore the widget so it reproduces ``vals``.

            An evenly spaced set is restored as from/to/step, which keeps the
            familiar display for cluster counts and other regular sweeps. An
            irregular set has no such representation, so it goes into the list
            field verbatim; coercing it to the nearest range would silently
            hand back a different sweep than the one that was saved.

            Args:
                vals (list): The values this widget should produce.
            """
            vals = sorted(set(vals))
            if not vals:
                return
            self.f_from.setValue(vals[0])
            self.f_to.setValue(vals[-1])
            step = self._default_step(vals)
            self.f_step.setValue(step)
            gaps = [b - a for a, b in zip(vals, vals[1:])]
            even = all(abs(g - step) <= 10.0 ** -self._decimals for g in gaps)
            if len(vals) > 1 and not even:
                self.f_list.setText(", ".join(str(v) for v in vals))
            else:
                self.f_list.clear()

    class _ChoiceList(QWidget):
        """A horizontal checkbox group for categorical parameter options."""

        def __init__(self, options, defaults, parent=None):
            """Build a checkbox per option.

            Args:
                options (list[str]): All selectable options.
                defaults (list[str]): Options checked initially.
                parent (QWidget or None): Optional parent.
            """
            super().__init__(parent)
            lay = QHBoxLayout(self)
            lay.setContentsMargins(0, 0, 0, 0)
            self.boxes = {}
            for opt in options:
                cb = QCheckBox(opt)
                cb.setChecked(opt in defaults)
                self.boxes[opt] = cb
                lay.addWidget(cb)
            lay.addStretch()

        def values(self):
            """Return the list of checked options."""
            return [o for o, cb in self.boxes.items() if cb.isChecked()]

        def set_values(self, vals):
            """Check exactly the options present in ``vals``."""
            for o, cb in self.boxes.items():
                cb.setChecked(o in vals)

    class _AlgoCard(QGroupBox):
        """One algorithm's enable checkbox plus its parameter controls."""

        def __init__(self, name, parent=None):
            """Build the card for algorithm ``name``.

            Args:
                name (str): Algorithm key from :data:`ALGO_PARAM_SPECS`.
                parent (QWidget or None): Optional parent.
            """
            super().__init__(name, parent)
            self.name = name
            self.setCheckable(True)
            self.setChecked(name in DEFAULT_ALGORITHMS)
            form = QGridLayout(self)
            form.setContentsMargins(8, 4, 8, 8)
            self.controls = {}
            r = 0
            for pname, pspec in ALGO_PARAM_SPECS[name]['params'].items():
                form.addWidget(QLabel(pspec['label'] + ':'), r, 0,
                               alignment=Qt.AlignTop)
                if pspec['kind'] in ('int_range', 'float_range'):
                    w = _RangeBuilder(pspec)
                else:
                    w = _ChoiceList(pspec['options'], pspec['default'])
                self.controls[pname] = w
                form.addWidget(w, r, 1)
                r += 1

        def selections(self):
            """Return ``{param: [values]}`` for this algorithm."""
            return {p: w.values() for p, w in self.controls.items()}

        def get_state(self):
            """Return a serialisable ``{'enabled', 'params'}`` snapshot."""
            return {'enabled': self.isChecked(), 'params': self.selections()}

        def set_state(self, state):
            """Restore enabled state and parameter values from a snapshot."""
            self.setChecked(bool(state.get('enabled', self.isChecked())))
            for p, vals in state.get('params', {}).items():
                if p in self.controls and vals:
                    self.controls[p].set_values(vals)

    class _DRCard(QGroupBox):
        """One dimensionality reduction's parameter controls.

        Unlike :class:`_AlgoCard` this card carries no enable checkbox: the
        "Dim. reduction" axis column above already decides which reductions
        run, and duplicating that switch here would let the two disagree. The
        card mirrors that checkbox instead, greying itself out when the
        reduction is not selected.
        """

        def __init__(self, name, parent=None):
            """Build the card for reduction ``name``.

            Args:
                name (str): Reduction key from :data:`DR_PARAM_SPECS`.
                parent (QWidget or None): Optional parent.
            """
            super().__init__(name, parent)
            self.name = name
            form = QGridLayout(self)
            form.setContentsMargins(8, 4, 8, 8)
            self.controls = {}
            r = 0
            for pname, pspec in DR_PARAM_SPECS.get(name, {}).get(
                    'params', {}).items():
                form.addWidget(QLabel(pspec['label'] + ':'), r, 0,
                               alignment=Qt.AlignTop)
                if pspec['kind'] in ('int_range', 'float_range'):
                    w = _RangeBuilder(pspec)
                else:
                    w = _ChoiceList(pspec['options'], pspec['default'])
                self.controls[pname] = w
                form.addWidget(w, r, 1)
                r += 1
            if 'n_components' in self.controls:
                warn = QLabel(
                    "'%s' keeps every component. Choosing fewer discards "
                    "variance, and the first thing that usually goes is the "
                    "rare particle types." % KEEP_ALL)
                warn.setWordWrap(True)
                warn.setStyleSheet("color:#B45309;font-size:10px;")
                form.addWidget(warn, r, 0, 1, 2)

        def selections(self):
            """Return ``{param: [values]}`` for this reduction."""
            return {p: w.values() for p, w in self.controls.items()}

        def get_state(self):
            """Return a serialisable ``{'params': ...}`` snapshot."""
            return {'params': self.selections()}

        def set_state(self, state):
            """Restore parameter values from a snapshot."""
            for p, vals in (state or {}).get('params', {}).items():
                if p in self.controls and vals:
                    self.controls[p].set_values(vals)

    class _LeaderboardModel(QAbstractTableModel):
        """Virtualised model behind the sweep leaderboard.

        A sweep can score tens of thousands of pipelines and every one of
        them is kept — nothing is truncated for display. A model/view pair is
        what makes that affordable: Qt pulls only the cells it is about to
        paint, so filling the leaderboard costs the same whether the sweep
        produced fifty rows or half a million. The item-based table this
        replaced had to allocate one widget item per cell up front and then
        measure every one of them to size its columns, which is why a large
        grid appeared to hang for minutes after the fits had already finished.

        Columns are described by ``(header, key, kind)`` triples. ``kind``
        drives both formatting and sort order: ``'int'`` renders whole
        numbers, ``'float'`` three decimals, ``'score'`` one, and all three
        sort numerically with non-finite values pinned last in either
        direction; ``'text'`` renders as-is and sorts case-insensitively.

        Row order is the ranking handed to :meth:`set_content`; each row's
        1-based position is stamped on it as ``'_rank'`` at that moment, so
        the winning pipeline keeps its highlight and its rank number even
        after the user re-sorts the view by another column.
        """

        def __init__(self, parent=None):
            """Create an empty model.

            Args:
                parent (QObject or None): Optional parent.
            """
            super().__init__(parent)
            self._rows = []
            self._cols = []
            self._bold = QFont(QApplication.font())
            self._bold.setBold(True)

        def set_content(self, rows, cols):
            """Replace the entire table contents in a single reset.

            Args:
                rows (list[dict]): Result dicts in rank order. Each is stamped
                    with a 1-based ``'_rank'`` that survives later sorting.
                cols (list[tuple]): ``(header, key, kind)`` column specs.
            """
            self.beginResetModel()
            self._rows = list(rows)
            for i, row in enumerate(self._rows):
                row['_rank'] = i + 1
            self._cols = list(cols)
            self.endResetModel()

        def clear(self):
            """Drop every row and column."""
            self.set_content([], [])

        def result_at(self, row):
            """Return the result dict displayed on ``row``.

            Args:
                row (int): Row index as currently displayed.

            Returns:
                dict or None: The result, or None when ``row`` is out of range.
            """
            if 0 <= row < len(self._rows):
                return self._rows[row]
            return None

        def rowCount(self, parent=QModelIndex()):
            """Return the number of results held.

            Args:
                parent (QModelIndex): Unused; a flat table has no children.

            Returns:
                int: Row count, or 0 under any valid parent.
            """
            return 0 if parent.isValid() else len(self._rows)

        def columnCount(self, parent=QModelIndex()):
            """Return the number of configured columns.

            Args:
                parent (QModelIndex): Unused; a flat table has no children.

            Returns:
                int: Column count, or 0 under any valid parent.
            """
            return 0 if parent.isValid() else len(self._cols)

        def headerData(self, section, orientation, role=Qt.DisplayRole):
            """Return the header label for a column.

            Args:
                section (int): Column index.
                orientation (Qt.Orientation): Only horizontal is labelled.
                role (int): Qt item role.

            Returns:
                str or None: The header text, or None for other roles.
            """
            if role != Qt.DisplayRole or orientation != Qt.Horizontal:
                return None
            if 0 <= section < len(self._cols):
                return self._cols[section][0]
            return None

        @staticmethod
        def _format(value, kind):
            """Render one raw value for display.

            Args:
                value: Raw cell value; may be None or NaN.
                kind (str): Column kind — ``'text'``, ``'int'``, ``'float'``
                    or ``'score'``.

            Returns:
                str: Formatted text, or an em dash when the value is missing
                    or not finite.
            """
            if value is None:
                return '—'
            if kind == 'text':
                return str(value)
            try:
                num = float(value)
            except (TypeError, ValueError):
                return '—'
            if num != num or num in (float('inf'), float('-inf')):
                return '—'
            if kind == 'int':
                return str(int(num))
            return f"{num:.1f}" if kind == 'score' else f"{num:.3f}"

        def data(self, index, role=Qt.DisplayRole):
            """Return one cell's text, alignment or winner styling.

            Args:
                index (QModelIndex): Cell to describe.
                role (int): Qt item role.

            Returns:
                Any: Role-appropriate value, or None when the role does not
                    apply to this cell.
            """
            if not index.isValid():
                return None
            row = self._rows[index.row()]
            _, key, kind = self._cols[index.column()]
            if role == Qt.DisplayRole:
                return self._format(row.get(key), kind)
            if role == Qt.TextAlignmentRole and kind != 'text':
                return int(Qt.AlignRight | Qt.AlignVCenter)
            if row.get('_rank') == 1:
                if role == Qt.BackgroundRole:
                    return _BEST_ROW_COLOR
                if role == Qt.FontRole:
                    return self._bold
            return None

        def sort(self, column, order=Qt.AscendingOrder):
            """Reorder the rows by one column, keeping missing values last.

            Numeric columns fold the direction into the sort key so that NaN
            and absent values stay at the bottom whichever way the column is
            sorted — the opposite would push a wall of blank rows to the top
            of a descending metric sort. The current selection is carried
            across via persistent indexes, so the detail panel below the table
            keeps describing the same pipeline the user had selected.

            Args:
                column (int): Column index to sort by.
                order (Qt.SortOrder): Ascending or descending.
            """
            if not self._rows or not 0 <= column < len(self._cols):
                return
            _, key, kind = self._cols[column]
            numeric = kind != 'text'
            desc = order == Qt.DescendingOrder

            def _key(row):
                """Sort key for one row under the active column."""
                value = row.get(key)
                if not numeric:
                    return (0, str('' if value is None else value).lower())
                try:
                    num = float(value)
                except (TypeError, ValueError):
                    num = float('nan')
                if num != num:
                    return (1, 0.0)
                return (0, -num if desc else num)

            self.layoutAboutToBeChanged.emit()
            old = self.persistentIndexList()
            held = [(i, self._rows[i.row()]) for i in old
                    if 0 <= i.row() < len(self._rows)]
            self._rows.sort(key=_key, reverse=(desc and not numeric))
            positions = {id(r): n for n, r in enumerate(self._rows)}
            self.changePersistentIndexList(
                [i for i, _ in held],
                [self.index(positions[id(r)], i.column()) for i, r in held])
            self.layoutChanged.emit()

    class _SweepWorker(QThread):
        """Runs :func:`run_sweep` off the GUI thread."""

        progressed = Signal(int, int, str)
        done = Signal(object)
        failed = Signal(str)

        def __init__(self, kwargs, parent=None):
            """Store the sweep keyword arguments and a cancel flag.

            Args:
                kwargs (dict): Arguments forwarded to :func:`run_sweep`.
                parent (QObject or None): Optional parent.
            """
            super().__init__(parent)
            self._kwargs = kwargs
            self.cancel_event = threading.Event()

        def run(self):
            """Execute the sweep, its fits in a helper process, and emit the outcome.

            Stop ends the fit, reduction or index in progress at once; the
            sweep then returns everything finished before it.
            """
            h = None
            try:
                h = fit_helper.acquire()
            except Exception:
                _itk_log.exception("Handled exception starting the sweep helper")
            runner = (HelperRunner(h, self.cancel_event, getattr(self, 'host_config', None))
                      if h is not None else None)
            try:
                def cb(done, total, msg):
                    """Forward engine progress to the GUI thread."""
                    self.progressed.emit(done, total, msg)
                res = run_sweep(progress_cb=cb, cancel_event=self.cancel_event,
                                runner=runner, **self._kwargs)
                self.done.emit(res)
            except Exception as exc:
                _itk_log.exception("Handled exception in run")
                self.failed.emit(str(exc))
            finally:
                fit_helper.release(runner.helper if runner is not None else h)

    class CustomClusterTestDialog(QDialog):
        """Configure, run, and review a custom pipeline sweep against truth.

        Setup and results are persisted on the node between openings, so closing
        and reopening the dialog keeps the data until the user clears it.
        """

        def __init__(self, host_dialog=None, particle_data=None, elements=None,
                     node=None, som_runner=None, parent=None):
            """Build the dialog and restore any saved state from the node.

            Args:
                host_dialog (QDialog or None): The owning clustering dialog.
                particle_data (list or None): Explicit particle records.
                elements (list or None): Explicit element columns.
                node (object or None): The clustering node used for persistence.
                som_runner (callable or None): Optional SOM hook.
                parent (QWidget or None): Optional parent.
            """
            super().__init__(parent or host_dialog)
            self.host = host_dialog
            self.node = node or (host_dialog.node if host_dialog else None)
            self._particle_data = particle_data
            self._elements = elements
            self._som_runner = som_runner
            self._worker = None
            self._last = None
            self._last_min_type = 1
            self._ranked = []
            self._detail_pre = None
            self._note_elements = None

            self.setWindowTitle("Everything everywhere all at once: custom cluster test")
            self.setMinimumSize(1000, 680)
            self.resize(1400, 900)
            self._build_ui()
            self._restore_state()
            self._refresh_components_note()

        def _get_particle_data(self):
            """Return particle records, resolving from the node if needed."""
            if self._particle_data is not None:
                return self._particle_data
            if self.node and getattr(self.node, 'input_data', None):
                return self.node.input_data.get('particle_data', [])
            return []

        def _get_elements(self):
            """Return element columns, resolving from the host or data."""
            if self._elements:
                return list(self._elements)
            if self.host is not None:
                for attr in ('_elements_filtered', '_elements_cache'):
                    val = getattr(self.host, attr, None)
                    if val:
                        return list(val)
            elems = set()
            for p in self._get_particle_data():
                d = p.get('elements', {})
                if isinstance(d, dict):
                    elems.update(d.keys())
            return sort_isotopes_by_mass(elems)

        def _available_algorithms(self):
            """Return the algorithm keys whose cards should be shown.

            Every algorithm in :data:`ALGORITHMS` is offered except those flagged
            ``needs_som`` (currently ``SOM``) when no ``som_runner`` was supplied,
            since SOM cannot be fitted without the host's training routine and
            would otherwise appear as a card that always fails.

            Returns:
                list[str]: Algorithm keys to build cards for.
            """
            have_som = self._som_runner is not None
            return [n for n in ALGORITHMS
                    if have_som or not ALGO_PARAM_SPECS[n].get('needs_som')]

        def _build_ui(self):
            """Assemble the setup and results tabs."""
            root = QVBoxLayout(self)
            self.tabs = QTabWidget()
            self.tabs.addTab(self._build_setup_tab(), "① Setup")
            self.tabs.addTab(self._build_results_tab(), "② Results")
            root.addWidget(self.tabs)

        def _build_setup_tab(self):
            """Build the scrollable setup tab with pinned run controls."""
            tab = QWidget()
            outer = QVBoxLayout(tab)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            body = QWidget()
            v = QVBoxLayout(body)
            v.setSpacing(12)
            v.setContentsMargins(6, 6, 6, 6)

            gt = QGroupBox("Advanced — known components (ground truth)")
            gt.setCheckable(True)
            gt.setChecked(False)
            gt.setToolTip(
                "Off (default): components are unknown, so pipelines are ranked "
                "by internal metrics only.\n"
                "On: enter the components you prepared and rank the sweep "
                "against that ground truth with external indices.")
            self.gt_group = gt
            gtl = QVBoxLayout(gt)
            self.gt_body = QWidget()
            gtb = QVBoxLayout(self.gt_body)
            gtb.setContentsMargins(0, 0, 0, 0)
            gtb.addWidget(QLabel(
                "Enter the components you prepared, separated by ';'. "
                "Group alloys/molecules with '+' or fused symbols, e.g. "
                "<b>107Ag ; 48Ti ; 140Ce ; 56Fe+60Ni+59Co</b><br>"
                "A '+' entry is its own truth group: "
                "<b>107Ag ; 197Au ; 107Ag+197Au</b> gives pure silver, pure "
                "gold and the Ag–Au alloy as three separate groups.<br>"
                "To separate two standards made of the <i>same</i> elements, "
                "give each one its mass percentages and a tolerance: "
                "<b>AgAu(1)=107Ag:80+197Au:20 ~5 ; "
                "AgAu(2)=107Ag:50+197Au:50 ~5</b>. Particles outside every "
                "tolerance fall to 'other'."))
            self.components_edit = QLineEdit("107Ag ; 48Ti ; 140Ce ; 56Fe+60Ni+59Co")
            self.components_edit.setToolTip(
                "Name=El:pct+El:pct ~tol   e.g. AgAu(1)=107Ag:80+197Au:20 ~5")
            self.components_edit.textChanged.connect(self._refresh_components_note)
            gtb.addWidget(self.components_edit)
            self.components_note = QLabel("")
            self.components_note.setWordWrap(True)
            self.components_note.setStyleSheet("font-size:11px;")
            gtb.addWidget(self.components_note)

            matchrow = QHBoxLayout()
            self.presence_lbl = QLabel("Element counts as present above:")
            matchrow.addWidget(self.presence_lbl)
            self.presence_spin = QDoubleSpinBox()
            self.presence_spin.setRange(0.0, 100.0)
            self.presence_spin.setDecimals(2)
            self.presence_spin.setSingleStep(0.5)
            self.presence_spin.setValue(0.0)
            self.presence_spin.setSuffix(" %")
            self.presence_spin.setMaximumWidth(110)
            self.presence_spin.setToolTip(
                "0 % (default): any non-zero signal counts as present, so the "
                "match is purely the elemental combination.\n"
                "Raise it only if trace bleed-through is turning pure particles "
                "into apparent alloys — an element must then carry at least this "
                "share of the particle's total signal to count. A particle that "
                "has signal but nothing above the threshold keeps its strongest "
                "element.")
            matchrow.addWidget(self.presence_spin)
            matchrow.addStretch()
            gtb.addLayout(matchrow)

            extrow = QHBoxLayout()
            extrow.addWidget(self._axis_box(
                "External metrics (vs truth)", list(EXTERNAL_METRICS.keys()),
                DEFAULT_EXTERNAL_METRICS, 'ext_boxes'))
            extrow.addStretch()
            gtb.addLayout(extrow)
            gtl.addWidget(self.gt_body)
            self.gt_body.setVisible(False)
            gt.toggled.connect(self._on_mode_changed)
            v.addWidget(gt)

            axes = QHBoxLayout()
            axes.setSpacing(10)
            axes.addWidget(self._axis_box("Data type", DATA_TYPES,
                                          DEFAULT_DATA_TYPES, 'data_boxes'))
            axes.addWidget(self._axis_box("Scaling", SCALINGS,
                                          DEFAULT_SCALINGS, 'scale_boxes'))
            dr_box = self._axis_box("Dim. reduction", DIM_REDUCTIONS,
                                    DEFAULT_DIM_REDUCTIONS, 'dr_boxes')
            ncrow = QHBoxLayout()
            _nc_note = QLabel("PCA keeps every component (a rotation), so no "
                              "element information is lost.")
            _nc_note.setWordWrap(True)
            _nc_note.setStyleSheet("color:#64748B;font-size:10px;")
            ncrow.addWidget(_nc_note)
            dr_box.layout().addLayout(ncrow)
            mtrow = QHBoxLayout()
            mtrow.addWidget(QLabel("Min. particles per type:"))
            self.min_type_count = QSpinBox()
            self.min_type_count.setRange(1, 100000)
            self.min_type_count.setValue(1)
            self.min_type_count.setMaximumWidth(90)
            self.min_type_count.setToolTip(
                "Drop particles whose elemental combination (the set of "
                "elements present) is shared by fewer than this many particles. "
                "1 = keep everything. Same filter as the main clustering dialog "
                "— e.g. set to 11 to remove combinations occurring 10 times or "
                "fewer.")
            mtrow.addWidget(self.min_type_count)
            mtrow.addStretch()
            dr_box.layout().addLayout(mtrow)
            self.kfilter_cb = QCheckBox("Filter by cluster count")
            self.kfilter_cb.setToolTip(
                "Off (default): every algorithm keeps whatever number of "
                "clusters it finds — HDBSCAN may return hundreds and that is "
                "accepted. On: keep only results whose cluster count is within "
                "the range below.")
            self.kfilter_cb.toggled.connect(self._on_kfilter_toggled)
            dr_box.layout().addWidget(self.kfilter_cb)
            krow = QHBoxLayout()
            krow.addWidget(QLabel("from"))
            self.min_k = QSpinBox()
            # 1 is allowed: a single-cluster partition is total merging, which
            # is a result about the algorithm rather than a failed fit.
            self.min_k.setRange(1, 100)
            self.min_k.setValue(2)
            self.max_k = QSpinBox()
            self.max_k.setRange(2, 100000)
            self.max_k.setValue(30)
            krow.addWidget(self.min_k)
            krow.addWidget(QLabel("to"))
            krow.addWidget(self.max_k)
            krow.addStretch()
            dr_box.layout().addLayout(krow)
            self._on_kfilter_toggled(False)
            axes.addWidget(dr_box)
            axes.addWidget(self._axis_box(
                "Internal metrics", list(METRIC_REGISTRY.keys()),
                list(METRIC_REGISTRY.keys())[:3], 'int_boxes'))
            v.addLayout(axes)

            dr_group = QGroupBox("Reduction parameters "
                                 "(ranges build the sweep, like the "
                                 "algorithms below)")
            dr_grid = QGridLayout(dr_group)
            dr_grid.setSpacing(10)
            self.dr_cards = {}
            parametrised = [n for n in DIM_REDUCTIONS
                            if DR_PARAM_SPECS.get(n, {}).get('params')]
            for i, name in enumerate(parametrised):
                card = _DRCard(name)
                self.dr_cards[name] = card
                dr_grid.addWidget(card, i // 2, i % 2)
                cb = self.dr_boxes.get(name)
                if cb is not None:
                    card.setEnabled(cb.isChecked())
                    cb.toggled.connect(card.setEnabled)
                    cb.toggled.connect(self._update_estimate)
            dr_note = QLabel(
                "Each parameter combination is a separate embedding, not a "
                "separate fit: five perplexities means five t-SNE runs for "
                "every data type and scaling you ticked. Reductions dominate "
                "the runtime — the estimate below counts them.")
            dr_note.setWordWrap(True)
            dr_note.setStyleSheet("color:#64748B;font-size:10px;")
            dr_grid.addWidget(dr_note, (len(parametrised) + 1) // 2, 0, 1, 2)
            v.addWidget(dr_group)

            algo_group = QGroupBox("Algorithms & parameters "
                                   "(tick to include; ranges build the sweep)")
            grid = QGridLayout(algo_group)
            grid.setSpacing(10)
            self.algo_cards = {}
            available = self._available_algorithms()
            for i, name in enumerate(available):
                card = _AlgoCard(name)
                self.algo_cards[name] = card
                grid.addWidget(card, i // 2, i % 2)
            v.addWidget(algo_group)
            v.addStretch()

            scroll.setWidget(body)
            outer.addWidget(scroll, 1)

            ctl = QHBoxLayout()
            self.estimate_lbl = QLabel("")
            est_btn = QPushButton("Estimate size")
            est_btn.clicked.connect(self._update_estimate)
            self.run_btn = QPushButton("▶ Run sweep")
            self.run_btn.clicked.connect(self._run)
            self.cancel_btn = QPushButton("■  Stop")
            self.cancel_btn.setObjectName("stopBtn")
            self.cancel_btn.setFixedHeight(28)
            self.cancel_btn.setToolTip("Stop the sweep at once; the results finished so far are kept")
            self.cancel_btn.setEnabled(False)
            self.cancel_btn.clicked.connect(self._cancel)
            ctl.addWidget(est_btn)
            ctl.addWidget(self.estimate_lbl, 1)
            ctl.addWidget(self.run_btn)
            outer.addLayout(ctl)

            self._job = None
            self.progress = QProgressBar()
            self.progress.setRange(0, 1000)
            self.progress.setFixedHeight(22)
            self.progress.setTextVisible(True)
            bar_row = QHBoxLayout()
            bar_row.setSpacing(8)
            bar_row.addWidget(self.progress, 1)
            bar_row.addWidget(self.cancel_btn)
            outer.addLayout(bar_row)
            self._bar_timer = QTimer(self)
            self._bar_timer.setInterval(500)
            self._bar_timer.timeout.connect(self._refresh_bar)
            self._bar_timer.start()
            self._refresh_bar()

            self.progress_detail = QLabel("")
            self.progress_detail.setVisible(False)
            self.progress_detail.setWordWrap(True)
            self.progress_detail.setTextInteractionFlags(
                Qt.TextSelectableByMouse)
            self.progress_detail.setStyleSheet(
                "color: #64748B; font-size: 11px;")
            outer.addWidget(self.progress_detail)
            return tab

        def _axis_box(self, title, options, defaults, attr):
            """Build a titled checkbox column and store its boxes on ``attr``."""
            box = QGroupBox(title)
            lay = QVBoxLayout(box)
            boxes = {}
            for opt in options:
                cb = QCheckBox(opt)
                cb.setChecked(opt in defaults)
                boxes[opt] = cb
                lay.addWidget(cb)
            lay.addStretch()
            setattr(self, attr, boxes)
            return box

        def _build_results_tab(self):
            """Build the results tab: leaderboard, detail panel and trust table."""
            tab = QWidget()
            v = QVBoxLayout(tab)
            top = QHBoxLayout()
            self.best_lbl = QLabel("Run a sweep to see results.")
            self.best_lbl.setWordWrap(True)
            top.addWidget(self.best_lbl, 1)
            top.addWidget(QLabel("Rank by:"))
            self.rank_combo = QComboBox()
            self.rank_combo.currentTextChanged.connect(self._repopulate_table)
            top.addWidget(self.rank_combo)
            self.run_cluster_cb = QCheckBox("Cluster now")
            self.run_cluster_cb.setChecked(True)
            self.run_boot_cb = QCheckBox("Bootstrap")
            self.run_boot_cb.setToolTip(
                "After applying, run the main K-stability bootstrap on this "
                "pipeline (prepares the data matrix first).")
            self.apply_btn = QPushButton("Apply selected")
            self.apply_btn.setEnabled(False)
            self.apply_btn.clicked.connect(self._apply_selected)
            self.export_btn = QPushButton("Export CSV")
            self.export_btn.setEnabled(False)
            self.export_btn.clicked.connect(self._export_csv)
            self.clear_btn = QPushButton("Delete data")
            self.clear_btn.clicked.connect(self._clear_data)
            top.addWidget(self.run_cluster_cb)
            top.addWidget(self.run_boot_cb)
            top.addWidget(self.apply_btn)
            top.addWidget(self.export_btn)
            top.addWidget(self.clear_btn)
            v.addLayout(top)
            self._refresh_rank_combo()

            self.table = QTableView()
            self._model = _LeaderboardModel(self)
            self.table.setModel(self._model)
            self.table.setSortingEnabled(True)
            self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
            self.table.setSelectionMode(QAbstractItemView.SingleSelection)
            self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
            self.table.setAlternatingRowColors(True)
            self.table.verticalHeader().setVisible(False)
            self.table.horizontalHeader().setResizeContentsPrecision(64)
            self.table.selectionModel().selectionChanged.connect(
                self._on_row_selected)
            v.addWidget(self.table, 3)

            v.addWidget(QLabel("<b>Selected pipeline — cluster vs truth "
                               "breakdown</b> (click a row above)"))
            self.detail_table = QTableWidget()
            v.addWidget(self.detail_table, 2)

            v.addWidget(QLabel("<b>Which metric can you trust?</b> "
                               "(internal index vs the ranking metric across the grid)"))
            self.trust_table = QTableWidget()
            v.addWidget(self.trust_table, 1)
            return tab

        def _refresh_rank_combo(self):
            """Populate the ranking dropdown with the metrics valid for the mode."""
            current = self.rank_combo.currentText()
            intl_on = [o for o, cb in self.int_boxes.items() if cb.isChecked()]
            ext_on  = [o for o, cb in self.ext_boxes.items() if cb.isChecked()]
            if self._is_unknown():
                items = list(intl_on or METRIC_REGISTRY.keys())
                if len(intl_on) >= 2:
                    items = items + ['Borda (Internal)']
            else:
                items = list(EXTERNAL_METRICS.keys())
                if len(ext_on) >= 2:
                    items = items + ['Borda (External)']
                if len(intl_on) >= 2:
                    items = items + ['Borda (Internal)']
            self.rank_combo.blockSignals(True)
            self.rank_combo.clear()
            self.rank_combo.addItems(items)
            if current in items:
                self.rank_combo.setCurrentText(current)
            self.rank_combo.blockSignals(False)

        def _is_unknown(self):
            """Return True when no ground truth is provided (default mode).

            The advanced group box acts as the mode switch: collapsed (unchecked)
            means the components are unknown and only internal metrics apply.
            """
            return not self.gt_group.isChecked()

        def _on_mode_changed(self, advanced):
            """Show/hide the ground-truth controls when the mode toggles."""
            self.gt_body.setVisible(bool(advanced))
            if advanced:
                self._refresh_components_note()
            self._refresh_rank_combo()

        def _refresh_components_note(self, *_):
            """Report what the components field parsed to, and what was dropped.

            Runs on every keystroke so the silent drops — an element you did not
            measure, a name typed twice, two entries with identical elements —
            are visible before the sweep is launched rather than only as a truth
            group with zero members afterwards.
            """
            note = getattr(self, 'components_note', None)
            if note is None:
                return
            text = self.components_edit.text().strip()
            if not text:
                note.setText("<span style='color:#B45309'>No components "
                             "entered — every particle would be 'other'.</span>")
                return
            try:
                # Cached: the fallback path in _get_elements scans every
                # particle, which is too costly to repeat on each keystroke.
                if getattr(self, '_note_elements', None) is None:
                    self._note_elements = self._get_elements()
                res = resolve_components(parse_components(text),
                                         self._note_elements)
            except Exception:
                _itk_log.exception("Handled exception in _refresh_components_note")
                note.setText("")
                return
            n = len(res['names'])
            parts = ["%d truth group%s recognised" % (n, '' if n == 1 else 's')]
            nc = res.get('composition_count', 0)
            if nc:
                parts.append("%d matched by composition" % nc)
            parts.extend(res['issues'])
            colour = '#B45309' if (res['issues'] or n == 0) else '#64748B'
            note.setText("<span style='color:%s'>%s.</span>"
                         % (colour, "; ".join(parts)))

        def _on_kfilter_toggled(self, checked):
            """Enable the cluster-count bounds only when filtering is on."""
            self.min_k.setEnabled(checked)
            self.max_k.setEnabled(checked)

        def _gather_kwargs(self):
            """Collect the current setup into :func:`run_sweep` keyword args."""
            unknown = self._is_unknown()
            algo_selections = {}
            for name, card in self.algo_cards.items():
                if card.isChecked():
                    algo_selections[name] = card.selections()
            components = [] if unknown else parse_components(self.components_edit.text())
            external = ([] if unknown
                        else [o for o, cb in self.ext_boxes.items() if cb.isChecked()])
            if self.kfilter_cb.isChecked():
                min_c, max_c = self.min_k.value(), self.max_k.value()
            else:
                min_c, max_c = 1, 10 ** 9
            return dict(
                particle_data=self._get_particle_data(),
                elements=self._get_elements(),
                components=components,
                data_types=[o for o, cb in self.data_boxes.items() if cb.isChecked()],
                scalings=[o for o, cb in self.scale_boxes.items() if cb.isChecked()],
                dim_reductions=[o for o, cb in self.dr_boxes.items() if cb.isChecked()],
                dr_selections={
                    name: card.selections()
                    for name, card in getattr(self, 'dr_cards', {}).items()
                    if self.dr_boxes.get(name) is not None
                    and self.dr_boxes[name].isChecked()},
                algo_selections=algo_selections,
                internal_metrics=[o for o, cb in self.int_boxes.items() if cb.isChecked()],
                external_metrics=external,
                truth_presence_threshold=self.presence_spin.value() / 100.0,
                min_type_count=self.min_type_count.value(),
                min_clusters=min_c,
                max_clusters=max_c,
                som_runner=self._som_runner,
            )

        def _update_estimate(self):
            """Show the estimated number of fits for the current setup."""
            kw = self._gather_kwargs()
            if not kw['algo_selections']:
                self.estimate_lbl.setText("Select at least one algorithm.")
                return 0
            dr_map = normalize_dr_selections(kw['dim_reductions'],
                                             kw.get('dr_selections'))
            pre = expand_pre_combos(kw['data_types'], kw['scalings'], dr_map)
            n = count_combinations(pre, kw['algo_selections'])
            n_red = len([c for c in pre if c[2] != 'None'])
            msg = f"≈ {n:,} fits across {len(pre)} preprocessing combo(s)"
            if n_red:
                msg += f", incl. {n_red:,} embedding(s) to compute"
            self.estimate_lbl.setText(msg + ".")
            self.estimate_lbl.setStyleSheet(
                "color:#B45309;" if n_red > 40 else "")
            self._last_reduction_count = n_red
            return n

        def _run(self):
            """Validate the setup and start the sweep worker."""
            kw = self._gather_kwargs()
            if not kw['data_types'] or not kw['scalings'] or not kw['dim_reductions']:
                QMessageBox.warning(self, "Setup",
                                    "Pick at least one option on each axis.")
                return
            if not kw['algo_selections']:
                QMessageBox.warning(self, "Setup", "Select at least one algorithm.")
                return
            if self._is_unknown():
                if not kw['internal_metrics']:
                    QMessageBox.warning(self, "Setup",
                                        "Select at least one internal metric.")
                    return
            elif not kw['external_metrics']:
                QMessageBox.warning(self, "Setup",
                                    "Select at least one external metric.")
                return
            n = self._update_estimate()
            n_red = getattr(self, '_last_reduction_count', 0)
            if n_red > 40:
                ok = QMessageBox.question(
                    self, "Many embeddings",
                    f"This will compute {n_red:,} separate t-SNE/UMAP/PCA "
                    "embeddings before any clustering runs, which usually "
                    "dominates the runtime.\n\nProceed?")
                if ok != QMessageBox.Yes:
                    return
            elif n > 20000:
                ok = QMessageBox.question(
                    self, "Large sweep",
                    f"This will run about {n:,} fits and may take a while.\n"
                    "Proceed?")
                if ok != QMessageBox.Yes:
                    return
            self._last_min_type = kw['min_type_count']
            self.run_btn.setEnabled(False)
            self.cancel_btn.setEnabled(True)
            self._job = eta.Progress("Sweep", None)
            self._job.report(0.0, "Starting", count=(0, n))
            self._refresh_bar()
            self.progress_detail.setText("")
            self.progress_detail.setVisible(False)
            self._worker = _SweepWorker(kw)
            self._worker.host_config = (dict(self.node.config)
                                        if self.node is not None else None)
            self._worker.progressed.connect(self._on_progress)
            self._worker.done.connect(self._on_done)
            self._worker.failed.connect(self._on_failed)
            self._worker.start()

        def _cancel(self):
            """Request cancellation of the running sweep."""
            if self._worker is not None:
                self._worker.cancel_event.set()
                self.cancel_btn.setEnabled(False)

        def _refresh_bar(self):
            """Redraw the bar from the running sweep, in the same words as the clustering window."""
            job = self._job
            if job is None:
                self.progress.setValue(0)
                self.progress.setFormat("Ready")
                return
            self.progress.setValue(int(round(job.fraction() * 1000)))
            self.progress.setFormat(job.text())

        def _on_progress(self, done, total, msg):
            """Update the progress bar from worker progress signals."""
            head, _, detail = msg.partition(' · params: ')
            if self._job is not None:
                self._job.report(done / total if total else 0.0, head,
                                 count=(done, total))
            self._refresh_bar()
            self.progress.setToolTip(msg.replace(' · params: ', '\n'))
            self.progress_detail.setVisible(bool(detail))
            self.progress_detail.setText(detail)

        def _on_failed(self, msg):
            """Restore controls and report a sweep failure."""
            self.run_btn.setEnabled(True)
            self.cancel_btn.setEnabled(False)
            self._job = None
            self._refresh_bar()
            self.progress_detail.setVisible(False)
            QMessageBox.critical(self, "Sweep failed", msg)

        def _on_done(self, payload):
            """Store and display results once the sweep finishes."""
            self.run_btn.setEnabled(True)
            self.cancel_btn.setEnabled(False)
            self._job = None
            self._refresh_bar()
            self.progress_detail.setVisible(False)
            self._detail_pre = None
            if payload.get('error'):
                QMessageBox.warning(self, "No results", payload['error'])
                return
            self._last = payload
            self._last['unknown'] = self._is_unknown()
            self._show_results(payload)
            self._save_state()
            self.tabs.setCurrentIndex(1)

        def _show_results(self, payload):
            """Render the best-line summary, table and trust panel."""
            truth = payload.get('truth', {})
            counts = truth.get('counts', {})
            tsummary = ', '.join(f"{k}: {v}" for k, v in counts.items())
            results = payload.get('results', [])
            if not results:
                self.best_lbl.setText(
                    f"No partition fell within the cluster-count window. "
                    f"Truth groups — {tsummary}")
                return
            metric = self.rank_combo.currentText()
            self._repopulate_table()
            if not self._ranked:
                self.best_lbl.setText(
                    f"No partition could be ranked. Truth groups — {tsummary}")
                return
            best = self._ranked[0]
            if metric == 'Borda (Internal)':
                score_str = f"Borda ∑ (int) = {best.get('borda_score', 0):.1f}"
            elif metric == 'Borda (External)':
                score_str = f"Borda ∑ (ext) = {best.get('borda_score', 0):.1f}"
            else:
                score_str = f"{metric} = {best.get(metric, float('nan')):.3f}"
            if payload.get('unknown'):
                self.best_lbl.setText(
                    f"<b>Best pipeline ({score_str}):</b> "
                    f"{best['data_type']} · {best['scaling']} · {best['dim_reduction']}"
                    f"{_best_dr_suffix(best)} · "
                    f"{best['algorithm']} ({best['params_str']}) → "
                    f"{best['n_clusters']} clusters, {best['n_noise']} noise."
                    f"<br><span style='color:#64748B'>No ground truth — ranked by "
                    f"internal metric only "
                    f"({payload.get('completed')}/{payload.get('total')} fits)</span>")
            else:
                n_truth = max(len(counts) - 1, 0)
                self.best_lbl.setText(
                    f"<b>Best pipeline ({score_str}):</b> "
                    f"{best['data_type']} · {best['scaling']} · {best['dim_reduction']}"
                    f"{_best_dr_suffix(best)} · "
                    f"{best['algorithm']} ({best['params_str']}) → "
                    f"{best['n_clusters']} clusters, {best['n_noise']} noise "
                    f"(you named {n_truth} components)."
                    f"<br><span style='color:#64748B'>Truth groups — {tsummary} "
                    f"({'cancelled, partial' if payload.get('cancelled') else 'complete'}; "
                    f"{payload.get('completed')}/{payload.get('total')} fits)</span>")
            self.apply_btn.setEnabled(True)
            self.export_btn.setEnabled(True)
            self._populate_trust()

        def _repopulate_table(self):
            """Fill the leaderboard, ranked by the chosen metric, best row lit.

            Every scored pipeline is handed to the model — the sweep's full
            output stays reachable, sortable and exportable no matter how
            large the grid was.
            """
            if not self._last or not self._last.get('results'):
                self._model.clear()
                self._ranked = []
                return
            metric  = self.rank_combo.currentText()
            results = self._last['results']
            ext  = [o for o, cb in self.ext_boxes.items() if cb.isChecked()]
            intl = [o for o, cb in self.int_boxes.items() if cb.isChecked()]

            if metric == 'Borda (Internal)':
                self._ranked = borda_count_rank(results, intl, METRIC_REGISTRY)
                borda_col = 'Borda ∑ (int)'
            elif metric == 'Borda (External)':
                self._ranked = borda_count_rank(results, ext, EXTERNAL_METRICS)
                borda_col = 'Borda ∑ (ext)'
            else:
                self._ranked = rank_results(results, metric)
                borda_col = None

            cols = [('#', '_rank', 'int'),
                    ('Algorithm', 'algorithm', 'text'),
                    ('Data type', 'data_type', 'text'),
                    ('Scaling', 'scaling', 'text'),
                    ('Reduction', 'dim_reduction', 'text'),
                    ('Reduction params', 'dr_params_str', 'text'),
                    ('Params', 'params_str', 'text'),
                    ('K', 'n_clusters', 'int'),
                    ('Noise', 'n_noise', 'int')]
            cols += [(m, m, 'float') for m in ext + intl]
            cols += [(m, m, 'float') for m in SOM_QUALITY_COLS
                     if any(m in r for r in self._ranked)]
            if borda_col:
                cols.append((borda_col, 'borda_score', 'score'))
            self.table.setSortingEnabled(False)
            self._model.set_content(self._ranked, cols)
            self.table.horizontalHeader().setSortIndicator(0, Qt.AscendingOrder)
            self.table.setSortingEnabled(True)
            self.table.resizeColumnsToContents()

        def _populate_trust(self):
            """Fill the metric-trust table for the enabled internal metrics."""
            if self._last.get('unknown'):
                self.trust_table.setRowCount(0)
                return
            intl = [o for o, cb in self.int_boxes.items() if cb.isChecked()]
            ref = self.rank_combo.currentText()
            trust = analyze_metric_trust(self._last['results'], intl, reference=ref)
            self.trust_table.setColumnCount(3)
            self.trust_table.setHorizontalHeaderLabels(
                ['Internal metric', f"{ref} of its top pick", f"Spearman vs {ref}"])
            self.trust_table.setRowCount(len(trust))
            for r, t in enumerate(trust):
                tp, sp = t['top_pick_ref'], t['spearman']
                self.trust_table.setItem(r, 0, QTableWidgetItem(t['metric']))
                self.trust_table.setItem(r, 1, QTableWidgetItem(
                    '—' if tp != tp else f"{tp:.3f}"))
                self.trust_table.setItem(r, 2, QTableWidgetItem(
                    '—' if sp != sp else f"{sp:.3f}"))
            self.trust_table.resizeColumnsToContents()

        def _selected_result(self):
            """Return the result dict for the currently selected table row.

            The model holds the rows in display order, so the view's row index
            is the lookup key and stays correct after any re-sort.

            Returns:
                dict or None: The selected result, or None when nothing is
                    selected.
            """
            index = self.table.currentIndex()
            if not index.isValid():
                return None
            return self._model.result_at(index.row())

        def _labels_for_row(self, result):
            """Re-fit one pipeline to obtain its data matrix and cluster labels.

            Returns:
                tuple[np.ndarray or None, np.ndarray or None]: ``(data, labels)``
                    where ``data`` is the preprocessed matrix the labels were
                    produced on (needed for the per-cluster silhouette), or
                    ``(None, None)`` on failure.
            """
            try:
                if self._detail_pre is None:
                    self._detail_pre = Preprocessor(
                        self._get_particle_data(), self._get_elements(),
                        min_type_count=self._last_min_type)
                data = self._detail_pre.matrix(
                    result['data_type'], result['scaling'], result['dim_reduction'])
                labels = run_algorithm(result['algorithm'], result['params'], data,
                                       som_runner=self._som_runner)
                return data, labels
            except Exception:
                _itk_log.exception("Handled exception in _labels_for_row")
                return None, None

        def _on_row_selected(self, *_args):
            """Show the cluster-vs-truth breakdown for the selected pipeline.

            Args:
                *_args: Selection payloads from the view's ``selectionChanged``
                    signal; the current index is read from the view instead.
            """
            result = self._selected_result()
            if result is None or not self._last:
                return
            data, labels = self._labels_for_row(result)
            if labels is None:
                self.detail_table.setRowCount(0)
                return
            self._fill_detail_table(result, labels, data)

        def _fill_detail_table(self, result, labels, data=None):
            """Populate the detail table with per-cluster composition and quality.

            Each cluster row carries its size, its per-cluster mean silhouette (a
            tightness/separation read for that single cluster) and, in truth mode,
            its dominant truth group and the per-truth-name member counts. A final
            "missing / noise" row accounts for every particle not placed in a
            named cluster: rows the algorithm tagged as noise plus rows that were
            filtered out before clustering, so the column totals always reconcile
            with the original particle count.

            Args:
                result (dict): The selected result row.
                labels (np.ndarray): Cluster label per kept particle.
                data (np.ndarray or None): The matrix the labels came from, used
                    only for the per-cluster silhouette.
            """
            truth = self._last.get('truth', {})
            names = truth.get('names', [])
            name_to_id = truth.get('name_to_id', {})
            tlabels = truth.get('labels')
            labels = np.asarray(labels)
            sil = per_cluster_silhouette(data, labels) if data is not None else {}
            clusters = sorted(c for c in set(int(x) for x in np.unique(labels)) if c >= 0)
            n_noise = int(np.sum(labels < 0))
            n_original = len(self._get_particle_data())
            n_filtered = max(n_original - len(labels), 0)
            n_missing = n_noise + n_filtered
            unknown = (self._last.get('unknown')
                       or tlabels is None or len(tlabels) != len(labels))

            def _sil_cell(c):
                """Formatted per-cluster silhouette, or em dash when undefined."""
                v = sil.get(c)
                return '—' if v is None else f"{v:.3f}"

            if unknown:
                self.detail_table.setColumnCount(3)
                self.detail_table.setHorizontalHeaderLabels(
                    ['Cluster', 'Size', 'Silhouette'])
                self.detail_table.setRowCount(len(clusters) + 1)
                for r, c in enumerate(clusters):
                    size = int(np.sum(labels == c))
                    self.detail_table.setItem(r, 0, QTableWidgetItem(str(c)))
                    self.detail_table.setItem(r, 1, QTableWidgetItem(str(size)))
                    self.detail_table.setItem(r, 2, QTableWidgetItem(_sil_cell(c)))
                last = len(clusters)
                self.detail_table.setItem(last, 0, QTableWidgetItem('missing / noise'))
                self.detail_table.setItem(last, 1, QTableWidgetItem(str(n_missing)))
                self.detail_table.setItem(last, 2, QTableWidgetItem('—'))
                self.detail_table.resizeColumnsToContents()
                return

            headers = ['Cluster', 'Size', 'Silhouette', 'Dominant truth'] + names
            self.detail_table.setColumnCount(len(headers))
            self.detail_table.setHorizontalHeaderLabels(headers)
            self.detail_table.setRowCount(len(clusters) + 1)
            for r, c in enumerate(clusters):
                mask = labels == c
                size = int(mask.sum())
                counts = [int(np.sum(tlabels[mask] == name_to_id[nm])) for nm in names]
                dom = names[int(np.argmax(counts))] if counts else '—'
                cells = [str(c), str(size), _sil_cell(c), dom] + [str(x) for x in counts]
                for cc, val in enumerate(cells):
                    self.detail_table.setItem(r, cc, QTableWidgetItem(val))
            noise_mask = labels < 0
            noise_counts = ([int(np.sum(tlabels[noise_mask] == name_to_id[nm]))
                             for nm in names] if noise_mask.any() else [0] * len(names))
            last = len(clusters)
            last_cells = (['missing / noise', str(n_missing), '—', '—']
                          + [str(x) for x in noise_counts])
            for cc, val in enumerate(last_cells):
                self.detail_table.setItem(last, cc, QTableWidgetItem(val))
            self.detail_table.resizeColumnsToContents()

        def _apply_config(self, result):
            """Write a result's pipeline into the node's clustering config."""
            if result is None or self.node is None:
                return
            cfg = self.node.config
            cfg['data_type_display'] = result['data_type']
            cfg['scaling'] = {'None': 'Standard'}.get(
                result['scaling'], result['scaling'])
            cfg['dim_reduction'] = result['dim_reduction']
            cfg['dim_reduction_params'] = dict(result.get('dr_params') or {})
            cfg['selected_algorithm'] = result['algorithm']
            cfg['enabled_algorithms'] = [result['algorithm']]
            if 'k' in result['params']:
                cfg['min_clusters'] = cfg['max_clusters'] = int(result['params']['k'])
                cfg['live_k'] = int(result['params']['k'])
                cfg['auto_select_k'] = False
            # Copy every algorithm parameter into the shared config so all
            # sections (Settings, ② Clusters, ④ How it works) see the same
            # values. Parameter names match the engine's; the map translates
            # them to their node.config keys.
            try:
                from results.cluster.live import ALGO_PARAM_MAP
                pmap = ALGO_PARAM_MAP.get(result['algorithm'], {})
                for pkey, pval in (result.get('params') or {}).items():
                    if pkey == 'k':
                        continue
                    cfgkey = pmap.get(pkey)
                    if cfgkey:
                        cfg[cfgkey] = pval
            except Exception:
                _itk_log.exception("Handled exception copying params")
            try:
                self.node.configuration_changed.emit()
            except Exception:
                _itk_log.exception("Handled exception in _apply_config")

        def _prepare_host_for_cluster(self, result):
            """Set the host's K and enable Cluster/Bootstrap without evaluation.

            This removes the requirement to run K-evaluation first: the chosen K
            is pushed into the host's combo and the trigger buttons are enabled,
            so the host's own Cluster button works directly.

            Returns:
                bool: True if the host was prepared successfully.
            """
            host = self.host
            if host is None:
                return False
            k = int(result['params'].get('k', result.get('n_clusters', 2)))
            try:
                if hasattr(host, 'k_combo'):
                    host.k_combo.blockSignals(True)
                    if host.k_combo.findText(str(k)) < 0:
                        host.k_combo.addItem(str(k))
                    host.k_combo.setCurrentText(str(k))
                    host.k_combo.setEnabled(True)
                    host.k_combo.blockSignals(False)
                host.optimal_k = k
                host.optimal_algo = result['algorithm']
                if hasattr(host, 'cluster_btn'):
                    host.cluster_btn.setEnabled(True)
                if hasattr(host, 'bs_btn'):
                    host.bs_btn.setEnabled(True)
                return True
            except Exception:
                _itk_log.exception("Handled exception in _prepare_host_for_cluster")
                return False

        def _host_cluster(self):
            """Trigger the host's clustering run directly."""
            try:
                self.host._run_clustering()
                return True
            except Exception:
                _itk_log.exception("Handled exception in _host_cluster")
                return False

        def _host_bootstrap(self):
            """Prepare the host data matrix and run its K-stability bootstrap."""
            host = self.host
            if host is None:
                return False
            try:
                elements = self._get_elements()
                data = host._prepare_data(elements)
                if data is None or len(data) < 10:
                    QMessageBox.information(self, "Bootstrap",
                                            "Too few particles for a bootstrap.")
                    return False
                host._data_matrix_cache = data
                cfg = host.node.config
                enabled_metrics = cfg.get('enabled_metrics', [])
                safe = [m for m in METRIC_REGISTRY
                        if METRIC_REGISTRY[m].get('bootstrap_safe')]
                if not any(m in enabled_metrics for m in safe):
                    pick = safe[0] if safe else None
                    if pick:
                        cfg['enabled_metrics'] = list(enabled_metrics) + [pick]
                if not host.eval_results:
                    host.eval_results = host._evaluate_data(
                        data,
                        enabled_algos=cfg.get('enabled_algorithms'),
                        enabled_metrics=[m for m in cfg.get('enabled_metrics', [])
                                         if m in METRIC_REGISTRY])
                host._run_bootstrap()
                return True
            except Exception as exc:
                QMessageBox.warning(self, "Bootstrap",
                                    f"Could not start bootstrap: {exc}")
                return False

        def _apply_selected(self):
            """Apply the highlighted row and hand off to the host as chosen."""
            result = self._selected_result()
            if result is None and self._ranked:
                result = self._ranked[0]
            if result is None or self.node is None:
                return
            self._apply_config(result)
            prepped = self._prepare_host_for_cluster(result)
            if self.run_cluster_cb.isChecked() and self._host_cluster():
                self.accept()
                return
            if self.run_boot_cb.isChecked() and self._host_bootstrap():
                self.accept()
                return
            msg = ("Pipeline written to the clustering configuration. "
                   "② Cluster is ready with the chosen K — no evaluation needed."
                   if prepped else
                   "Pipeline written to the clustering configuration.")
            changed = _non_default_dr_params(result.get('dim_reduction'),
                                             result.get('dr_params'))
            if changed:
                msg += ("\n\nReduction settings applied too: "
                        + _dr_params_str(result.get('dim_reduction'), changed)
                        + ". They are visible under Settings › Preprocessing "
                        "and the live panel redraws in the same space.")
            QMessageBox.information(self, "Applied", msg)

        def _export_csv(self):
            """Write every attempted fit to a CSV file, failures included.

            The leaderboard holds only the fits that produced a usable
            partition. Exporting just those loses the distinction between a
            configuration that was never scheduled and one that was scheduled,
            ran, and failed — both simply have no row. That gap biases any
            average computed downstream, because the fits that die are rarely a
            random sample of the grid: a covariance type that goes singular, or
            a metric that is undefined on an embedding, drops out precisely
            where it performs worst, and the surviving mean then flatters it.

            Every attempted fit is therefore written. Successes carry
            ``status='ok'`` with their cluster counts, runtime and metric
            columns; failures carry ``status='failed'``, the recorded
            ``reason`` (``error``, ``no_labels``, ``out_of_range`` or
            ``metric_undefined``), their identifying parameter string, and
            empty metric cells. Reading the file back, the denominator of any
            per-algorithm summary is recoverable, and so is the question of why
            a configuration is absent.

            ``n_clusters`` counts the partition's groups but says nothing
            about how the particles are distributed between them, and those
            two are not interchangeable: nine balanced clusters and one
            cluster holding almost everything beside eight stragglers both
            report nine. The distinction is the difference between a real
            partition and a degenerate one, and it decides how an external
            score should be read — a high index earned on a partition whose
            largest cluster holds most of the data is measuring the majority
            class, not the clustering. ``cluster_sizes`` therefore records
            every cluster's particle count, largest first, and
            ``largest_cluster_frac`` gives the share held by the biggest one
            as a number that can be filtered and plotted directly.

            ``truth_counts`` carries the same information for the ground
            truth, as ``name:count`` per class. Class balance is a property of
            the dataset rather than of any fit, so it is repeated on every row
            alongside the other run-level columns; without it a score cannot
            be placed against the baseline a majority class already
            guarantees, and the rare classes that motivate the measurement in
            the first place are invisible.

            Five run-level columns are repeated on every row: ``n_particles``,
            ``n_features``, ``truth_counts``, ``seed`` and ``rank_by``. The first three make the
            file self-describing, since a sweep is usually analysed later and
            alongside others. ``rank_by`` names the metric the leaderboard was
            sorted by, which the ``rank`` column alone does not reveal — two
            files exported under different dropdown selections carry ranks that
            are not comparable, and without the column that difference is
            invisible.

            Note that :func:`compact_payload` rolls the per-configuration
            failure list into a summary before a project is saved, so the
            failure rows are available when exporting from a sweep that just
            finished, but not from one restored out of a project file. The
            confirmation message reports both counts so the difference is
            apparent at the point of export.
            """
            if not self._last or not self._last.get('results'):
                return
            path, _ = QFileDialog.getSaveFileName(
                self, "Export results", "cluster_test_results.csv", "CSV (*.csv)")
            if not path:
                return
            import csv
            rank_by = self.rank_combo.currentText()
            results = rank_results(self._last['results'], rank_by)
            failures = self._last.get('failures', [])
            metric_cols = ([m for m in EXTERNAL_METRICS if m in results[0]] +
                           [m for m in METRIC_REGISTRY if m in results[0]] +
                           [m for m in SOM_QUALITY_COLS if any(m in r for r in results)])
            n_particles = self._last.get('n_particles', '')
            n_features = self._last.get('n_features', '')
            truth_counts = self._last.get('truth_counts_str', '')
            seed = self._last.get('seed', SWEEP_SEED)
            with open(path, 'w', newline='', encoding='utf-8') as f:
                w = csv.writer(f)
                w.writerow(['rank', 'status', 'reason', 'algorithm', 'data_type',
                            'scaling', 'dim_reduction', 'dr_params_str', 'params',
                            'n_clusters', 'n_noise', 'cluster_sizes',
                            'largest_cluster_frac', 'runtime_s',
                            'n_particles', 'n_features', 'truth_counts', 'seed',
                            'rank_by'] + metric_cols)
                for i, row in enumerate(results):
                    w.writerow([i + 1, 'ok', '', row['algorithm'],
                                row['data_type'], row['scaling'],
                                row['dim_reduction'],
                                row.get('dr_params_str', ''),
                                row['params_str'], row['n_clusters'],
                                row['n_noise'], row.get('cluster_sizes', ''),
                                row.get('largest_cluster_frac', ''),
                                row['runtime_s'],
                                n_particles, n_features, truth_counts, seed,
                                rank_by]
                               + [row.get(m, '') for m in metric_cols])
                for row in failures:
                    w.writerow(['', 'failed', row.get('reason', ''),
                                row.get('algorithm', ''), row.get('data_type', ''),
                                row.get('scaling', ''), row.get('dim_reduction', ''),
                                row.get('dr_params_str', ''),
                                row.get('params_str', ''), '', '', '', '', '',
                                n_particles, n_features, truth_counts, seed,
                                rank_by]
                               + ['' for _ in metric_cols])
            QMessageBox.information(
                self, "Exported",
                f"Saved to {path}\n{len(results)} fits, {len(failures)} failures.")

        def _collect_state(self):
            """Return a serialisable snapshot of setup and results.

            The snapshot is stored on the node, which the project file saves
            and restores, so a sweep survives closing the project rather than
            only the current session. Results are compacted first — see
            :func:`compact_payload`.

            Returns:
                dict: Setup selections plus the compacted sweep payload.
            """
            return {
                'components': self.components_edit.text(),
                'presence_pct': self.presence_spin.value(),
                'data_types': [o for o, cb in self.data_boxes.items() if cb.isChecked()],
                'scalings': [o for o, cb in self.scale_boxes.items() if cb.isChecked()],
                'dim_reductions': [o for o, cb in self.dr_boxes.items() if cb.isChecked()],
                'ext': [o for o, cb in self.ext_boxes.items() if cb.isChecked()],
                'int': [o for o, cb in self.int_boxes.items() if cb.isChecked()],
                'min_k': self.min_k.value(),
                'max_k': self.max_k.value(),
                'min_type_count': self.min_type_count.value(),
                'rank_by': self.rank_combo.currentText(),
                'unknown': self._is_unknown(),
                'kfilter': self.kfilter_cb.isChecked(),
                'algos': {n: c.get_state() for n, c in self.algo_cards.items()},
                'dr_params': {n: c.get_state()
                              for n, c in getattr(self, 'dr_cards', {}).items()},
                'last': compact_payload(self._last),
                'last_min_type': self._last_min_type,
            }

        def _save_state(self):
            """Persist the current snapshot on the node for later openings."""
            if self.node is not None:
                try:
                    self.node._cluster_test_state = self._collect_state()
                except Exception:
                    _itk_log.exception("Handled exception in _save_state")

        def _restore_state(self):
            """Restore setup and results from the node, if any were saved."""
            state = getattr(self.node, '_cluster_test_state', None) if self.node else None
            if not state:
                return
            try:
                self.components_edit.setText(state.get('components', self.components_edit.text()))
                self.presence_spin.setValue(
                    float(state.get('presence_pct', self.presence_spin.value())))
                self._set_axis(self.data_boxes, state.get('data_types'))
                self._set_axis(self.scale_boxes, state.get('scalings'))
                self._set_axis(self.dr_boxes, state.get('dim_reductions'))
                for n, st in (state.get('dr_params') or {}).items():
                    if n in getattr(self, 'dr_cards', {}):
                        self.dr_cards[n].set_state(st)
                self._set_axis(self.ext_boxes, state.get('ext'))
                self._set_axis(self.int_boxes, state.get('int'))
                self.gt_group.setChecked(not bool(state.get('unknown', True)))
                self._on_mode_changed(self.gt_group.isChecked())
                self.kfilter_cb.setChecked(bool(state.get('kfilter', False)))
                self._on_kfilter_toggled(self.kfilter_cb.isChecked())
                if state.get('min_k'):
                    self.min_k.setValue(state['min_k'])
                if state.get('max_k'):
                    self.max_k.setValue(state['max_k'])
                if state.get('min_type_count'):
                    self.min_type_count.setValue(state['min_type_count'])
                if state.get('rank_by'):
                    self._refresh_rank_combo()
                    self.rank_combo.setCurrentText(state['rank_by'])
                for n, st in state.get('algos', {}).items():
                    if n in self.algo_cards:
                        self.algo_cards[n].set_state(st)
                self._last_min_type = state.get('last_min_type', 1)
                self._last = state.get('last')
                if self._last:
                    self._show_results(self._last)
            except Exception:
                _itk_log.exception("Handled exception in _restore_state")

        def _set_axis(self, boxes, values):
            """Check exactly the boxes whose option appears in ``values``."""
            if values is None:
                return
            for o, cb in boxes.items():
                cb.setChecked(o in values)

        def _clear_data(self):
            """Forget saved results and clear the results view for this node."""
            ok = QMessageBox.question(
                self, "Delete data",
                "Forget the saved sweep results for this node?")
            if ok != QMessageBox.Yes:
                return
            self._last = None
            self._ranked = []
            self._detail_pre = None
            if self.node is not None:
                try:
                    self.node._cluster_test_state = None
                except Exception:
                    _itk_log.exception("Handled exception in _clear_data")
            self._model.clear()
            self.detail_table.setRowCount(0)
            self.trust_table.setRowCount(0)
            self.best_lbl.setText("Run a sweep to see results.")
            self.apply_btn.setEnabled(False)
            self.export_btn.setEnabled(False)

        def closeEvent(self, event):
            """Persist setup and results when the dialog closes."""
            self._save_state()
            super().closeEvent(event)

    def attach_to_dialog(host_dialog):
        """Add a 'Custom Test' button to an existing clustering dialog.

        Inserts a button after the host's ② Cluster button that opens the
        :class:`CustomClusterTestDialog`.  Returns the created button, or
        ``None`` if the host layout could not be found.

        Args:
            host_dialog (QDialog): The owning ``ClusteringDisplayDialog``.

        Returns:
            QPushButton or None: The created button.
        """
        btn = QPushButton("Everything at once")
        btn.setObjectName("toolBtn")
        btn.setFixedHeight(30)

        def _open():
            """Open the custom-test dialog wired to the host's data and SOM."""
            dlg = CustomClusterTestDialog(
                host_dialog=host_dialog,
                node=getattr(host_dialog, 'node', None),
                som_runner=make_host_som_runner(host_dialog),
            )
            dlg.setWindowModality(Qt.NonModal)
            dlg.setWindowFlags(dlg.windowFlags() | Qt.Window)
            host_dialog._custom_test_dialog = dlg
            dlg.show()

        btn.clicked.connect(_open)
        try:
            export = getattr(host_dialog, 'export_btn', None)
            lay = getattr(host_dialog, '_toolbar_row', None)
            if lay is None and export is not None and export.parent() is not None:
                lay = export.parent().layout()
            after = getattr(host_dialog, 'cluster_btn', None)
            if lay is not None and after is not None and lay.indexOf(after) >= 0:
                lay.insertWidget(lay.indexOf(after) + 1, btn)
            elif lay is not None and export is not None:
                idx = lay.indexOf(export)
                lay.insertWidget(max(idx, 0), btn)
        except Exception:
            _itk_log.exception("Handled exception in attach_to_dialog")
        return btn