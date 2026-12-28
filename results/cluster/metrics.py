"""The scores that tell how good a clustering is."""

from __future__ import annotations

import numpy as np
from sklearn.metrics import (
    calinski_harabasz_score,
    davies_bouldin_score,
    silhouette_score,
)


def _cluster_centroids(data, labels, valid_labels):
    """Compute per-cluster centroids as the arithmetic mean of member points.

    Centroid-based cluster validity indices (Xie-Beni, PBM, S_Dbw, …) are
    originally defined for prototype-based partitions such as K-Means or fuzzy
    c-means, where a centroid is intrinsic to the model. For density- and
    connectivity-based partitions (DBSCAN, HDBSCAN, Spectral, Agglomerative)
    no centroid exists by construction, so the conventional remedy adopted by
    cluster-validation toolboxes is to substitute the empirical mean of each
    cluster's members. This is the convention used in the CVIK toolbox
    (José-García & Gómez-Flores, *SoftwareX* 22, 2023, 101359) and in the
    relative-validity review of Vendramin, Campello & Hruschka
    (*Stat. Anal. Data Min.* 3(4), 2010, 209-235).

    Args:
        data (np.ndarray): Data matrix of shape ``(n_samples, n_features)``.
        labels (np.ndarray): Integer cluster label per row; negative labels
            denote noise and are ignored.
        valid_labels (np.ndarray): The unique non-negative labels to build
            centroids for, in the order the centroids are returned.

    Returns:
        np.ndarray: Centroid matrix of shape ``(n_clusters, n_features)`` in
            the same order as ``valid_labels``.
    """
    return np.array([data[labels == lab].mean(axis=0) for lab in valid_labels])


def _xie_beni_score(data, labels):
    """Xie-Beni cluster validity index (lower is better).

    The Xie-Beni index is the ratio of the global within-cluster compactness
    (the mean squared distance of points to their centroid) to the minimum
    squared separation between cluster centroids. Minimising it favours
    partitions that are simultaneously compact and well separated. It was
    originally proposed for fuzzy c-means and is widely used as a fitness
    function in metaheuristic-based automatic clustering.

    Reference:
        X. L. Xie and G. Beni, "A validity measure for fuzzy clustering,"
        *IEEE Trans. Pattern Anal. Mach. Intell.* 13(8), 1991, 841-847,
        doi:10.1109/34.85677.

    Args:
        data (np.ndarray): Data matrix of shape ``(n_samples, n_features)``.
        labels (np.ndarray): Integer cluster label per row; negative labels
            denote noise and are excluded from the computation.

    Returns:
        float: The Xie-Beni index, or ``inf`` when it is undefined (fewer than
            two clusters, or coincident centroids giving zero separation).
    """
    mask = labels >= 0
    data = data[mask]
    labels = labels[mask]
    uniq = np.unique(labels)
    if len(uniq) < 2:
        return float('inf')
    cents = _cluster_centroids(data, labels, uniq)
    wgss = 0.0
    for ci, lab in enumerate(uniq):
        diff = data[labels == lab] - cents[ci]
        wgss += np.sum(diff * diff)
    diffs = cents[:, None, :] - cents[None, :, :]
    sq = np.sum(diffs * diffs, axis=2)
    np.fill_diagonal(sq, np.inf)
    min_sep = np.min(sq)
    n = len(data)
    if not np.isfinite(min_sep) or min_sep <= 0 or n == 0:
        return float('inf')
    return float(wgss / (n * min_sep))


def _pbm_score(data, labels):
    """PBM (I-index) cluster validity index (higher is better).

    The PBM index, named after Pakhira, Bandyopadhyay and Maulik, combines
    three factors: the inverse of the number of clusters, the ratio of total
    dispersion (distance of all points to the global centroid) to the total
    within-cluster dispersion, and the maximum separation between any two
    cluster centroids. The product is squared. Larger values indicate a more
    compact and better-separated partition.

    Reference:
        M. K. Pakhira, S. Bandyopadhyay and U. Maulik, "Validity index for
        crisp and fuzzy clusters," *Pattern Recognit.* 37(3), 2004, 487-501,
        doi:10.1016/j.patcog.2003.06.005.

    Args:
        data (np.ndarray): Data matrix of shape ``(n_samples, n_features)``.
        labels (np.ndarray): Integer cluster label per row; negative labels
            denote noise and are excluded from the computation.

    Returns:
        float: The PBM index, or ``0.0`` when it is undefined (fewer than two
            clusters or zero within-cluster dispersion).
    """
    mask = labels >= 0
    data = data[mask]
    labels = labels[mask]
    uniq = np.unique(labels)
    k = len(uniq)
    if k < 2:
        return 0.0
    cents = _cluster_centroids(data, labels, uniq)
    global_cent = data.mean(axis=0)
    e_t = np.sum(np.sqrt(np.sum((data - global_cent) ** 2, axis=1)))
    e_w = 0.0
    for ci, lab in enumerate(uniq):
        member = data[labels == lab]
        e_w += np.sum(np.sqrt(np.sum((member - cents[ci]) ** 2, axis=1)))
    if e_w <= 0:
        return 0.0
    diffs = cents[:, None, :] - cents[None, :, :]
    dist = np.sqrt(np.sum(diffs * diffs, axis=2))
    d_b = np.max(dist)
    return float(((1.0 / k) * (e_t / e_w) * d_b) ** 2)


