"""The clustering of a node: its data, the fits, the scores and what the clusters are made of."""

from __future__ import annotations

import logging
import threading
import time

import numpy as np
from scipy.cluster.hierarchy import fcluster as scipy_fcluster
from scipy.cluster.hierarchy import linkage as scipy_linkage

from results.cluster import eta, safe_switch
from results.cluster import helper as fit_helper
from results.cluster.best_k import (
    K_RULE_OPTIONS,
    K_RULE_USUAL,
    vote_optimal_per_metric,
)
from results.cluster.fits import Fits
from results.cluster.helper import StopRequested
from results.cluster.metrics import (
    CVI_FUNCS,
    DEFAULT_METRICS,
    METRIC_KEYS,
    METRIC_REGISTRY,
)
from results.cluster.options import (
    DATA_KEY_MAP,
    DENSITY_BASED_ALGOS,
    UMAP_OK,
    normalize_metric,
)
from results.cluster.output import reduction_info
from results.cluster.particle_matrix import common_types, particle_matrix
from results.cluster.prep import apply_reduction
from results.cluster.som import som_auto_shape
from results.compositional import _apply_clr, _apply_ilr, _apply_robust_zscore
from results.particle_reader import (
    isotope_values,
    particle_values,
    take_particles,
)
from results.utils_sort import sort_elements_by_mass

_itk_log = logging.getLogger('IsotopeTrack.results.cluster.fitter')


def filter_rare_particle_types(matrix, sample_labels, original_indices, min_count):
    """Remove particles whose elemental signature occurs fewer than min_count times.

    A particle's type is the frozen set of column indices (elements) whose
    value is strictly greater than zero. Groups whose total size is strictly
    less than min_count are dropped entirely before scaling or dim-reduction.

    Args:
        matrix (np.ndarray): Raw data matrix (n_particles, n_elements).
        sample_labels (np.ndarray): 1-D array of sample name strings.
        original_indices (np.ndarray): 1-D array of original particle indices.
        min_count (int): Minimum group size to retain.

    Returns:
        tuple[np.ndarray, np.ndarray, np.ndarray]: Filtered
            (matrix, sample_labels, original_indices).
    """
    keep = common_types(matrix, min_count)
    return matrix[keep], sample_labels[keep], original_indices[keep]


def describe_clusters(labels, values, elements, names, codes):
    """Statistics of every cluster of one clustering.

    Args:
        labels (np.ndarray): Cluster of each particle; -1 is noise.
        values (IsotopeValues): Values of the same particles.
        elements (list[str]): Elements to describe, in order.
        names (np.ndarray | None): Sample names, sorted.
        codes (np.ndarray | None): Position in ``names`` of each
            particle's sample.

    Returns:
        dict: ``{cluster id: description}`` without the noise.
    """
    held = labels[:values.count]
    members = {}
    for cid in np.unique(labels):
        rows = np.flatnonzero(held == cid)
        if cid != -1 and len(rows):
            members[cid] = rows

    stats = {cid: {} for cid in members}
    means = {cid: {} for cid in members}
    for el in elements:
        column = values.column(el)
        for cid, rows in members.items():
            mine = column[rows]
            means[cid][el] = np.mean(mine)
            present = mine[mine > 0]
            found = len(present)
            stats[cid][el] = {
                'mean': np.mean(present) if found else 0,
                'median': np.median(present) if found else 0,
                'std': np.std(present) if found else 0,
                'count': found,
                'total_particles': len(rows),
                'frequency': found / len(rows) if found else 0,
            }

    described = {}
    for cid, rows in members.items():
        total_mean = sum(means[cid].values())
        if total_mean > 0:
            pcts = {e: (v / total_mean * 100) for e, v in means[cid].items()}
        else:
            pcts = {e: 0.0 for e in elements}
        composition = sorted(((e, p) for e, p in pcts.items() if p > 0),
                             key=lambda t: t[1], reverse=True)
        breakdown = {}
        if codes is not None:
            counts = np.bincount(codes[labels == cid], minlength=len(names))
            total = int(counts.sum())
            breakdown = {
                str(names[i]): {'count': int(counts[i]), 'fraction': int(counts[i]) / total}
                for i in np.flatnonzero(counts)}
        described[cid] = {
            'element_stats':      stats[cid],
            'element_pcts':       pcts,
            'composition':        composition,
            'dominant_elements':  [(e, p / 100) for e, p in composition[:3]],
            'cluster_type':       '',
            'cluster_type_short': '',
            'particle_count':     len(rows),
            'sample_breakdown':   breakdown,
        }
    return described


