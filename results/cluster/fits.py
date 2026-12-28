"""One clustering at a time: the algorithms with their settings."""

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

from results.cluster.options import as_flag, normalize_metric
from results.cluster.params import (
    SOM_INIT_LINEAR,
    SOM_SIZE_AUTO,
    SOM_TRAIN_BATCH,
    SPECTRAL_AFFINITY_OPTIONS,
)
from results.cluster.som import SelfOrganizingMap, som_auto_shape
from utils.numba_guard import numba_serial

_itk_log = logging.getLogger('IsotopeTrack.results.cluster.fits')


class Fits:
    """Fits one clustering at a time and keeps what the fit leaves behind.

    Attributes:
        node: The clustering node; its ``config`` holds the settings.
        fitted (dict): The fitted scikit-learn model of each algorithm.
        gmm: The last Gaussian mixture, or None.
        som (SelfOrganizingMap): The last map, or None.
        som_labels (np.ndarray): Cluster of each neuron of that map, or None.
    """

    def __init__(self, node):
        """Start without a fit.

        Args:
            node: The clustering node.
        """
        self.node = node
        self.fitted = {}
        self.gmm = None
        self.som = None
        self.som_labels = None

    def keep_fit(self, name, est, data):
        """Fit ``est``, remembering it so other tabs need not refit.

        Args:
            name (str): Algorithm name, used as the cache key.
            est: An unfitted scikit-learn clusterer.
            data (np.ndarray): The prepared matrix.

        Returns:
            np.ndarray: Integer labels.
        """
        labels = est.fit_predict(data)
        try:
            self.fitted[name] = est
        except Exception:
            _itk_log.exception("Handled exception keeping the fitted estimator")
        return labels

    def fit_one(self, name, k, data):
        """Fit one algorithm on the prepared matrix and return its labels.

        The fitted estimator is kept on ``self.fitted`` so the ③
        Clusters tab can describe this fit — its reachability ordering, mixing
        weights or merge heights — without fitting a second time.

        Args:
            name (str): Algorithm name.
            k (int): Cluster count.
            data (np.ndarray): The prepared matrix.

        Returns:
            np.ndarray or None: Integer labels, or None when unavailable.
        """
        cfg = self.node.config
        try:
            if name == 'K-Means':
                return self.keep_fit(name, KMeans(
                    n_clusters=k,
                    random_state=42,
                    n_init=cfg.get('kmeans_n_init', 10),
                    max_iter=cfg.get('kmeans_max_iter', 300),
                    tol=cfg.get('kmeans_tol', 1e-4),
                    algorithm=cfg.get('kmeans_algorithm', 'lloyd'),
                ), data)

            elif name == 'Hierarchical':
                linkage = cfg.get('hier_linkage', 'ward')
                metric  = (normalize_metric(cfg.get('hier_metric', 'euclidean'))
                           if linkage != 'ward' else 'euclidean')
                return self.keep_fit(name, AgglomerativeClustering(
                    n_clusters=k,
                    linkage=linkage,
                    metric=metric,
                    compute_distances=True,
                ), data)

            elif name == 'Spectral':
                affinity = cfg.get('spectral_affinity', 'rbf')
                if affinity not in SPECTRAL_AFFINITY_OPTIONS:
                    affinity = 'rbf'
                kw = dict(n_clusters=k, random_state=42, affinity=affinity,
                          n_init=cfg.get('spectral_n_init', 10),
                          assign_labels=cfg.get('spectral_assign_labels', 'kmeans'))
                if affinity == 'nearest_neighbors':
                    kw['n_neighbors'] = cfg.get('spectral_n_neighbors', 10)
                elif affinity == 'rbf':
                    kw['gamma'] = cfg.get('spectral_gamma', 1.0)
                return self.keep_fit(name, SpectralClustering(**kw), data)

            elif name == 'MiniBatch K-Means':
                return self.keep_fit(name, MiniBatchKMeans(
                    n_clusters=k,
                    random_state=42,
                    n_init=cfg.get('mbkm_n_init', 3),
                    batch_size=cfg.get('mbkm_batch_size', 1024),
                    max_iter=cfg.get('mbkm_max_iter', 100),
                    max_no_improvement=cfg.get('mbkm_max_no_improvement', 10),
                    reassignment_ratio=cfg.get('mbkm_reassignment_ratio', 0.01),
                ), data)

            elif name == 'Birch':
                return self.keep_fit(name, Birch(
                    n_clusters=k,
                    threshold=cfg.get('birch_threshold', 0.5),
                    branching_factor=cfg.get('birch_branching_factor', 50),
                ), data)

            elif name == 'Gaussian Mixture':
                gm = GaussianMixture(
                    n_components=k,
                    covariance_type=cfg.get('gmm_covariance_type', 'full'),
                    random_state=42,
                    n_init=cfg.get('gmm_n_init', 1),
                    init_params=cfg.get('gmm_init_params', 'kmeans'),
                    tol=cfg.get('gmm_tol', 1e-3),
                    reg_covar=cfg.get('gmm_reg_covar', 1e-6),
                )
                labels = self.keep_fit(name, gm, data)
                self.gmm = gm
                return labels

            elif name == 'DBSCAN':
                return self.keep_fit(name, DBSCAN(
                    eps=cfg.get('dbscan_eps', 0.5),
                    min_samples=cfg.get('dbscan_min_samples', 5),
                    metric=normalize_metric(cfg.get('dbscan_metric', 'euclidean')),
                    algorithm=cfg.get('dbscan_algorithm', 'auto'),
                    leaf_size=cfg.get('dbscan_leaf_size', 30),
                ), data)

            elif name == 'Mean Shift':
                bw_kw = {}
                if not cfg.get('meanshift_auto_bw', True):
                    bw_kw['bandwidth'] = cfg.get('meanshift_bandwidth', 1.0)
                return self.keep_fit(name, MeanShift(
                    min_bin_freq=cfg.get('meanshift_min_bin_freq', 1),
                    max_iter=cfg.get('meanshift_max_iter', 300),
                    cluster_all=as_flag(cfg.get('meanshift_cluster_all'), True),
                    **bw_kw,
                ), data)

            elif name == 'OPTICS':
                max_eps = float(cfg.get('optics_max_eps', 0.0) or 0.0)
                min_size = int(cfg.get('optics_min_cluster_size', 0) or 0)
                kw = dict(
                    min_samples=cfg.get('optics_min_samples', 5),
                    metric=normalize_metric(cfg.get('optics_metric', 'euclidean')),
                    cluster_method=cfg.get('optics_cluster_method', 'xi'),
                    max_eps=max_eps if max_eps > 0 else np.inf,
                    predecessor_correction=as_flag(
                        cfg.get('optics_predecessor_correction'), True),
                )
                if kw['cluster_method'] == 'xi':
                    kw['xi'] = cfg.get('optics_xi', 0.05)
                if min_size > 0:
                    kw['min_cluster_size'] = min(min_size, len(data))
                return self.keep_fit(name, OPTICS(**kw), data)

            elif name == 'HDBSCAN':
                max_size = int(cfg.get('hdbscan_max_cluster_size', 0) or 0)
                with numba_serial("HDBSCAN (cluster)"):
                    return self.keep_fit(name, HDBSCAN(
                        min_cluster_size=cfg.get('hdbscan_min_cluster_size', 5),
                        min_samples=cfg.get('hdbscan_min_samples', 5),
                        metric=normalize_metric(
                            cfg.get('hdbscan_metric', 'euclidean')),
                        cluster_selection_method=cfg.get(
                            'hdbscan_cluster_selection_method', 'eom'),
                        cluster_selection_epsilon=cfg.get(
                            'hdbscan_cluster_selection_epsilon', 0.0),
                        alpha=cfg.get('hdbscan_alpha', 1.0),
                        max_cluster_size=(max_size if max_size > 0 else None),
                        allow_single_cluster=as_flag(
                            cfg.get('hdbscan_allow_single_cluster'), False),
                    ), data)

            elif name == 'SOM':
                return self.run_som(k, data, cfg)

        except Exception as e:
            _itk_log.exception("Handled exception in run_algo")
            _itk_log.error(f"Clustering failed for {name}: {e}")
        return None

    def run_som(self, k, data, cfg, progress_cb=None):
        """Train a SOM and cluster the resulting neuron weight vectors.

        Two-stage pipeline:
          1. Train a (rows × cols) self-organising map on the input data.
          2. Cluster the neuron weight vectors into K groups using
             ``som_final_algo``. Each input is then labelled by the cluster of
             its BMU (best matching unit).

        Args:
            k (int): Number of final clusters.
            data (np.ndarray): Preprocessed data matrix.
            cfg (dict): Configuration dictionary.
            progress_cb (callable or None): Optional live-convergence callback
                forwarded to :meth:`SelfOrganizingMap.fit`; receives
                ``(current_iter, total_iter, weights_copy)``.

        Returns:
            np.ndarray or None: Cluster label per data point.

        Notes:
            * The fitted SOM is stashed on ``self.som`` and the per-neuron
              cluster labels on ``self.som_labels`` so the SOM tab can
              re-render U-matrix / hit-count / cluster maps without retraining.
            * The input data is cached on the SOM as ``som._fit_X`` so
              hit-count and quantisation-error queries don't need it re-passed.
        """
        if str(cfg.get('som_size', SOM_SIZE_AUTO)).startswith('Auto'):
            rows, cols = som_auto_shape(data)
        else:
            rows = cfg.get('som_rows', 10)
            cols = cfg.get('som_cols', 10)
        init = cfg.get('som_init', SOM_INIT_LINEAR)
        training = cfg.get('som_training', SOM_TRAIN_BATCH)
        rounds = cfg.get('som_rounds', 20)
        sigma = cfg.get('som_sigma', 1.0)
        lr = cfg.get('som_lr', 0.5)
        n_iter = cfg.get('som_n_iter', 2000)
        final_algo = cfg.get('som_final_algo', 'Hierarchical (Ward)')

        som = SelfOrganizingMap(rows, cols, data.shape[1], sigma=sigma, lr=lr, n_iter=n_iter,
                   init=init, training=training, rounds=rounds)
        snap_every = max(n_iter // 40, 1) if progress_cb is not None else 0
        som.fit(data, progress_cb=progress_cb, snapshot_every=snap_every)
        som._fit_X = data
        som.quality = som.map_quality(data)
        weights = som.get_weights()
        bmu_labels = som.predict(data)

        n_neurons = len(weights)
        k_eff = min(k, n_neurons)
        neuron_w = np.asarray(weights, dtype=np.float64)


        def _cluster_neurons(algo):
            """Run ``algo`` on the neuron weight vectors, return labels.

            Reasonable defaults are used for hyperparams since the user only
            picks the algorithm name in this UI; the neuron count is tiny
            (≤900 typically) so quality matters more than speed. The weights
            are clustered in float64 even though the map trains in float32,
            so the neuron geometry is not degraded by the map's own precision.
            """
            if algo == 'Hierarchical (Ward)':
                return AgglomerativeClustering(
                    n_clusters=k_eff, linkage='ward', metric='euclidean',
                ).fit_predict(neuron_w)
            if algo == 'Hierarchical (Average)':
                return AgglomerativeClustering(
                    n_clusters=k_eff, linkage='average', metric='euclidean',
                ).fit_predict(neuron_w)
            if algo == 'Hierarchical (Complete)':
                return AgglomerativeClustering(
                    n_clusters=k_eff, linkage='complete', metric='euclidean',
                ).fit_predict(neuron_w)
            if algo == 'Hierarchical (Single)':
                return AgglomerativeClustering(
                    n_clusters=k_eff, linkage='single', metric='euclidean',
                ).fit_predict(neuron_w)
            if algo == 'K-Means':
                return KMeans(
                    n_clusters=k_eff, random_state=42, n_init=10,
                ).fit_predict(neuron_w)
            if algo == 'MiniBatch K-Means':
                return MiniBatchKMeans(
                    n_clusters=k_eff, random_state=42, n_init=10,
                    batch_size=min(1024, max(k_eff, n_neurons)),
                ).fit_predict(neuron_w)
            if algo == 'Spectral':
                nn = min(10, max(2, n_neurons - 1))
                return SpectralClustering(
                    n_clusters=k_eff, affinity='nearest_neighbors',
                    n_neighbors=nn, random_state=42,
                    assign_labels='kmeans',
                ).fit_predict(neuron_w)
            _itk_log.warning(
                "Unknown SOM final algorithm %r; using Hierarchical (Ward)",
                algo)
            return AgglomerativeClustering(
                n_clusters=k_eff, linkage='ward', metric='euclidean',
            ).fit_predict(neuron_w)

        try:
            neuron_cluster_labels = _cluster_neurons(final_algo)
        except Exception:
            _itk_log.warning(
                "SOM neuron clustering with %s failed; falling back to K-Means",
                final_algo, exc_info=True)
            neuron_cluster_labels = KMeans(
                n_clusters=k_eff, random_state=42, n_init=5,
            ).fit_predict(neuron_w)

        self.som = som
        self.som_labels = neuron_cluster_labels
        return neuron_cluster_labels[bmu_labels]