def _sdbw_score(data, labels):
    """S_Dbw cluster validity index (lower is better).

    The S_Dbw index sums two terms: *Scat*, the average normalised
    within-cluster variance (compactness), and *Dens_bw*, the inter-cluster
    density measured at the midpoints between cluster centroids relative to the
    densities at the centroids themselves (separation). Low values reward
    compact clusters separated by low-density regions. In the comprehensive
    review by Ikotun, Habyarimana & Ezugwu (*Heliyon* 11, 2025, e41953) S_Dbw
    was among the most stable indices across datasets.

    References:
        M. Halkidi and M. Vazirgiannis, "Clustering validity assessment:
        finding the optimal partitioning of a data set," *Proc. IEEE ICDM*,
        2001, 187-194, doi:10.1109/icdm.2001.989517.
        O. Arbelaitz et al., "An extensive comparative study of cluster
        validity indices," *Pattern Recognit.* 46(1), 2013, 243-256,
        doi:10.1016/j.patcog.2012.07.021.

    Args:
        data (np.ndarray): Data matrix of shape ``(n_samples, n_features)``.
        labels (np.ndarray): Integer cluster label per row; negative labels
            denote noise and are excluded from the computation.

    Returns:
        float: The S_Dbw index, or ``inf`` when it is undefined (fewer than two
            clusters or zero dataset variance).
    """
    mask = labels >= 0
    data = data[mask]
    labels = labels[mask]
    uniq = np.unique(labels)
    k = len(uniq)
    if k < 2:
        return float('inf')
    cents = _cluster_centroids(data, labels, uniq)
    var_data = np.var(data, axis=0)
    norm_var_data = np.sqrt(np.sum(var_data * var_data))
    if norm_var_data <= 0:
        return float('inf')
    cluster_var_norms = []
    for ci, lab in enumerate(uniq):
        member = data[labels == lab]
        cv = np.var(member, axis=0)
        cluster_var_norms.append(np.sqrt(np.sum(cv * cv)))
    cluster_var_norms = np.array(cluster_var_norms)
    scat = np.mean(cluster_var_norms) / norm_var_data
    stdev = np.sqrt(np.sum(cluster_var_norms)) / k

    def _density(points, center):
        d = np.sqrt(np.sum((points - center) ** 2, axis=1))
        return np.sum(d <= stdev)

    dens_terms = []
    for i in range(k):
        for j in range(k):
            if i == j:
                continue
            mid = (cents[i] + cents[j]) / 2.0
            member_i = data[labels == uniq[i]]
            member_j = data[labels == uniq[j]]
            pair = np.vstack([member_i, member_j])
            dens_mid = _density(pair, mid)
            dens_i = _density(member_i, cents[i])
            dens_j = _density(member_j, cents[j])
            denom = max(dens_i, dens_j)
            if denom > 0:
                dens_terms.append(dens_mid / denom)
    dens_bw = (np.sum(dens_terms) / (k * (k - 1))) if dens_terms else 0.0
    return float(scat + dens_bw)


