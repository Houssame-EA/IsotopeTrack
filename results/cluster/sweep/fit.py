"""Preparing the data and fitting one clustering of the sweep."""

from __future__ import annotations

import logging

import numpy as np
from sklearn.cluster import (
    DBSCAN,
    HDBSCAN,
    OPTICS,
    AgglomerativeClustering,
    Birch,
    KMeans,
    MeanShift,
    MiniBatchKMeans,
    SpectralClustering,
)
from sklearn.mixture import GaussianMixture

from results.cluster.options import DATA_KEY_MAP, as_flag, effective_metric
from results.cluster.particle_matrix import common_types, particle_matrix
from results.cluster.prep import apply_reduction
from results.cluster.sweep.options import ALGO_PARAM_SPECS, freeze_params
from results.compositional import _apply_clr, _apply_ilr, _apply_robust_zscore
from results.particle_reader import take_particles
from utils.numba_guard import numba_serial

_itk_log = logging.getLogger('IsotopeTrack.results.cluster.sweep.fit')


SWEEP_SEED = 42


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
            particle_data (ParticleTable): The particles.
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

        counts = particle_matrix(particle_data, 'Counts', DATA_KEY_MAP['Counts'], self.elements)
        if counts.size == 0:
            self.keep_mask = np.zeros(len(particle_data), dtype=bool)
        elif filter_zeros:
            self.keep_mask = np.any(counts > 0, axis=1)
        else:
            self.keep_mask = np.ones(len(counts), dtype=bool)

        if self.min_type_count > 1 and counts.size and self.keep_mask.any():
            kept_idx = np.where(self.keep_mask)[0]
            self.keep_mask[kept_idx] = common_types(counts[kept_idx], self.min_type_count)

        self._particles = take_particles(particle_data, np.flatnonzero(self.keep_mask))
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
            self._raw_cache[data_type] = particle_matrix(
                self._particles, data_type, DATA_KEY_MAP.get(data_type, 'elements'),
                self.elements)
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
            dim_reduction (str): A key from :data:`DIM_REDUCTION_OPTIONS`.
            params (dict or None): Reduction parameters, as built by
                :func:`build_dr_param_grid`. None runs the reduction at its
                spec defaults, which reproduce the historical behaviour.

        Returns:
            np.ndarray: The reduced matrix.
        """
        params = dict(params or {})
        key = (data_type, scaling, dim_reduction, freeze_params(params))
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
            max_size = int(params.get('max_cluster_size', 0))
            with numba_serial("HDBSCAN (sweep)"):
                return _go(HDBSCAN(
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


def make_host_som_runner(fits):
    """Return a function that trains a map and leaves the last map as it was.

    :meth:`~results.cluster.fits.Fits.run_som` keeps the trained map, which the
    clustering window draws. A sweep trains one for every number of clusters
    and preparation, so without this the window would show the last map of the
    sweep instead of the map of the user's own clustering.

    After each call ``last_quality`` of the function holds the quantization and
    topographic errors of the map (``{'qe', 'te'}``) for the sweep table.

    Args:
        fits (Fits or None): What fits the maps, with the settings of the node.

    Returns:
        callable or None: ``f(k, data, som_params=None) -> labels``, or None
            without ``fits``.
    """
    if fits is None:
        return None

    def _runner(k, data, som_params=None):
        """Train a map and cluster its neurons.

        Args:
            k (int): Number of clusters.
            data (np.ndarray): Prepared matrix.
            som_params (dict or None): Map settings that differ from the
                settings of the node.

        Returns:
            np.ndarray or None: Cluster of each row.
        """
        kept = fits.som, fits.som_labels
        _runner.last_quality = None
        try:
            labels = fits.run_som(k, data, {**fits.node.config, **(som_params or {})})
            _runner.last_quality = getattr(fits.som, 'quality', None)
            return labels
        finally:
            fits.som, fits.som_labels = kept

    _runner.last_quality = None
    return _runner