class Fitter(Fits):
    """Prepares the particles, clusters them and scores the clusterings, without a window.

    The clustering window owns one. Long fits run in a helper process (see
    :mod:`results.cluster.helper`), so Stop ends them at once.

    Attributes:
        matrix (np.ndarray): The prepared data that is clustered, or None.
        raw (np.ndarray): The same particles before scaling, or None.
        kept_elements (list[str]): Columns of ``raw``.
        samples (np.ndarray): Sample of each row, or None.
        rows (np.ndarray): Position of each row in the particles of the node.
        reduction (dict): What the reduction found, or None.
        stop_event (threading.Event): Set when Stop was pressed.
        stop_raises (bool): The running job stops between two fits.
    """

    def __init__(self, node):
        """Start without data.

        Args:
            node: The clustering node.
        """
        super().__init__(node)
        self.matrix = None
        self.raw = None
        self.kept_elements = []
        self.samples = None
        self.rows = None
        self.reduction = None
        self.tree = None
        self.tree_key = None
        self.som_shape_memo = None
        self.stop_event = threading.Event()
        self.stop_raises = False
        self._helpers = {}

    def forget_data(self):
        """Prepare the data again next time, after a changed setting."""
        self.matrix = None
        self.tree = None
        self.tree_key = None

    def is_multi(self):
        """Return whether the node got several samples."""
        return bool(self.node.input_data and
                    self.node.input_data.get('type') == 'multiple_sample_data')

    def elements(self):
        """Return the isotopes chosen on the canvas, sorted by mass."""
        if not self.node.input_data:
            return []
        isotopes = self.node.input_data.get('selected_isotopes', [])
        if isotopes:
            labels = [iso['label'] for iso in isotopes]
            return sort_elements_by_mass(labels)
        return []

    def particle_count(self):
        """Number of particles the next run will cluster, as far as is known.

        Returns:
            int: Rows of the prepared matrix, or the input particles before it
            has been prepared, or 0.
        """
        data = getattr(self, 'matrix', None)
        if data is not None:
            return len(data)
        try:
            return len((self.node.input_data or {}).get('particle_data', []) or [])
        except Exception:
            _itk_log.exception("Handled exception counting the particles")
            return 0

    def scaled_matrix(self, elements):
        """Build the filtered, scaled particle matrix, before any reduction.

        Changes nothing on the dialog, so it can also be used to preview the
        data, e.g. to say how big an Auto SOM map will be.

        Args:
            elements (list[str]): Element columns, in order.

        Returns:
            tuple | None: ``(matrix, sample_labels, original_indices, raw,
                elements)``, or None when there is no data.
        """
        if not self.node.input_data or not elements:
            return None

        cfg = self.node.config
        dt = cfg.get('data_type_display', 'Counts')
        dk = DATA_KEY_MAP.get(dt, 'elements')
        particles = self.node.input_data.get('particle_data', [])
        if not particles:
            return None

        is_multi = self.node.input_data.get('type') == 'multiple_sample_data'

        matrix = particle_matrix(particles, dt, dk, elements)
        sample_labels = np.array(particle_values(particles, 'source_sample', 'Sample')
                                 if is_multi else ['Sample'] * len(particles))

        original_indices = np.arange(len(particles))

        if cfg.get('filter_zeros', True):
            mask = np.any(matrix > 0, axis=1)
            matrix = matrix[mask]
            sample_labels = sample_labels[mask]
            original_indices = original_indices[mask]


        filtered_elements = list(elements)
        if matrix.size > 0:
            min_count = int(cfg.get('min_particle_type_count', 5))
            matrix, sample_labels, original_indices = filter_rare_particle_types(
                matrix, sample_labels, original_indices, min_count
            )
        raw = matrix.copy()

        scaling = cfg.get('scaling', 'CLR')
        if scaling == 'CLR':
            matrix = _apply_clr(matrix)
        elif scaling == 'ILR':
            matrix = _apply_ilr(matrix)
        elif scaling == 'Robust Z-score':
            matrix = _apply_robust_zscore(matrix)
        return matrix, sample_labels, original_indices, raw, filtered_elements

    def prepare(self, elements):
        """Prepare data matrix — identical logic to original."""
        scaled = self.scaled_matrix(elements)
        if scaled is None:
            self.kept_elements = list(elements) if elements else []
            return None
        matrix, sample_labels, original_indices, raw, filtered_elements = scaled
        cfg = self.node.config
        self.kept_elements = filtered_elements
        self.rows = original_indices
        self.raw = raw
        self.samples = sample_labels

        dr = cfg.get('dim_reduction', 'None')
        fitted = {}
        t_red = time.perf_counter()
        matrix = self.reduce_where_stoppable(dr, matrix, cfg.get('dim_reduction_params'), fitted)
        if dr not in (None, '', 'None'):
            eta.learn('reduce:' + dr, len(matrix), time.perf_counter() - t_red)

        cfg['_matrix_mode'] = dr if dr != 'UMAP' or UMAP_OK else 'None'
        self.reduction = reduction_info(cfg['_matrix_mode'], fitted.get('model'),
                                              filtered_elements)
        return matrix

    def predicted_som_shape(self):
        """Return ``(rows, cols, n_particles)`` an Auto map gets, or None.

        Uses the matrix ② Cluster clusters when it is prepared. Before any run
        it builds the filtered, scaled matrix itself, which is the same matrix
        unless a reduction is applied before clustering; PCA keeps the
        particles and the spread along the first two components, so the size
        is the same then too. The answer is remembered until the data or the
        settings that shape the matrix change.

        Returns:
            tuple | None: The shape and particle count, or None without data.
        """
        data = getattr(self, 'matrix', None)
        if data is not None:
            key = ('cache', id(data))
        else:
            cfg = self.node.config
            particles = (self.node.input_data or {}).get('particle_data') or []
            elements = tuple(self.elements())
            key = ('preview', id(particles), len(particles), elements,
                   cfg.get('data_type_display'), cfg.get('filter_zeros', True),
                   cfg.get('min_particle_type_count', 5), cfg.get('scaling', 'CLR'))
        memo = getattr(self, 'som_shape_memo', None)
        if memo is not None and memo[0] == key:
            return memo[1]
        if data is None:
            scaled = self.scaled_matrix(list(key[3]))
            data = None if scaled is None else scaled[0]
        shape = None
        if data is not None and len(data) >= 2:
            rows, cols = som_auto_shape(data)
            shape = (int(rows), int(cols), int(len(data)))
        self.som_shape_memo = (key, shape)
        return shape

    def k_rule(self):
        """Return the node's K selection rule, one of :data:`K_RULE_OPTIONS`."""
        rule = self.node.config.get('k_rule', K_RULE_USUAL)
        return rule if rule in K_RULE_OPTIONS else K_RULE_USUAL

    def live_k_supported(self):
        """Return whether the current algorithm supports live K dragging.

        Live mode is only offered for algorithms that re-solve cheaply for a
        new K on already-prepared data: Hierarchical (recut of a cached tree)
        and K-Means (fast refit).  All others stay on the explicit button.

        Returns:
            bool: True if the single selected algorithm supports live K.
        """
        enabled = self.node.config.get('enabled_algorithms',
                                       ['K-Means', 'Hierarchical', 'DBSCAN'])
        return len(enabled) == 1 and enabled[0] in ('Hierarchical', 'K-Means')

    def eval_seconds(self, algos, metric_names, n, include_prepare):
        """Seconds one pass of ① Evaluate K is expected to take.

        Args:
            algos (list[str]): Algorithms scored.
            metric_names (list[str]): Metrics computed for every fit.
            n (int): Number of particles.
            include_prepare (bool): Add the data preparation and reduction.

        Returns:
            float: Predicted seconds.
        """
        cfg = self.node.config
        lo = int(cfg.get('min_clusters', 2))
        hi = int(cfg.get('max_clusters', 20))
        keys = [METRIC_REGISTRY[m]['key'] for m in metric_names if m in METRIC_REGISTRY]
        per_fit = sum(eta.predict('metric:' + k, n) for k in keys)
        total = 0.0
        for algo in algos:
            steps = 1 if algo in DENSITY_BASED_ALGOS else max(hi - lo + 1, 1)
            total += steps * (eta.predict(algo, n) + per_fit)
        dr = cfg.get('dim_reduction', 'None')
        if include_prepare and dr not in (None, '', 'None'):
            total += eta.predict('reduce:' + dr, n)
        return total

    def assign_metric(self, algo):
        """Distance used to give unsampled particles their nearest sampled particle's cluster.

        Matches the distance the algorithm itself clusters with, so a particle
        joins the cluster it would most plausibly have been put in.

        Args:
            algo (str): Algorithm name.

        Returns:
            str: A scikit-learn metric name.
        """
        cfg = self.node.config
        if algo == 'Hierarchical' and cfg.get('hier_linkage', 'ward') != 'ward':
            return normalize_metric(cfg.get('hier_metric', 'euclidean'))
        if algo == 'DBSCAN':
            return normalize_metric(cfg.get('dbscan_metric', 'euclidean'))
        return 'euclidean'

    def memory_plan(self, algos, data):
        """List the enabled algorithms that cannot fit in memory for ``data``.

        Runs on the clustering worker. Never raises: when the estimate fails,
        nothing is switched and the run behaves as before.

        Args:
            algos (list[str]): Enabled algorithms.
            data (np.ndarray): Prepared matrix about to be clustered.

        Returns:
            list[dict]: Entries from :func:`safe_switch.plan`.
        """
        cfg = self.node.config
        try:
            return safe_switch.plan(
                [a for a in algos if a != 'SOM'], data, cfg,
                dbscan_metric=normalize_metric(cfg.get('dbscan_metric', 'euclidean')))
        except Exception:
            _itk_log.exception("Handled exception planning the memory guard")
            return []

    def helper_here(self):
        """The helper process of the job running on this thread, if any.

        Each clustering job takes its own helper for its thread (see
        :meth:`run_with_helper`); work on any other thread fits in the app.

        Returns:
            fit_helper.Helper or None: The helper, or None.
        """
        return self._helpers.get(threading.get_ident())

    def drop_helper(self, exc):
        """Fall back to fitting in the app when the helper fails.

        Args:
            exc (Exception): What went wrong with the helper.
        """
        _itk_log.warning("Clustering helper unavailable, fitting in the app instead: %s", exc)
        h = self._helpers.pop(threading.get_ident(), None)
        if h is not None:
            h.kill()

    def run_with_helper(self, job):
        """Run a clustering job on this thread with its own helper process.

        Args:
            job (callable): The worker's pipeline.
        """
        h = None
        try:
            h = fit_helper.acquire()
        except Exception:
            _itk_log.exception("Handled exception starting the clustering helper")
        helpers = self._helpers
        tid = threading.get_ident()
        if h is not None:
            helpers[tid] = h
        try:
            job()
        finally:
            fit_helper.release(helpers.pop(tid, None))

    def arm_stop(self, raises):
        """Arm the Stop button for a job that is about to start.

        Args:
            raises (bool): True for jobs stopped between fits (② Cluster,
                ① Evaluate K); False for those with their own cancel flag
                (Bootstrap K, Stability).
        """
        self.stop_event.clear()
        self.stop_raises = raises

    def check_stop(self):
        """Stop the running ② Cluster or ① Evaluate K if the user pressed Stop.

        Called before every fit, so the work ends after the fit in progress.

        Raises:
            StopRequested: When Stop was pressed for a job that stops this way.
        """
        ev = getattr(self, 'stop_event', None)
        if ev is not None and ev.is_set() and getattr(self, 'stop_raises', False):
            raise StopRequested()

    def fit_where_stoppable(self, name, k, data):
        """Fit in the job's helper process, so Stop ends it at once.

        Outside a clustering job, or when the helper cannot run, the fit
        happens in the app as before. The helper runs the same code with the same
        settings, and its fitted model is kept for the ③ Clusters tab.

        Args:
            name (str): Algorithm name.
            k (int): Cluster count.
            data (np.ndarray): The prepared matrix.

        Returns:
            np.ndarray or None: Integer labels, or None when unavailable.
        """
        h = self.helper_here()
        if h is None:
            return self.fit_one(name, k, data)
        if name == 'SOM':
            return self.som_where_stoppable(k, data, self.node.config)
        try:
            labels, est, gmm = h.fit(name, k, data, dict(self.node.config), self.stop_event)
        except fit_helper.HelperFailed as exc:
            self.drop_helper(exc)
            return self.fit_one(name, k, data)
        if est is not None:
            self.fitted[name] = est
        if name == 'Gaussian Mixture':
            self.gmm = gmm
        return labels

    def som_where_stoppable(self, k, data, cfg):
        """Train the SOM in the job's helper process, so Stop ends it at once.

        The trained map and its neuron labels come back to
        ``som`` / ``som_labels``, as :meth:`run_som` leaves them,
        so the SOM tab draws the same maps.

        Args:
            k (int): Number of final clusters.
            data (np.ndarray): Preprocessed data matrix.
            cfg (dict): Configuration dictionary.

        Returns:
            np.ndarray or None: Cluster label per data point.
        """
        h = self.helper_here()
        if h is not None:
            try:
                labels, som, neuron_labels = h.som(k, data, dict(cfg), self.stop_event)
                self.som = som
                self.som_labels = neuron_labels
                return labels
            except fit_helper.HelperFailed as exc:
                self.drop_helper(exc)
        return self.run_som(k, data, cfg)

    def embed_where_stoppable(self, xs, projection, n_dims, params):
        """Compute a ③ Clusters display projection in the job's helper process.

        Args:
            xs (np.ndarray): Scaled particle matrix shown in the tab.
            projection (str): ``PCA``, ``t-SNE`` or ``UMAP``.
            n_dims (int): 2 or 3.
            params (dict or None): Reduction settings.

        Returns:
            tuple: ``(points, variance ratios, projection used, loadings)``.
        """
        from results.cluster.live import _embed
        h = self.helper_here()
        if h is not None:
            try:
                return h.embed(xs, projection, n_dims, params, self.stop_event)
            except fit_helper.HelperFailed as exc:
                self.drop_helper(exc)
        return _embed(xs, projection, n_dims, params)

    def reduce_where_stoppable(self, method, matrix, params, fitted):
        """Run the t-SNE, UMAP or PCA step in the job's helper process.

        Args:
            method (str): Reduction name.
            matrix (np.ndarray): Scaled particle matrix.
            params (dict or None): Reduction settings.
            fitted (dict): Receives the fitted reduction model.

        Returns:
            np.ndarray: The reduced matrix.
        """
        h = self.helper_here()
        if h is not None and method not in (None, '', 'None'):
            try:
                out, got = h.reduce(method, matrix, params, self.stop_event)
                fitted.update(got or {})
                return out
            except fit_helper.HelperFailed as exc:
                self.drop_helper(exc)
        return apply_reduction(method, matrix, params, keep=fitted)

    def timed_metric(self, key, data, labels):
        """Compute one validity index, in the job's helper when there is one, and time it.

        Args:
            key (str): Metric key in ``CVI_FUNCS``.
            data (np.ndarray): The prepared matrix.
            labels (np.ndarray): Cluster labels.

        Returns:
            float: The index value.
        """
        t0 = time.perf_counter()
        value = None
        h = self.helper_here()
        if h is not None:
            try:
                value = h.metric(key, data, labels, self.stop_event)
            except fit_helper.HelperFailed as exc:
                self.drop_helper(exc)
                h = None
        if h is None:
            value = CVI_FUNCS[key](data, labels)
        eta.learn('metric:' + key, len(data), time.perf_counter() - t0)
        return value

    def run_algo(self, name, k, data):
        """Fit one algorithm and teach the time estimate how long it took.

        Args:
            name (str): Algorithm name.
            k (int): Cluster count.
            data (np.ndarray): The prepared matrix.

        Returns:
            np.ndarray or None: Integer labels, or None when unavailable.
        """
        self.check_stop()
        t0 = time.perf_counter()
        labels = self.fit_where_stoppable(name, k, data)
        if labels is not None and data is not None:
            eta.learn(name, len(data), time.perf_counter() - t0)
        return labels

    def recut_tree(self, data, k, cfg):
        """Cut a cached hierarchical linkage tree at K clusters.

        The linkage tree is the expensive part of hierarchical clustering and
        is independent of K, so it is computed once and cached keyed on the
        data identity plus linkage/metric settings.  Subsequent K changes only
        recut the cached tree with ``fcluster`` — effectively instant — which
        is what makes the live K slider animate clusters merging and splitting.

        Args:
            data (np.ndarray): Preprocessed data matrix.
            k (int): Desired number of clusters.
            cfg (dict): Configuration dictionary (linkage/metric).

        Returns:
            np.ndarray: Zero-based cluster label per sample.
        """
        linkage_method = cfg.get('hier_linkage', 'ward')
        metric = (cfg.get('hier_metric', 'euclidean')
                  if linkage_method != 'ward' else 'euclidean')
        key = (id(data), data.shape, linkage_method, metric)
        if self.tree_key != key or self.tree is None:
            self.tree = scipy_linkage(
                data, method=linkage_method, metric=metric)
            self.tree_key = key
        labels = scipy_fcluster(self.tree, t=k, criterion='maxclust')
        return labels - 1

    def evaluate(self, data, *, enabled_algos=None,
                       enabled_metrics=None, min_k=None, max_k=None,
                       collect_som=False, progress_cb=None):
        """Run the full algorithm × K × metric sweep on ``data`` once.

        Pulled out of :meth:`_run_evaluation` so that the same logic can be
        reused for bootstrap iterations without duplicating the metric-
        computation tree (which had subtle aligned-with-k_values guards that
        we don't want to reimplement).

        Args:
            data (np.ndarray): The (already scaled + reduced) data matrix.
            enabled_algos (list, optional): Algorithms to include; default
                pulls from ``self.node.config['enabled_algorithms']``.
            enabled_metrics (list, optional): Metrics to compute; default
                pulls from config.
            min_k (int, optional): Minimum K to test; default from config.
            max_k (int, optional): Maximum K to test; default from config.
            collect_som (bool): If True, allow SOM to populate
                ``self.som``. Bootstrap iterations pass False so they
                don't trample the main run's SOM state.
            progress_cb (Callable, optional): Called as ``progress_cb(frac)``
                with a 0-1 completion fraction over the algorithm × K grid, so
                callers can drive a fine-grained progress bar.

        Returns:
            dict: ``{algo: {'k_values': [...], 'silhouette_scores': [...], ...}}``
            keyed exactly like ``self.eval_results``.
        """
        cfg = self.node.config
        if enabled_algos is None:
            enabled_algos = cfg.get('enabled_algorithms',
                                    ['K-Means', 'Hierarchical', 'DBSCAN'])
        if enabled_metrics is None:
            enabled_metrics = cfg.get(
                'enabled_metrics', list(DEFAULT_METRICS))
        if min_k is None:
            min_k = cfg.get('min_clusters', 2)
        if max_k is None:
            max_k = cfg.get('max_clusters', 20)

        som_obj_backup = self.som
        som_labels_backup = self.som_labels

        total_steps = 0
        for algo in enabled_algos:
            total_steps += 1 if algo in DENSITY_BASED_ALGOS else (max_k - min_k + 1)
        total_steps = max(total_steps, 1)
        step = 0
        n_rows = len(data)
        metric_keys = [METRIC_REGISTRY[m]['key'] for m in enabled_metrics
                       if m in METRIC_REGISTRY]
        per_fit = sum(eta.predict('metric:' + k, n_rows) for k in metric_keys)
        step_w = {a: eta.predict(a, n_rows) + per_fit + 1e-3 for a in enabled_algos}
        total_w = sum(step_w[a] * (1 if a in DENSITY_BASED_ALGOS else (max_k - min_k + 1))
                      for a in enabled_algos) or 1.0
        done_w = 0.0

        results = {}
        for algo in enabled_algos:
            res = {mk: [] for _, mk in METRIC_KEYS.values()}
            res['k_values'] = []

            if algo in DENSITY_BASED_ALGOS:
                labels = self.run_algo(algo, min_k, data)
                if labels is not None:
                    valid = labels[labels >= 0]
                    n_clusters = len(np.unique(valid)) if len(valid) else 0
                    if n_clusters >= 2:
                        pending = {}
                        try:
                            for metric in enabled_metrics:
                                if metric not in METRIC_REGISTRY:
                                    continue
                                key = METRIC_REGISTRY[metric]['key']
                                pending[key] = self.timed_metric(key, data, labels)
                            res['k_values'].append(n_clusters)
                            for mk, sv in pending.items():
                                res[mk].append(sv)
                        except Exception:
                            _itk_log.exception("Handled exception in evaluate")
                step += 1
                done_w += step_w[algo]
                if progress_cb is not None:
                    progress_cb(done_w / total_w)
                results[algo] = res
                continue

            for k in range(min_k, max_k + 1):
                labels = self.run_algo(algo, k, data)
                if labels is None or len(np.unique(labels)) < 2:
                    step += 1
                    done_w += step_w[algo]
                    if progress_cb is not None:
                        progress_cb(done_w / total_w)
                    continue
                pending = {}
                try:
                    for metric in enabled_metrics:
                        if metric not in METRIC_REGISTRY:
                            continue
                        key = METRIC_REGISTRY[metric]['key']
                        pending[key] = self.timed_metric(key, data, labels)
                    if (algo == 'Gaussian Mixture'
                            and getattr(self, 'gmm', None) is not None):
                        pending['gmm_bic'] = float(self.gmm.bic(data))
                        pending['gmm_aic'] = float(self.gmm.aic(data))
                except Exception:
                    _itk_log.exception("Handled exception in evaluate")
                    step += 1
                    done_w += step_w[algo]
                    if progress_cb is not None:
                        progress_cb(done_w / total_w)
                    continue
                res['k_values'].append(k)
                for mk, sv in pending.items():
                    res.setdefault(mk, []).append(sv)
                step += 1
                done_w += step_w[algo]
                if progress_cb is not None:
                    progress_cb(done_w / total_w)
            results[algo] = res

        if not collect_som:
            self.som = som_obj_backup
            self.som_labels = som_labels_backup

        return results

    def evaluate_per_sample(self, data):
        """Run the evaluation sweep independently on each sample's particles.

        Multi-sample only. The prepared (scaled + reduced) matrix is sliced by
        the row-aligned sample labels in ``self.samples`` and the same
        algorithm × K × metric sweep is rerun on each subset, so every sample
        gets its OWN metric curves and its OWN per-metric optimal K.

        The feature set (element columns) is the one chosen on the pooled data
        in :meth:`prepare`; we deliberately do NOT re-filter columns per
        sample so the samples stay directly comparable on the same axes.

        Note: this validates each sample as if it were clustered on its own. The
        clustering the app actually performs is still pooled (all samples in a
        single fit — see :meth:`_run_clustering`); these per-sample scores are a
        verification view, not a redefinition of the clustering.

        Args:
            data (np.ndarray): The pooled, prepared data matrix.

        Returns:
            tuple(dict, dict):
                * ``per_sample_eval``  — ``{sample_name: eval_results_dict}``
                  keyed exactly like ``self.eval_results``.
                * ``per_sample_optk``  — ``{sample_name: {metric_label: k}}``.
        """
        per_sample_eval = {}
        per_sample_optk = {}
        if self.samples is None or data is None:
            return per_sample_eval, per_sample_optk

        samples = self.samples
        if len(samples) != len(data):
            return per_sample_eval, per_sample_optk

        seen = []
        for s in samples:
            if s not in seen:
                seen.append(s)

        cfg = self.node.config
        enabled_algos = [a for a in cfg.get(
            'enabled_algorithms', ['K-Means', 'Hierarchical', 'DBSCAN'])
            if a != 'SOM']
        if not enabled_algos:
            return per_sample_eval, per_sample_optk

        for sname in seen:
            mask = (samples == sname)
            sub = data[mask]
            if len(sub) < 3:
                per_sample_eval[sname] = {}
                per_sample_optk[sname] = {}
                continue
            ev = self.evaluate(sub, enabled_algos=enabled_algos,
                                     collect_som=False)
            per_sample_eval[sname] = ev
            per_sample_optk[sname] = self.pick_per_metric(ev)

        return per_sample_eval, per_sample_optk

    def pick_per_metric(self, eval_results):
        """Reduce an eval-results dict to ``{metric: K}`` using vote+tiebreak.

        Thin wrapper over :func:`vote_optimal_per_metric`, restricted to the
        metrics currently enabled in the node configuration. Each algorithm
        votes once per metric under that metric's registry selection rule
        (max / min / elbow) and ties are broken by the best mean score in the
        metric's ``direction``. Used both by the per-sample evaluation and by
        each bootstrap iteration so the bootstrap distribution is directly
        comparable to the user's active chip picks.

        Args:
            eval_results: Output of :meth:`evaluate`.

        Returns:
            dict: ``{metric: optimal_k}`` — empty if no metric could decide.
        """
        if not eval_results:
            return {}
        enabled = self.node.config.get('enabled_metrics', list(DEFAULT_METRICS))
        enabled = [m for m in enabled if m in METRIC_REGISTRY]
        picks, _ = vote_optimal_per_metric(eval_results, enabled,
                                           k_rule=self.k_rule())
        return picks

    def describe(self, results, elements):
        """Describe every cluster: its element statistics, composition and samples.

        Args:
            results (dict): ``{algorithm: {'labels': ...}}`` on ``matrix``.
            elements (list[str]): Elements to describe, in order.

        Returns:
            dict: ``{algorithm: {cluster id: description}}``.
        """
        data_key = DATA_KEY_MAP.get(self.node.config.get('data_type_display', 'Counts'), 'elements')
        particles = self.node.input_data.get('particle_data', [])
        if self.rows is not None:
            rows = np.asarray(self.rows, dtype=np.int64)
            particles = take_particles(particles, rows[rows < len(particles)])
        values = isotope_values(particles, data_key, elements)
        names = codes = None
        if self.samples is not None:
            names, codes = np.unique(self.samples, return_inverse=True)
        return {algo: describe_clusters(np.asarray(result['labels']), values, elements, names, codes)
                for algo, result in results.items()}