def _dunn_sym_score(data, labels, max_points=2000, random_state=0):
    """Dunn-Symmetric (Sym-Dunn) cluster validity index (higher is better).

    This is a point-symmetry variant of the classical Dunn index. The Dunn
    index is the ratio of the minimum inter-cluster distance to the maximum
    intra-cluster diameter; maximising it rewards compact, well-separated
    clusters. The symmetric variant replaces the plain Euclidean intra-cluster
    spread with a symmetry-aware spread, improving detection of symmetric and
    arbitrarily shaped clusters. In the Ikotun, Habyarimana & Ezugwu review
    (*Heliyon* 11, 2025, e41953) the Dunn-Symmetric index gave the best
    performance on the majority of the evaluated datasets, at a higher
    computational cost.

    The computation is O(n^2) in the number of points, so for large particle
    sets the data is sub-sampled to ``max_points`` rows before evaluation; this
    keeps the index usable in interactive runs while preserving its ranking
    behaviour. This index is therefore excluded from bootstrap stability runs
    by default (see the metric registry ``bootstrap_safe`` flag).

    References:
        J. C. Dunn, "Well-separated clusters and optimal fuzzy partitions,"
        *J. Cybern.* 4(1), 1974, 95-104, doi:10.1080/01969727408546059.
        S. Bandyopadhyay and S. Saha, "A point symmetry-based clustering
        technique for automatic evolution of clusters," *IEEE Trans. Knowl.
        Data Eng.* 20(11), 2008, 1441-1457, doi:10.1109/TKDE.2008.79.

    Args:
        data (np.ndarray): Data matrix of shape ``(n_samples, n_features)``.
        labels (np.ndarray): Integer cluster label per row; negative labels
            denote noise and are excluded from the computation.
        max_points (int): Upper bound on the number of points used; larger
            inputs are randomly sub-sampled to this size for tractability.
        random_state (int): Seed for the sub-sampling RNG, for reproducibility.

    Returns:
        float: The Dunn-Symmetric index, or ``0.0`` when it is undefined
            (fewer than two clusters or a degenerate intra-cluster diameter).
    """
    mask = labels >= 0
    data = data[mask]
    labels = labels[mask]
    uniq = np.unique(labels)
    if len(uniq) < 2:
        return 0.0
    if len(data) > max_points:
        rng = np.random.default_rng(random_state)
        sel = rng.choice(len(data), size=max_points, replace=False)
        data = data[sel]
        labels = labels[sel]
        uniq = np.unique(labels)
        if len(uniq) < 2:
            return 0.0
    cents = _cluster_centroids(data, labels, uniq)
    max_diam = 0.0
    for ci, lab in enumerate(uniq):
        member = data[labels == lab]
        if len(member) < 2:
            continue
        refl = 2.0 * cents[ci] - member
        d_sym = np.sqrt(np.sum((member[:, None, :] - refl[None, :, :]) ** 2,
                               axis=2))
        diam = np.max(d_sym)
        max_diam = max(max_diam, diam)
    if max_diam <= 0:
        return 0.0
    min_sep = np.inf
    for i in range(len(uniq)):
        mi = data[labels == uniq[i]]
        for j in range(i + 1, len(uniq)):
            mj = data[labels == uniq[j]]
            d = np.sqrt(np.sum((mi[:, None, :] - mj[None, :, :]) ** 2, axis=2))
            sep = np.min(d)
            min_sep = min(min_sep, sep)
    if not np.isfinite(min_sep):
        return 0.0
    return float(min_sep / max_diam)


def _c_index_score(data, labels, max_points=2000, random_state=0):
    """C-index cluster validity index (lower is better, bounded in ``[0, 1]``).

    The C-index compares the sum of within-cluster pairwise distances ``S_w``
    against the best and worst values that sum could take for the same number of
    within-cluster pairs ``N_w``. Writing ``S_min`` for the sum of the ``N_w``
    smallest and ``S_max`` for the sum of the ``N_w`` largest pairwise distances
    over the whole data set, the index is ``(S_w - S_min) / (S_max - S_min)``. It
    is zero only when every within-cluster pair is among the globally closest
    pairs — a perfectly compact partition — and approaches one for the worst.
    Being normalised and bounded, it is directly comparable across cluster counts
    and was among the better-performing indices in the comprehensive comparison
    of Arbelaitz et al.

    The computation is O(n^2) in the number of points, so large particle sets are
    randomly sub-sampled to ``max_points`` before evaluation; this keeps the index
    usable interactively while preserving its ranking behaviour. It is therefore
    excluded from bootstrap stability runs by default (the registry
    ``bootstrap_safe`` flag is ``False``).

    References:
        L. J. Hubert and J. R. Levin, "A general statistical framework for
        assessing categorical clustering in free recall," *Psychol. Bull.* 83(6),
        1976, 1072-1080, doi:10.1037/0033-2909.83.6.1072.
        O. Arbelaitz et al., "An extensive comparative study of cluster validity
        indices," *Pattern Recognit.* 46(1), 2013, 243-256,
        doi:10.1016/j.patcog.2012.07.021.

    Args:
        data (np.ndarray): Data matrix of shape ``(n_samples, n_features)``.
        labels (np.ndarray): Integer cluster label per row; negative labels
            denote noise and are excluded from the computation.
        max_points (int): Upper bound on the number of points used; larger inputs
            are randomly sub-sampled to this size for tractability.
        random_state (int): Seed for the sub-sampling RNG, for reproducibility.

    Returns:
        float: The C-index, or ``1.0`` (the worst attainable value) when it is
            undefined — fewer than two clusters, no within-cluster pairs, or all
            pairwise distances equal.
    """
    from scipy.spatial.distance import pdist

    mask = labels >= 0
    data = data[mask]
    labels = labels[mask]
    uniq = np.unique(labels)
    if len(uniq) < 2:
        return 1.0
    if len(data) > max_points:
        rng = np.random.default_rng(random_state)
        sel = rng.choice(len(data), size=max_points, replace=False)
        data = data[sel]
        labels = labels[sel]
        uniq = np.unique(labels)
        if len(uniq) < 2:
            return 1.0
    all_d = pdist(data)
    if all_d.size == 0:
        return 1.0
    s_w = 0.0
    n_w = 0
    for lab in uniq:
        member = data[labels == lab]
        if len(member) < 2:
            continue
        dm = pdist(member)
        s_w += float(dm.sum())
        n_w += dm.size
    if n_w <= 0:
        return 1.0
    sorted_d = np.sort(all_d)
    s_min = float(sorted_d[:n_w].sum())
    s_max = float(sorted_d[-n_w:].sum())
    if s_max <= s_min:
        return 1.0
    return float((s_w - s_min) / (s_max - s_min))


CVI_FUNCS = {
    'silhouette_scores':         lambda d, l: float(silhouette_score(d, l)),
    'calinski_harabasz_scores':  lambda d, l: float(calinski_harabasz_score(d, l)),
    'davies_bouldin_scores':     lambda d, l: float(davies_bouldin_score(d, l)),
    'sdbw_scores':               lambda d, l: _sdbw_score(d, l),
    'xie_beni_scores':           lambda d, l: _xie_beni_score(d, l),
    'pbm_scores':                lambda d, l: _pbm_score(d, l),
    'dunn_sym_scores':           lambda d, l: _dunn_sym_score(d, l),
    'c_index_scores':            lambda d, l: _c_index_score(d, l),
}


METRIC_REGISTRY = {
    'Silhouette': {
        'display':        'Silhouette Score',
        'key':            'silhouette_scores',
        'direction':      'max',
        'rule':           'max',
        'bootstrap_safe': True,
        'color':          '#2563EB',
    },
    'Calinski-Harabasz': {
        'display':        'Calinski-Harabasz Index',
        'key':            'calinski_harabasz_scores',
        'direction':      'max',
        'rule':           'elbow',
        'bootstrap_safe': True,
        'color':          '#2563EB',
    },
    'Davies-Bouldin': {
        'display':        'Davies-Bouldin Index',
        'key':            'davies_bouldin_scores',
        'direction':      'min',
        'rule':           'min',
        'bootstrap_safe': True,
        'color':          '#2563EB',
    },
    'S_Dbw': {
        'display':        'S_Dbw Index',
        'key':            'sdbw_scores',
        'direction':      'min',
        'rule':           'min',
        'bootstrap_safe': True,
        'color':          '#2563EB',
    },
    'Xie-Beni': {
        'display':        'Xie-Beni Index',
        'key':            'xie_beni_scores',
        'direction':      'min',
        'rule':           'min',
        'bootstrap_safe': True,
        'color':          '#2563EB',
    },
    'PBM': {
        'display':        'PBM (I-index)',
        'key':            'pbm_scores',
        'direction':      'max',
        'rule':           'max',
        'bootstrap_safe': True,
        'color':          '#2563EB',
    },
    'Dunn-Sym': {
        'display':        'Dunn-Symmetric Index',
        'key':            'dunn_sym_scores',
        'direction':      'max',
        'rule':           'max',
        'bootstrap_safe': False,
        'color':          '#2563EB',
    },
    'C-index': {
        'display':        'C-index',
        'key':            'c_index_scores',
        'direction':      'min',
        'rule':           'min',
        'bootstrap_safe': False,
        'color':          '#2563EB',
    },
}


METRICS = list(METRIC_REGISTRY.keys())


METRIC_KEYS = {
    name: (spec['display'], spec['key'])
    for name, spec in METRIC_REGISTRY.items()
}


DEFAULT_METRICS = ['Silhouette', 'Calinski-Harabasz', 'Davies-Bouldin']


METRIC_COLORS = {name: spec['color'] for name, spec in METRIC_REGISTRY.items()}
