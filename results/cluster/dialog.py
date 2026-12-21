"""Clustering analysis dialog — algorithms, validity indices and result figures.

Defines :class:`ClusteringDisplayDialog`, the workflow-node dialog that runs the
clustering pipeline (scaling, dimensionality reduction, one of the algorithms in
:data:`ALGORITHMS`, then internal validity scoring), and
:class:`ClusteringPlotNode`, the canvas node that owns its configuration and
opens the dialog.

Matplotlib backend
------------------
The canvas is imported from ``backend_qtagg``, never ``backend_qt5agg``.
Importing the latter sets matplotlib's global ``_QT_FORCE_QT5_BINDING`` flag,
which tells matplotlib to bind PyQt5 or PySide2 rather than the PySide6 this
application runs on. Whether that matters depends on which module imports a Qt
backend first, so the failure is load-order dependent and intermittent — and
two Qt bindings live in one process is a native crash, not a catchable
exception. Every other plotting module in this package uses ``backend_qtagg``;
keep this one consistent with them.
"""

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QComboBox,
    QSpinBox, QDoubleSpinBox, QCheckBox, QGroupBox, QPushButton,
    QFrame, QScrollArea, QWidget, QMenu, QTabWidget,
    QDialogButtonBox, QMessageBox, QProgressBar, QStackedWidget,
    QSlider, QSizePolicy, QToolButton,
)
from PySide6.QtCore import Qt, Signal, QObject, QThread, QTimer
from PySide6.QtGui import QCursor, QColor
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
import matplotlib.ticker as mticker
import numpy as np
import math
import threading
import time
import warnings
from utils.unit import units
from widget.unit_combo import UnitComboBox
import logging
_itk_log = logging.getLogger("IsotopeTrack.results.cluster.dialog")
warnings.filterwarnings('ignore')

from sklearn.cluster import (
    KMeans, DBSCAN, AgglomerativeClustering, SpectralClustering,
    MeanShift, OPTICS, MiniBatchKMeans, Birch,
)
from sklearn.mixture import GaussianMixture
from sklearn.decomposition import PCA
from sklearn.manifold import TSNE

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
from sklearn.metrics import (
    silhouette_score, calinski_harabasz_score, davies_bouldin_score,
)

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

from scipy.cluster.hierarchy import (
    linkage as scipy_linkage,
    fcluster as scipy_fcluster,
)

from results.shared_plot_utils import copy_figure_to_clipboard
from results.shared_plot_utils import (
    DEFAULT_SAMPLE_COLORS, get_font_config,
    make_font_properties, FontSettingsGroup,
    download_matplotlib_figure, format_element_label,
    Renderer,
    per_ml_active,
    per_ml_factor, conc_meta_available,
    format_per_ml, release_window)
from results.isotope_values import IsotopeValues
from results.utils_sort import (
    sort_elements_by_mass,
)
from results.results_heatmap import draw_combinations_heatmap
from results.compositional import (
    _apply_clr, _apply_ilr, _apply_robust_zscore,
)


class _SafeFigureCanvas(FigureCanvas):
    """FigureCanvas subclass that tolerates being shown before it has a window.

    ``FigureCanvasQT.showEvent`` does ``self.window().windowHandle()`` and then
    installs an event filter on the result to track device-pixel-ratio changes.
    When the canvas is shown while its top-level widget does not yet have a
    native window — which happens for canvases built inside a tab page or a
    not-yet-mapped dialog — ``windowHandle()`` returns ``None`` and the
    attribute access raises ``AttributeError``.

    Swallowing it keeps the dialog alive, but the event filter is then never
    installed, so the canvas will not follow a move to a screen with a
    different pixel ratio. Rather than lose that permanently, remember that
    the setup was skipped and retry on the next show, by which point the
    native window normally exists.
    """

    def showEvent(self, event):
        try:
            super().showEvent(event)
            self._itk_pixel_ratio_pending = False
        except AttributeError:
            self._itk_pixel_ratio_pending = True
            _itk_log.debug(
                "matplotlib showEvent: window().windowHandle() was None "
                "(canvas shown before its top-level window was native); "
                "pixel-ratio tracking deferred to the next show")

    def resizeEvent(self, event):
        try:
            super().resizeEvent(event)
        except AttributeError:
            _itk_log.debug("Suppressed benign matplotlib/PySide6 resizeEvent AttributeError")


ALGORITHMS = [
    'K-Means', 'Hierarchical', 'DBSCAN', 'HDBSCAN', 'Spectral', 'SOM',
    'MiniBatch K-Means', 'Mean Shift', 'Birch', 'OPTICS', 'Gaussian Mixture',
]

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


K_RULE_USUAL = "Each metric's usual rule"
K_RULE_ELBOW = 'Elbow on every metric'
K_RULE_OPTIONS = [K_RULE_USUAL, K_RULE_ELBOW]
"""How each metric picks its K from a score curve.

``K_RULE_USUAL`` follows the metric registry: the highest score for
higher-is-better indices, the lowest for lower-is-better ones, and the elbow
for Calinski-Harabasz. ``K_RULE_ELBOW`` takes the elbow (Kneedle) of every
curve: the K after which more clusters stop improving the score much. On the
Combo_mass benchmark sweeps the usual rule found the true K more often overall,
while the elbow did better with five or more true groups and cannot pick the
first or last K tried.
"""


def _kneedle_k(k_vals, scores):
    """Kneedle: the K at the elbow of a score curve.

    Both axes are scaled to [0, 1] and the K furthest from the straight line
    joining the first and last points is returned. Flipping the curve upside
    down gives the same K, so it serves higher- and lower-is-better scores
    alike. A flat curve returns the first K.

    Args:
        k_vals (list[int]): K values, ascending.
        scores (list[float]): Score at each K.

    Returns:
        int: The elbow K.
    """
    k = np.array(k_vals, dtype=float)
    v = np.array(scores, dtype=float)
    if len(k) < 3:
        return k_vals[0]
    k_n = (k - k.min()) / max(k.max() - k.min(), 1e-10)
    v_n = (v - v.min()) / max(v.max() - v.min(), 1e-10)
    p1, p2 = np.array([k_n[0], v_n[0]]), np.array([k_n[-1], v_n[-1]])
    d = p2 - p1
    dists = np.abs(
        d[1] * k_n - d[0] * v_n + p2[0] * p1[1] - p2[1] * p1[0]
    ) / (np.linalg.norm(d) + 1e-10)
    return k_vals[int(np.argmax(dists))]


def _metric_rule(metric, k_rule=K_RULE_USUAL):
    """Return the rule a metric picks its K by: ``'max'``, ``'min'`` or ``'elbow'``.

    Args:
        metric (str): Metric name from :data:`METRIC_REGISTRY`.
        k_rule (str): One of :data:`K_RULE_OPTIONS`.

    Returns:
        str: The rule.
    """
    if k_rule == K_RULE_ELBOW:
        return 'elbow'
    return METRIC_REGISTRY[metric]['rule']


def _rule_words(metric, k_rule=K_RULE_USUAL):
    """Return how a metric's pick is described to the user.

    Args:
        metric (str): Metric name.
        k_rule (str): One of :data:`K_RULE_OPTIONS`.

    Returns:
        str: ``'highest'``, ``'lowest'`` or ``'elbow'``.
    """
    return {'max': 'highest', 'min': 'lowest'}.get(_metric_rule(metric, k_rule), 'elbow')


def _metric_pick_k(k_vals, scores, metric, elbow_fn=None, k_rule=K_RULE_USUAL):
    """Return the K one algorithm's curve picks for one metric.

    Args:
        k_vals (list[int]): K values, ascending.
        scores (list[float]): The metric at each K.
        metric (str): Metric name from :data:`METRIC_REGISTRY`.
        elbow_fn (callable or None): ``(k_vals, scores) -> int``; defaults to
            :func:`_kneedle_k`.
        k_rule (str): One of :data:`K_RULE_OPTIONS`.

    Returns:
        int: The picked K.
    """
    elbow_fn = elbow_fn or _kneedle_k
    rule = _metric_rule(metric, k_rule)
    direction = METRIC_REGISTRY[metric]['direction']
    if rule == 'elbow' and len(scores) >= 3:
        return int(elbow_fn(k_vals, scores))
    if rule == 'min' or (rule == 'elbow' and direction == 'min'):
        return int(k_vals[int(np.argmin(scores))])
    return int(k_vals[int(np.argmax(scores))])


def _vote_optimal_per_metric(eval_results, elbow_fn, enabled_metrics=None,
                             k_rule=K_RULE_USUAL):
    """Select an optimal K per metric by voting across algorithms.

    Generic replacement for the previously hard-coded three-metric blocks. For
    each enabled metric every algorithm casts one vote for the K it prefers
    under that metric's selection rule:

      * ``rule == 'max'``   → the K with the largest score (e.g. Silhouette,
        PBM, Dunn-Symmetric).
      * ``rule == 'min'``   → the K with the smallest score (e.g.
        Davies-Bouldin, Xie-Beni, S_Dbw).
      * ``rule == 'elbow'`` → the knee of the score curve via ``elbow_fn``
        (e.g. Calinski-Harabasz, which tends to rise monotonically with K);
        falls back to the ``direction`` extremum when fewer than three K values
        are available.

    Ties on votes are broken by the best mean score across algorithms at the
    tied K's, where "best" follows the metric ``direction``. This mirrors the
    consensus-plus-tiebreak procedure recommended for selecting cluster
    validity indices in Ikotun, Habyarimana & Ezugwu (*Heliyon* 11, 2025,
    e41953).

    Args:
        eval_results (dict): ``{algo: {'k_values': [...], '<key>': [...], ...}}``.
        elbow_fn (Callable): Function ``(k_values, scores) -> int`` returning
            the elbow/knee K for monotonic-rising metrics.
        enabled_metrics (list|None): Metric names to consider; defaults to all
            metrics present in the registry.
        k_rule (str): One of :data:`K_RULE_OPTIONS`; with ``K_RULE_ELBOW``
            every metric uses the elbow instead of its registry rule.

    Returns:
        tuple:
            * ``dict`` ``{metric: optimal_k}`` for every metric that could
              decide a K.
            * ``dict`` ``{metric: {k: [scores...]}}`` of the per-K score lists,
              kept so callers can reuse them for the best-algorithm lookup.
    """
    if enabled_metrics is None:
        enabled_metrics = list(METRIC_REGISTRY.keys())

    votes = {m: {} for m in enabled_metrics}
    scores_at_k = {m: {} for m in enabled_metrics}

    for algo, res in eval_results.items():
        k_vals = res.get('k_values', [])
        if not k_vals:
            continue
        for metric in enabled_metrics:
            spec = METRIC_REGISTRY[metric]
            scores = res.get(spec['key'], [])
            if not scores or len(scores) != len(k_vals):
                continue
            best = _metric_pick_k(k_vals, scores, metric, elbow_fn, k_rule)
            votes[metric][best] = votes[metric].get(best, 0) + 1
            for k, s in zip(k_vals, scores):
                scores_at_k[metric].setdefault(k, []).append(s)

    out = {}
    for metric in enabled_metrics:
        mv = votes[metric]
        if not mv:
            continue
        max_v = max(mv.values())
        tied = [k for k, v in mv.items() if v == max_v]
        if len(tied) == 1:
            out[metric] = int(tied[0])
            continue
        sk = scores_at_k[metric]
        if METRIC_REGISTRY[metric]['direction'] == 'min':
            out[metric] = int(min(
                tied, key=lambda k: np.mean(sk.get(k, [np.inf]))))
        else:
            out[metric] = int(max(
                tied, key=lambda k: np.mean(sk.get(k, [-np.inf]))))
    return out, scores_at_k


DENSITY_BASED_ALGOS = {'DBSCAN', 'HDBSCAN', 'OPTICS', 'Mean Shift'}


DEFAULT_K_RANGE = list(range(2, 16))





PROGRESS_RESOLUTION = 1000

from results.cluster.params import (
    METRIC_ALIASES, METRIC_OPTIONS, ON_OFF, SOM_FINAL_ALGO_OPTIONS,
    SOM_INIT_LINEAR, SOM_INIT_OPTIONS, SOM_INIT_RANDOM, SOM_LEGACY,
    SOM_MAX_SIDE, SOM_SIGMA_MAX, SOM_SIZE_AUTO, SOM_SIZE_OPTIONS,
    SOM_TRAIN_BATCH, SOM_TRAIN_OPTIONS, SOM_TRAIN_SEQUENTIAL, som_batch_sigma,
    SPECTRAL_AFFINITY_OPTIONS,
)


def normalize_metric(name, default='euclidean'):
    """Resolve a stored metric name to one :data:`METRIC_OPTIONS` still offers.

    ``l1`` and ``l2`` were dropped from the pickers as exact duplicates of
    ``manhattan`` and ``euclidean``; a project saved with either must keep
    clustering the way it always did rather than silently reverting to the
    first entry in the list.

    Args:
        name: Metric name from a saved configuration.
        default (str): Fallback for an unknown name.

    Returns:
        str: A metric present in :data:`METRIC_OPTIONS`.
    """
    text = str(name or '').strip().lower()
    text = METRIC_ALIASES.get(text, text)
    return text if text in METRIC_OPTIONS else default


def effective_metric(name, params):
    """Return the distance metric a configuration will really be fitted with.

    The metric a user picks is not always the metric that runs: Ward linkage is
    defined only for the Euclidean case, so scikit-learn ignores any other
    choice there. Reporting the effective metric keeps callers honest about
    what is actually about to be computed.

    Args:
        name (str): Algorithm display name.
        params (dict): Parameter values for one fit, keyed the way the
            algorithm names them.

    Returns:
        str: Lower-case metric name, or ``''`` when the algorithm takes none.
    """
    metric = str(params.get('metric', '') or '').lower()
    if name == 'Hierarchical' and params.get('linkage', 'ward') == 'ward':
        return 'euclidean'
    return metric


def as_flag(value, default):
    """Resolve a boolean estimator flag from a configuration value.

    The Settings panel stores real booleans while the sweep grid carries the
    strings in :data:`ON_OFF`, and applying a swept pipeline writes the latter
    straight into ``node.config``. Both forms therefore reach the estimators
    and both must mean the same thing.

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


SCALING_OPTIONS = ['CLR', 'ILR', 'Robust Z-score', 'None']
DIM_REDUCTION_OPTIONS = ['None', 'PCA', 't-SNE'] + (['UMAP'] if _UMAP_OK else [])

DATA_TYPE_OPTIONS = [
    'Counts', 'Element Mass (fg)', 'Particle Mass (fg)',
    'Element Moles (fmol)', 'Particle Moles (fmol)',
    'Element Diameter (nm)', 'Particle Diameter (nm)',
    'Element Mass %', 'Particle Mass %',
    'Element Mole %', 'Particle Mole %',
]

DATA_KEY_MAP = {
    'Counts': 'elements',
    'Element Mass (fg)': 'element_mass_fg',
    'Particle Mass (fg)': 'particle_mass_fg',
    'Element Moles (fmol)': 'element_moles_fmol',
    'Particle Moles (fmol)': 'particle_moles_fmol',
    'Element Diameter (nm)': 'element_diameter_nm',
    'Particle Diameter (nm)': 'particle_diameter_nm',
    'Element Mass %': 'element_mass_fg',
    'Particle Mass %': 'particle_mass_fg',
    'Element Mole %': 'element_moles_fmol',
    'Particle Mole %': 'particle_moles_fmol',
}

try:
    from results.cluster.prep import (
        EMBED_DIMS, reduction_components, apply_reduction, dr_defaults,
        dr_params_str, non_default_dr_params, DR_PARAM_SPECS, KEEP_ALL,
    )
except ImportError:
    from .prep import (
        EMBED_DIMS, reduction_components, apply_reduction, dr_defaults,
        dr_params_str, non_default_dr_params, DR_PARAM_SPECS, KEEP_ALL,
    )

from results.cluster.output import reduction_info, tree_info
from results.cluster import safe_switch
from results.cluster import eta
from results.cluster import helper as fit_helper

_StopRequested = fit_helper.StopRequested

try:
    from tools.theme import theme as _app_theme
except Exception: 
    _itk_log.exception("Handled exception in <module>")
    try:
        from tools.theme import theme as _app_theme
    except Exception:
        _itk_log.exception("Handled exception in <module>")
        _app_theme = None


def _palette_to_plot(pal):
    """Map an app ``Palette`` (or None) to the plot/theme keys used here.

    Centralises the translation between the application's rich palette and the
    small set of roles the matplotlib draw functions and local widget styles
    need, so the rest of this module never touches ``Palette`` field names
    directly.

    Args:
        pal: An app ``theme.Palette`` instance, or None to fall back to a
            sensible light default.

    Returns:
        dict: Plot/widget theme keys (bg, surface, border, text, accent, …).
    """
    if pal is None:
        return {
            'bg': '#FFFFFF', 'surface': '#F8FAFC', 'surface_alt': '#F1F5F9',
            'border': '#E2E8F0', 'border_str': '#CBD5E1',
            'text': '#1E293B', 'text_muted': '#64748B',
            'plot_bg': '#FFFFFF', 'plot_face': '#FAFAFA', 'grid': '#CBD5E1',
            'disabled': '#CBD5E1', 'accent': '#2563EB',
            'success': '#16A34A', 'warning': '#D97706', 'danger': '#DC2626',
            'dark': False,
        }
    dark = (getattr(pal, 'name', 'light') == 'dark')
    return {
        'bg':          pal.bg_secondary,
        'surface':     pal.bg_primary,
        'surface_alt': pal.bg_tertiary,
        'border':      pal.border_subtle,
        'border_str':  pal.border,
        'text':        pal.text_primary,
        'text_muted':  pal.text_muted,
        'plot_bg':     pal.plot_bg,
        'plot_face':   pal.bg_tertiary,
        'grid':        pal.border,
        'disabled':    pal.disabled,
        'accent':      pal.accent,
        'success':     pal.success,
        'warning':     pal.warning,
        'danger':      pal.danger,
        'dark':        dark,
    }


def _current_plot_palette():
    """Return the active plot/theme dict from the app ThemeManager.

    Returns:
        dict: Result of :func:`_palette_to_plot` for the current app palette,
            or the light fallback when the theme manager is unavailable.
    """
    if _app_theme is not None:
        try:
            return _palette_to_plot(_app_theme.palette)
        except Exception:
            _itk_log.exception("Handled exception in _current_plot_palette")
    return _palette_to_plot(None)

ALGO_LINE_STYLES = {
    'K-Means':           dict(color='#2563EB', ls='-',  marker='o'),
    'Hierarchical':      dict(color='#DC2626', ls='-',  marker='s'),
    'DBSCAN':            dict(color='#16A34A', ls='--', marker='^'),
    'HDBSCAN':           dict(color='#7C3AED', ls='--', marker='v'),
    'Spectral':          dict(color='#D97706', ls='-',  marker='D'),
    'SOM':               dict(color='#0891B2', ls='-',  marker='P'),
    'MiniBatch K-Means': dict(color='#4F46E5', ls='--', marker='p'),
    'Birch':             dict(color='#DB2777', ls='-',  marker='H'),
    'Mean Shift':        dict(color='#65A30D', ls='--', marker='X'),
    'OPTICS':            dict(color='#EA580C', ls='--', marker='*'),
    'Gaussian Mixture':  dict(color='#9333EA', ls='-',  marker='8'),
}


def _filter_rare_particle_types(matrix, sample_labels, original_indices, min_count):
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
    from collections import Counter
    type_signatures = [frozenset(np.where(row > 0)[0]) for row in matrix]
    type_counts = Counter(type_signatures)
    keep = np.array([type_counts[sig] >= min_count for sig in type_signatures])
    return matrix[keep], sample_labels[keep], original_indices[keep]


def _principal_axes(X):
    """Return the mean and the first two principal axes of ``X``.

    Args:
        X (np.ndarray): Data matrix (n_samples, n_features).

    Returns:
        tuple: ``(mean, variances, axes)`` where ``variances`` holds the two
            largest eigenvalues of the covariance matrix (zero when the data
            has fewer directions) and ``axes`` is a (2, n_features) array of
            the matching unit eigenvectors, each signed so its largest
            component is positive and the result is the same on every machine.
    """
    X = np.asarray(X, dtype=np.float64)
    n, d = X.shape
    mean = X.mean(axis=0) if n else np.zeros(d)
    variances = np.zeros(2)
    axes = np.zeros((2, d))
    if n < 2 or d < 1:
        return mean, variances, axes
    cov = np.atleast_2d(np.cov(X, rowvar=False))
    vals, vecs = np.linalg.eigh(cov)
    order = np.argsort(vals)[::-1][:2]
    for i, j in enumerate(order):
        v = vecs[:, j]
        if v[np.argmax(np.abs(v))] < 0:
            v = -v
        variances[i] = max(float(vals[j]), 0.0)
        axes[i] = v
    return mean, variances, axes


def som_auto_shape(X):
    """Choose a map's rows and columns from the data (SOM Toolbox rule).

    The map gets about 5·√n neurons for n particles, and its sides are in the
    ratio of the spread along the first two principal components, so the long
    side follows the direction the particles vary most. Each side is kept
    between 3 and :data:`SOM_MAX_SIDE`.

    Args:
        X (np.ndarray): Data matrix (n_samples, n_features).

    Returns:
        tuple[int, int]: ``(rows, cols)`` with ``rows >= cols``.
    """
    n = len(X)
    units = 5.0 * np.sqrt(max(n, 1))
    _, variances, _ = _principal_axes(X)
    ratio = 1.0
    if variances[1] > 0:
        ratio = float(np.sqrt(variances[0] / variances[1]))
    cols = int(round(np.sqrt(units / ratio)))
    cols = min(max(cols, 3), SOM_MAX_SIDE)
    rows = int(round(units / cols))
    rows = min(max(rows, 3), SOM_MAX_SIDE)
    return max(rows, cols), min(rows, cols)


class _SOM:
    def __init__(self, rows, cols, n_features, sigma=1.0, lr=0.5, n_iter=2000,
                 random_state=42, init=SOM_INIT_RANDOM,
                 training=SOM_TRAIN_SEQUENTIAL, rounds=20):
        rng = np.random.RandomState(random_state)
        self.weights = rng.randn(rows * cols, n_features).astype(np.float32)
        self.rows = rows
        self.cols = cols
        self.sigma = sigma
        self.lr = lr
        self.n_iter = n_iter
        self.init = init
        self.training = training
        self.rounds = max(int(rounds), 1)
        ri, ci = np.meshgrid(np.arange(rows), np.arange(cols), indexing='ij')
        self._coords = np.column_stack([ri.ravel(), ci.ravel()]).astype(np.float32)

    def fit(self, X, progress_cb=None, snapshot_every=0):
        """Train the SOM, optionally reporting live convergence snapshots.

        Args:
            X (np.ndarray): Training data (n_samples, n_features).
            progress_cb (callable or None): Optional callback invoked as
                ``progress_cb(t, n_iter, weights_copy)`` every
                ``snapshot_every`` iterations (and once at the end), where
                ``t`` is the current iteration index and ``weights_copy`` is a
                detached copy of the neuron weights for safe cross-thread use.
            snapshot_every (int): Emit a snapshot every this many iterations.
                ``0`` disables snapshots (callback still fires once at the end).

        Returns:
            _SOM: self.
        """
        X = np.asarray(X, dtype=np.float32)
        if str(self.init).startswith('Linear'):
            self.weights = self.linear_weights(X)
        if str(self.training).startswith('Batch'):
            return self._fit_batch(X, progress_cb)
        n = len(X)
        rng = np.random.RandomState(42)
        idx_seq = rng.randint(0, n, self.n_iter)
        for t, idx in enumerate(idx_seq):
            frac = t / max(self.n_iter - 1, 1)
            lr_t = self.lr * np.exp(-frac * 4)
            sig_t = max(self.sigma * np.exp(-frac * 3), 0.3)
            x = X[idx]
            diff = self.weights - x
            bmu = int(np.argmin(np.sum(diff ** 2, axis=1)))
            gd2 = np.sum((self._coords - self._coords[bmu]) ** 2, axis=1)
            h = np.exp(-gd2 / (2 * sig_t ** 2))
            self.weights += lr_t * h[:, None] * (-diff)
            if (progress_cb is not None and snapshot_every > 0
                    and t > 0 and t % snapshot_every == 0):
                progress_cb(t, self.n_iter, self.weights.copy())
        if progress_cb is not None:
            progress_cb(self.n_iter, self.n_iter, self.weights.copy())
        return self

    def _fit_batch(self, X, progress_cb=None):
        """Train in rounds that use every particle (batch SOM).

        Each round, every particle finds its closest neuron. Each neuron then
        moves to the average of all particles, each weighted by a Gaussian of
        the grid distance between the neuron and that particle's closest
        neuron. The width starts at :func:`som_batch_sigma` and shrinks
        linearly to 1 over the rounds, so early rounds order the whole map and
        late rounds fine-tune it. The Gaussian is split into a row part and a
        column part, so the neighbourhood is never built as a full
        neuron-by-neuron matrix. A neuron with no weight near it keeps its
        place. No random numbers are used, so the same data always gives the
        same map.

        Args:
            X (np.ndarray): Training data (n_samples, n_features), float32.
            progress_cb (callable or None): Called as
                ``progress_cb(round, rounds, weights_copy)`` after every round.

        Returns:
            _SOM: self.
        """
        Xd = np.asarray(X, dtype=np.float64)
        m, d = self.rows * self.cols, Xd.shape[1]
        start = som_batch_sigma(self.rows, self.cols)
        self.sigma = start
        r_idx = np.arange(self.rows, dtype=np.float64)
        c_idx = np.arange(self.cols, dtype=np.float64)
        w = self.weights.astype(np.float64)
        for t in range(self.rounds):
            frac = t / max(self.rounds - 1, 1)
            sig = start + (1.0 - start) * frac
            bmu = self._nearest(Xd, w)
            counts = np.bincount(bmu, minlength=m).astype(np.float64)
            sums = np.empty((m, d))
            for j in range(d):
                sums[:, j] = np.bincount(bmu, weights=Xd[:, j], minlength=m)
            hr = np.exp(-(r_idx[:, None] - r_idx[None, :]) ** 2 / (2 * sig ** 2))
            hc = np.exp(-(c_idx[:, None] - c_idx[None, :]) ** 2 / (2 * sig ** 2))
            num = np.tensordot(hr, sums.reshape(self.rows, self.cols, d), axes=(1, 0))
            num = np.tensordot(num, hc, axes=(1, 1)).transpose(0, 2, 1).reshape(m, d)
            den = (hr @ counts.reshape(self.rows, self.cols) @ hc.T).reshape(m)
            ok = den > 1e-12
            w[ok] = num[ok] / den[ok, None]
            if progress_cb is not None:
                progress_cb(t + 1, self.rounds, w.astype(np.float32))
        self.weights = w.astype(np.float32)
        return self

    def map_quality(self, X, chunk=2048):
        """Measure how well the trained map fits ``X`` and whether it is twisted.

        * Quantization error (QE): the mean Euclidean distance from each
          particle to its closest neuron. Lower means the neurons sit closer
          to the particles. It is in the units of the clustered matrix, so it
          compares maps trained on the same data and scaling only.
        * Topographic error (TE): the share of particles whose closest and
          second-closest neurons are not next to each other on the grid (the
          four neighbours above, below, left and right). 0 means the map keeps
          the data's neighbourhoods everywhere; a high value means it is
          folded or twisted.

        Args:
            X (np.ndarray): The data the map was trained on.
            chunk (int): Rows handled at once, to bound memory.

        Returns:
            dict: ``{'qe': float, 'te': float}``; NaN when the map has fewer
                than two neurons or ``X`` is empty.
        """
        X = np.asarray(X, dtype=np.float64)
        w = self.weights.astype(np.float64)
        if len(X) == 0 or len(w) < 2:
            return {'qe': float('nan'), 'te': float('nan')}
        w_sq = np.einsum('ij,ij->i', w, w)
        wt = np.ascontiguousarray(w.T)
        dist_sum = 0.0
        twisted = 0
        for a in range(0, len(X), chunk):
            xb = X[a:a + chunk]
            d = xb @ wt
            d *= -2.0
            d += w_sq
            two = np.argpartition(d, 1, axis=1)[:, :2]
            pick = np.take_along_axis(d, two, axis=1)
            order = np.argsort(pick, axis=1)
            two = np.take_along_axis(two, order, axis=1)
            best = np.take_along_axis(d, two[:, :1], axis=1)[:, 0]
            x_sq = np.einsum('ij,ij->i', xb, xb)
            dist_sum += float(np.sqrt(np.maximum(best + x_sq, 0.0)).sum())
            r, c = two // self.cols, two % self.cols
            grid_steps = np.abs(r[:, 0] - r[:, 1]) + np.abs(c[:, 0] - c[:, 1])
            twisted += int(np.count_nonzero(grid_steps != 1))
        return {'qe': dist_sum / len(X), 'te': twisted / len(X)}

    @staticmethod
    def _nearest(X, w, chunk=2048):
        """Return the closest neuron for every row of ``X``.

        Args:
            X (np.ndarray): Data (n_samples, n_features), float64.
            w (np.ndarray): Neuron weights (n_neurons, n_features), float64.
            chunk (int): Rows handled at once, to bound memory.

        Returns:
            np.ndarray: Neuron index per row.
        """
        w_sq = np.einsum('ij,ij->i', w, w)
        wt = np.ascontiguousarray(w.T)
        out = np.empty(len(X), dtype=np.int64)
        for a in range(0, len(X), chunk):
            dist = X[a:a + chunk] @ wt
            dist *= -2.0
            dist += w_sq
            out[a:a + chunk] = dist.argmin(axis=1)
        return out

    def linear_weights(self, X):
        """Lay the grid flat on the plane of the first two principal components.

        Each neuron starts at the data mean plus its grid position times the
        spread along each component: grid positions run from -1 to 1 along
        each side, and each component is scaled by its standard deviation.
        The longer side of the map follows the first component. With only one
        direction in the data, the map is laid along it alone.

        Args:
            X (np.ndarray): Training data (n_samples, n_features).

        Returns:
            np.ndarray: Starting weights, shape (rows * cols, n_features).
        """
        mean, variances, axes = _principal_axes(X)
        spans = axes * np.sqrt(variances)[:, None]
        r = np.linspace(-1.0, 1.0, self.rows) if self.rows > 1 else np.zeros(1)
        c = np.linspace(-1.0, 1.0, self.cols) if self.cols > 1 else np.zeros(1)
        rr, cc = np.meshgrid(r, c, indexing='ij')
        rr, cc = rr.ravel(), cc.ravel()
        long_pos, short_pos = (rr, cc) if self.rows >= self.cols else (cc, rr)
        w = mean[None, :] + long_pos[:, None] * spans[0] + short_pos[:, None] * spans[1]
        return w.astype(np.float32)

    def predict(self, X):
        X = np.asarray(X, dtype=np.float32)
        out = []
        for x in X:
            diff = self.weights - x
            out.append(int(np.argmin(np.sum(diff ** 2, axis=1))))
        return np.array(out)

    def get_weights(self):
        return self.weights.copy()


    def get_u_matrix(self):
        """Compute the U-matrix: mean Euclidean distance from each neuron to
        its 8-connected grid neighbours. High values mark cluster boundaries
        (neighbouring neurons have very different weight vectors), low values
        mark cluster interiors.

        Returns:
            np.ndarray: 2-D array of shape (rows, cols), one mean-distance
            value per neuron. Values are NOT normalised — use the sequential
            colormap to render them.
        """
        w_grid = self.weights.reshape(self.rows, self.cols, -1)
        u = np.zeros((self.rows, self.cols), dtype=np.float32)
        for r in range(self.rows):
            for c in range(self.cols):
                dists = []
                for dr in (-1, 0, 1):
                    for dc in (-1, 0, 1):
                        if dr == 0 and dc == 0:
                            continue
                        nr, nc = r + dr, c + dc
                        if 0 <= nr < self.rows and 0 <= nc < self.cols:
                            dists.append(np.linalg.norm(
                                w_grid[r, c] - w_grid[nr, nc]))
                u[r, c] = float(np.mean(dists)) if dists else 0.0
        return u






def _contrast_text_for(cmap_name, norm_value):
    """Pick black or white text for legibility over a colormap cell.

    Computes the cell's fill colour from the colormap at ``norm_value`` and
    returns black or white based on its perceived luminance.  This keeps
    in-cell labels readable regardless of the app theme, because the contrast
    is judged against the *cell* colour, not the figure background.

    Args:
        cmap_name (str): Matplotlib colormap name.
        norm_value (float): Normalised value in [0, 1] for the cell.

    Returns:
        str: ``'#000000'`` or ``'#FFFFFF'``.
    """
    try:
        import matplotlib.cm as _cm
        r, g, b, _ = _cm.get_cmap(cmap_name)(max(0.0, min(1.0, norm_value)))
        lum = 0.299 * r + 0.587 * g + 0.114 * b
        return '#000000' if lum > 0.6 else '#FFFFFF'
    except Exception:
        _itk_log.exception("Handled exception in _contrast_text_for")
        return '#FFFFFF'




class ClusteringSettingsDialog(QDialog):
    """Full settings dialog opened from right-click → Configure."""

    def __init__(self, config, parent=None, input_data=None, som_shape=None):
        """Initialise the dialog and build the UI from the supplied config.

        Args:
            config (dict): Current node configuration dictionary; a shallow
                copy is taken so the original is not mutated until ``collect``
                is called and the caller applies the result.
            parent (QWidget | None): Optional parent widget.
            input_data (dict | None): Node input payload, used to detect whether
                a transport rate is available for particles-per-mL output.
            som_shape (tuple | None): ``(rows, cols, n_particles)`` an Auto map
                gets on the current data, shown under Map size while it is set
                to Auto.
        """
        super().__init__(parent)
        self.setWindowTitle("Clustering Analysis Settings")
        self.setMinimumWidth(480)
        self._cfg = dict(config)
        self._input_data = input_data
        self._som_shape = som_shape
        self._build_ui()

    def _build_ui(self):
        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(8)
        scroll.setWidget(container)
        outer.addWidget(scroll)

        g = QGroupBox("Data Type")
        fl = QFormLayout(g)
        self.data_type = UnitComboBox()
        self.data_type.addItems(DATA_TYPE_OPTIONS)
        self.data_type.setCurrentText(self._cfg.get('data_type_display', 'Counts'))
        fl.addRow("Data:", self.data_type)
        self.y_axis_unit = QComboBox()
        self.y_axis_unit.addItem("Particle", "count")
        self.y_axis_unit.addItem("Particle per mL", "per_ml")
        _cu = self._cfg.get('y_axis_unit', 'count')
        self.y_axis_unit.setCurrentIndex(1 if _cu == 'per_ml' else 0)
        if not conc_meta_available(getattr(self, '_input_data', None)):
            _ix = self.y_axis_unit.findData('per_ml')
            _itm = self.y_axis_unit.model().item(_ix)
            if _itm is not None:
                _itm.setEnabled(False)
            if _cu == 'per_ml':
                self.y_axis_unit.setCurrentIndex(0)
        fl.addRow("Cluster size unit:", self.y_axis_unit)
        layout.addWidget(g)

        g = QGroupBox("Preprocessing")
        fl = QFormLayout(g)
        self.scaling = QComboBox()
        self.scaling.addItems(SCALING_OPTIONS)
        self.scaling.setCurrentText(self._cfg.get('scaling', 'CLR'))
        fl.addRow("Scaling:", self.scaling)

        self.dim_red = QComboBox()
        self.dim_red.addItems(DIM_REDUCTION_OPTIONS)
        self.dim_red.setCurrentText(self._cfg.get('dim_reduction', 'None'))
        fl.addRow("Dim. Reduction:", self.dim_red)

        _dr_note = QLabel("Clustering always uses every element; PCA/t-SNE/UMAP "
                          "set how the figures are projected.")
        _dr_note.setWordWrap(True)
        _dr_note.setStyleSheet("color:#64748B;font-size:10px;")
        fl.addRow("", _dr_note)

        self.dr_param_box = QGroupBox("Reduction parameters")
        self.dr_param_form = QFormLayout(self.dr_param_box)
        self.dr_param_form.setContentsMargins(8, 4, 8, 8)
        self.dr_param_widgets = {}
        self._build_dr_param_form(self.dim_red.currentText())
        self.dim_red.currentTextChanged.connect(self._build_dr_param_form)
        fl.addRow(self.dr_param_box)

        self.filter_zeros = QCheckBox("Filter zero-only particles")
        self.filter_zeros.setChecked(self._cfg.get('filter_zeros', True))
        fl.addRow(self.filter_zeros)

        self.min_type_count = QSpinBox()
        self.min_type_count.setRange(1, 100000)
        self.min_type_count.setValue(
            self._cfg.get('min_particle_type_count', 5))
        self.min_type_count.setMaximumWidth(80)
        fl.addRow("Min. particles per type:", self.min_type_count)
        layout.addWidget(g)

        g = QGroupBox("Algorithm")
        vl = QVBoxLayout(g)

        sel_hl = QHBoxLayout()
        sel_hl.addWidget(QLabel("Select:"))
        self.algo_combo = QComboBox()
        self.algo_combo.addItems(ALGORITHMS)
        self.algo_combo.setCurrentText(self._cfg.get('selected_algorithm', 'K-Means'))
        sel_hl.addWidget(self.algo_combo)
        sel_hl.addStretch()
        vl.addLayout(sel_hl)

        sep = QFrame(); sep.setFrameShape(QFrame.HLine); sep.setStyleSheet("color:#E2E8F0;")
        vl.addWidget(sep)

        self.algo_stack = QStackedWidget()
        self._algo_pages = {}

        p0 = QWidget(); f0 = QFormLayout(p0); f0.setContentsMargins(4, 4, 4, 4)
        self.km_n_init = QSpinBox(); self.km_n_init.setRange(1, 50)
        self.km_n_init.setValue(self._cfg.get('kmeans_n_init', 10))
        self.km_max_iter = QSpinBox(); self.km_max_iter.setRange(50, 2000)
        self.km_max_iter.setValue(self._cfg.get('kmeans_max_iter', 300))
        self.km_tol = QDoubleSpinBox(); self.km_tol.setRange(0.000001, 0.01)
        self.km_tol.setDecimals(6); self.km_tol.setSingleStep(0.0001)
        self.km_tol.setValue(self._cfg.get('kmeans_tol', 0.0001))
        self.km_algorithm = QComboBox()
        self.km_algorithm.addItems(['lloyd', 'elkan'])
        self.km_algorithm.setCurrentText(self._cfg.get('kmeans_algorithm', 'lloyd'))
        f0.addRow("n_init:", self.km_n_init)
        f0.addRow("max_iter:", self.km_max_iter)
        f0.addRow("tol:", self.km_tol)
        f0.addRow("algorithm:", self.km_algorithm)
        self._algo_pages['K-Means'] = self.algo_stack.addWidget(p0)

        p1 = QWidget(); f1 = QFormLayout(p1); f1.setContentsMargins(4, 4, 4, 4)
        self.hier_linkage = QComboBox()
        self.hier_linkage.addItems(['ward', 'complete', 'average', 'single'])
        self.hier_linkage.setCurrentText(self._cfg.get('hier_linkage', 'ward'))
        self.hier_metric = QComboBox()
        self.hier_metric.addItems(METRIC_OPTIONS)
        self.hier_metric.setCurrentText(
            normalize_metric(self._cfg.get('hier_metric', 'euclidean')))
        f1.addRow("Linkage:", self.hier_linkage)
        f1.addRow("Distance metric:", self.hier_metric)
        def _sync_hier_metric(txt):
            """Disable the metric picker when Ward linkage is selected.

            Args:
                txt (str): Currently selected linkage method name.
            """
            self.hier_metric.setEnabled(txt != 'ward')
            if txt == 'ward':
                self.hier_metric.setCurrentText('euclidean')
        self.hier_linkage.currentTextChanged.connect(_sync_hier_metric)
        _sync_hier_metric(self.hier_linkage.currentText())
        self._algo_pages['Hierarchical'] = self.algo_stack.addWidget(p1)

        p2 = QWidget(); f2 = QFormLayout(p2); f2.setContentsMargins(4, 4, 4, 4)
        self.dbscan_eps = QDoubleSpinBox(); self.dbscan_eps.setRange(0.01, 50.0)
        self.dbscan_eps.setSingleStep(0.05); self.dbscan_eps.setDecimals(3)
        self.dbscan_eps.setValue(self._cfg.get('dbscan_eps', 0.5))
        self.dbscan_min_samp = QSpinBox(); self.dbscan_min_samp.setRange(2, 100)
        self.dbscan_min_samp.setValue(self._cfg.get('dbscan_min_samples', 5))
        self.dbscan_metric = QComboBox()
        self.dbscan_metric.addItems(METRIC_OPTIONS)
        self.dbscan_metric.setCurrentText(
            normalize_metric(self._cfg.get('dbscan_metric', 'euclidean')))
        self.dbscan_algorithm = QComboBox()
        self.dbscan_algorithm.addItems(['auto', 'ball_tree', 'kd_tree', 'brute'])
        self.dbscan_algorithm.setCurrentText(
            self._cfg.get('dbscan_algorithm', 'auto'))
        self.dbscan_leaf_size = QSpinBox(); self.dbscan_leaf_size.setRange(5, 200)
        self.dbscan_leaf_size.setValue(self._cfg.get('dbscan_leaf_size', 30))
        f2.addRow("eps:", self.dbscan_eps)
        f2.addRow("min_samples:", self.dbscan_min_samp)
        f2.addRow("metric:", self.dbscan_metric)
        f2.addRow("algorithm:", self.dbscan_algorithm)
        f2.addRow("leaf_size:", self.dbscan_leaf_size)
        self._algo_pages['DBSCAN'] = self.algo_stack.addWidget(p2)

        p8 = QWidget(); f8 = QFormLayout(p8); f8.setContentsMargins(4, 4, 4, 4)
        self.hdbscan_min_cluster = QSpinBox(); self.hdbscan_min_cluster.setRange(2, 200)
        self.hdbscan_min_cluster.setValue(self._cfg.get('hdbscan_min_cluster_size', 5))
        self.hdbscan_min_samp = QSpinBox(); self.hdbscan_min_samp.setRange(1, 100)
        self.hdbscan_min_samp.setValue(self._cfg.get('hdbscan_min_samples', 5))
        self.hdbscan_metric = QComboBox()
        self.hdbscan_metric.addItems(METRIC_OPTIONS)
        self.hdbscan_metric.setCurrentText(
            normalize_metric(self._cfg.get('hdbscan_metric', 'euclidean')))
        self.hdbscan_selection = QComboBox()
        self.hdbscan_selection.addItems(['eom', 'leaf'])
        self.hdbscan_selection.setCurrentText(
            self._cfg.get('hdbscan_cluster_selection_method', 'eom'))
        self.hdbscan_sel_eps = QDoubleSpinBox()
        self.hdbscan_sel_eps.setRange(0.0, 10.0)
        self.hdbscan_sel_eps.setSingleStep(0.05); self.hdbscan_sel_eps.setDecimals(3)
        self.hdbscan_sel_eps.setValue(
            self._cfg.get('hdbscan_cluster_selection_epsilon', 0.0))
        self.hdbscan_alpha = QDoubleSpinBox(); self.hdbscan_alpha.setRange(0.1, 5.0)
        self.hdbscan_alpha.setSingleStep(0.1); self.hdbscan_alpha.setDecimals(3)
        self.hdbscan_alpha.setValue(self._cfg.get('hdbscan_alpha', 1.0))
        self.hdbscan_max_size = QSpinBox(); self.hdbscan_max_size.setRange(0, 100000)
        self.hdbscan_max_size.setValue(self._cfg.get('hdbscan_max_cluster_size', 0))
        self.hdbscan_single = QCheckBox("allow_single_cluster")
        self.hdbscan_single.setChecked(as_flag(
            self._cfg.get('hdbscan_allow_single_cluster'), False))
        _hdbscan_warn = QLabel("⚠ Requires scikit-learn ≥ 1.3 or: pip install hdbscan")
        _hdbscan_warn.setStyleSheet("color:#D97706; font-size:10px;")
        _hdbscan_warn.setVisible(not _HDBSCAN_OK)
        f8.addRow(_hdbscan_warn)
        f8.addRow("min_cluster_size:", self.hdbscan_min_cluster)
        f8.addRow("min_samples:", self.hdbscan_min_samp)
        f8.addRow("metric:", self.hdbscan_metric)
        f8.addRow("cluster_selection_method:", self.hdbscan_selection)
        f8.addRow("cluster_selection_epsilon:", self.hdbscan_sel_eps)
        f8.addRow("alpha:", self.hdbscan_alpha)
        f8.addRow("max_cluster_size (0 = none):", self.hdbscan_max_size)
        f8.addRow(self.hdbscan_single)
        self._algo_pages['HDBSCAN'] = self.algo_stack.addWidget(p8)

        p3 = QWidget(); f3 = QFormLayout(p3); f3.setContentsMargins(4, 4, 4, 4)
        self.spec_n_neighbors = QSpinBox(); self.spec_n_neighbors.setRange(2, 50)
        self.spec_n_neighbors.setValue(self._cfg.get('spectral_n_neighbors', 10))
        self.spec_affinity = QComboBox()
        self.spec_affinity.addItems(SPECTRAL_AFFINITY_OPTIONS)
        self.spec_affinity.setCurrentText(self._cfg.get('spectral_affinity', 'rbf'))
        self.spec_gamma = QDoubleSpinBox(); self.spec_gamma.setRange(0.001, 100.0)
        self.spec_gamma.setSingleStep(0.1); self.spec_gamma.setDecimals(3)
        self.spec_gamma.setValue(self._cfg.get('spectral_gamma', 1.0))
        self.spec_n_init = QSpinBox(); self.spec_n_init.setRange(1, 50)
        self.spec_n_init.setValue(self._cfg.get('spectral_n_init', 10))
        self.spec_assign_labels = QComboBox()
        self.spec_assign_labels.addItems(['kmeans', 'discretize', 'cluster_qr'])
        self.spec_assign_labels.setCurrentText(
            self._cfg.get('spectral_assign_labels', 'kmeans'))
        f3.addRow("n_neighbors:", self.spec_n_neighbors)
        f3.addRow("affinity:", self.spec_affinity)
        f3.addRow("gamma (rbf):", self.spec_gamma)
        f3.addRow("n_init:", self.spec_n_init)
        f3.addRow("assign_labels:", self.spec_assign_labels)
        self._algo_pages['Spectral'] = self.algo_stack.addWidget(p3)

        p9 = QWidget(); f9 = QFormLayout(p9); f9.setContentsMargins(4, 4, 4, 4)
        self.som_size = QComboBox()
        self.som_size.addItems(SOM_SIZE_OPTIONS)
        self.som_size.setCurrentText(self._cfg.get('som_size', SOM_SIZE_AUTO))
        self.som_size.setToolTip(
            "Auto sizes the map from the data each time it is trained: about "
            "5·√n neurons for n particles, with the sides in the ratio of the "
            "spread along the first two principal components.")
        self.som_size_hint = QLabel()
        self.som_size_hint.setObjectName("somSizeHint")
        self.som_size_hint.setStyleSheet(
            f"font-size: 11px; color: {_current_plot_palette()['text_muted']};")
        self.som_rows = QSpinBox(); self.som_rows.setRange(3, SOM_MAX_SIDE)
        self.som_rows.setValue(self._cfg.get('som_rows', 10))
        self.som_cols = QSpinBox(); self.som_cols.setRange(3, SOM_MAX_SIDE)
        self.som_cols.setValue(self._cfg.get('som_cols', 10))
        self._som_manual = (self.som_rows.value(), self.som_cols.value())
        self.som_init = QComboBox()
        self.som_init.addItems(SOM_INIT_OPTIONS)
        self.som_init.setCurrentText(self._cfg.get('som_init', SOM_INIT_LINEAR))
        self.som_init.setToolTip(
            "Linear lays the grid flat on the plane of the first two principal "
            "components, spread over the data. Random starts from random "
            "numbers unrelated to the data.")
        self.som_training = QComboBox()
        self.som_training.addItems(SOM_TRAIN_OPTIONS)
        self.som_training.setCurrentText(self._cfg.get('som_training', SOM_TRAIN_BATCH))
        self.som_training.setToolTip(
            "Batch uses every particle in every round and gives the same map "
            "every time; the neighbourhood starts at a quarter of the map's "
            "longer side and shrinks to 1. Sequential trains on one randomly "
            "picked particle per step, with Sigma, Learning rate and Iterations.")
        self.som_rounds = QSpinBox(); self.som_rounds.setRange(1, 500)
        self.som_rounds.setValue(self._cfg.get('som_rounds', 20))
        self.som_sigma = QDoubleSpinBox(); self.som_sigma.setRange(0.1, SOM_SIGMA_MAX)
        self.som_sigma.setSingleStep(0.1); self.som_sigma.setDecimals(2)
        self.som_sigma.setValue(self._cfg.get('som_sigma', 1.0))
        self._som_seq_sigma = self.som_sigma.value()
        self.som_lr = QDoubleSpinBox(); self.som_lr.setRange(0.01, 1.0)
        self.som_lr.setSingleStep(0.05); self.som_lr.setDecimals(3)
        self.som_lr.setValue(self._cfg.get('som_lr', 0.5))
        self.som_n_iter = QSpinBox(); self.som_n_iter.setRange(100, 20000)
        self.som_n_iter.setSingleStep(500)
        self.som_n_iter.setValue(self._cfg.get('som_n_iter', 2000))
        self.som_final_algo = QComboBox()
        self.som_final_algo.addItems(SOM_FINAL_ALGO_OPTIONS)
        self.som_final_algo.setCurrentText(
            self._cfg.get('som_final_algo', 'Hierarchical (Ward)'))
        f9.addRow("Map size:", self.som_size)
        f9.addRow("", self.som_size_hint)
        f9.addRow("Grid rows:", self.som_rows)
        f9.addRow("Grid cols:", self.som_cols)
        f9.addRow("Start:", self.som_init)
        f9.addRow("Training:", self.som_training)
        f9.addRow("Rounds:", self.som_rounds)
        f9.addRow("Sigma (σ) start:", self.som_sigma)
        f9.addRow("Learning rate:", self.som_lr)
        f9.addRow("Iterations:", self.som_n_iter)
        f9.addRow("Final clustering:", self.som_final_algo)
        self._algo_pages['SOM'] = self.algo_stack.addWidget(p9)
        self.som_size.currentTextChanged.connect(self._sync_som_size)
        self._sync_som_size()
        self.som_training.currentTextChanged.connect(self._sync_som_training)
        for box in (self.som_rows, self.som_cols):
            box.valueChanged.connect(self._sync_som_training)
        self._sync_som_training()

        p4 = QWidget(); f4 = QFormLayout(p4); f4.setContentsMargins(4, 4, 4, 4)
        self.mbkm_n_init = QSpinBox(); self.mbkm_n_init.setRange(1, 50)
        self.mbkm_n_init.setValue(self._cfg.get('mbkm_n_init', 3))
        self.mbkm_batch = QSpinBox(); self.mbkm_batch.setRange(32, 10000)
        self.mbkm_batch.setSingleStep(64)
        self.mbkm_batch.setValue(self._cfg.get('mbkm_batch_size', 1024))
        self.mbkm_max_iter = QSpinBox(); self.mbkm_max_iter.setRange(10, 1000)
        self.mbkm_max_iter.setValue(self._cfg.get('mbkm_max_iter', 100))
        self.mbkm_no_improve = QSpinBox(); self.mbkm_no_improve.setRange(1, 100)
        self.mbkm_no_improve.setValue(
            self._cfg.get('mbkm_max_no_improvement', 10))
        self.mbkm_reassign = QDoubleSpinBox(); self.mbkm_reassign.setRange(0.0, 1.0)
        self.mbkm_reassign.setSingleStep(0.01); self.mbkm_reassign.setDecimals(3)
        self.mbkm_reassign.setValue(
            self._cfg.get('mbkm_reassignment_ratio', 0.01))
        f4.addRow("n_init:", self.mbkm_n_init)
        f4.addRow("batch_size:", self.mbkm_batch)
        f4.addRow("max_iter:", self.mbkm_max_iter)
        f4.addRow("max_no_improvement:", self.mbkm_no_improve)
        f4.addRow("reassignment_ratio:", self.mbkm_reassign)
        self._algo_pages['MiniBatch K-Means'] = self.algo_stack.addWidget(p4)

        p6 = QWidget(); f6 = QFormLayout(p6); f6.setContentsMargins(4, 4, 4, 4)
        self.ms_auto_bw = QCheckBox("Auto bandwidth (estimate_bandwidth)")
        self.ms_auto_bw.setChecked(self._cfg.get('meanshift_auto_bw', True))
        self.ms_bandwidth = QDoubleSpinBox(); self.ms_bandwidth.setRange(0.01, 100.0)
        self.ms_bandwidth.setSingleStep(0.1); self.ms_bandwidth.setDecimals(3)
        self.ms_bandwidth.setValue(self._cfg.get('meanshift_bandwidth', 1.0))
        self.ms_bandwidth.setEnabled(not self.ms_auto_bw.isChecked())
        self.ms_auto_bw.toggled.connect(lambda c: self.ms_bandwidth.setEnabled(not c))
        self.ms_min_bin_freq = QSpinBox(); self.ms_min_bin_freq.setRange(1, 20)
        self.ms_min_bin_freq.setValue(self._cfg.get('meanshift_min_bin_freq', 1))
        self.ms_max_iter = QSpinBox(); self.ms_max_iter.setRange(50, 2000)
        self.ms_max_iter.setValue(self._cfg.get('meanshift_max_iter', 300))
        self.ms_cluster_all = QCheckBox("cluster_all")
        self.ms_cluster_all.setChecked(as_flag(
            self._cfg.get('meanshift_cluster_all'), True))
        f6.addRow(self.ms_auto_bw)
        f6.addRow("bandwidth:", self.ms_bandwidth)
        f6.addRow("min_bin_freq:", self.ms_min_bin_freq)
        f6.addRow("max_iter:", self.ms_max_iter)
        f6.addRow(self.ms_cluster_all)
        self._algo_pages['Mean Shift'] = self.algo_stack.addWidget(p6)

        p_birch = QWidget(); f_birch = QFormLayout(p_birch)
        f_birch.setContentsMargins(4, 4, 4, 4)
        self.birch_threshold = QDoubleSpinBox(); self.birch_threshold.setRange(0.05, 5.0)
        self.birch_threshold.setSingleStep(0.05); self.birch_threshold.setDecimals(3)
        self.birch_threshold.setValue(self._cfg.get('birch_threshold', 0.5))
        self.birch_branching = QSpinBox(); self.birch_branching.setRange(10, 200)
        self.birch_branching.setValue(self._cfg.get('birch_branching_factor', 50))
        f_birch.addRow("threshold:", self.birch_threshold)
        f_birch.addRow("branching_factor:", self.birch_branching)
        self._algo_pages['Birch'] = self.algo_stack.addWidget(p_birch)

        p_optics = QWidget(); f_optics = QFormLayout(p_optics)
        f_optics.setContentsMargins(4, 4, 4, 4)
        self.optics_min_samp = QSpinBox(); self.optics_min_samp.setRange(2, 100)
        self.optics_min_samp.setValue(self._cfg.get('optics_min_samples', 5))
        self.optics_metric = QComboBox()
        self.optics_metric.addItems(METRIC_OPTIONS)
        self.optics_metric.setCurrentText(
            normalize_metric(self._cfg.get('optics_metric', 'euclidean')))
        self.optics_cluster_method = QComboBox()
        self.optics_cluster_method.addItems(['xi', 'dbscan'])
        self.optics_cluster_method.setCurrentText(
            self._cfg.get('optics_cluster_method', 'xi'))
        self.optics_xi = QDoubleSpinBox(); self.optics_xi.setRange(0.001, 0.999)
        self.optics_xi.setSingleStep(0.01); self.optics_xi.setDecimals(3)
        self.optics_xi.setValue(self._cfg.get('optics_xi', 0.05))
        self.optics_max_eps = QDoubleSpinBox()
        self.optics_max_eps.setRange(0.0, 1000.0)
        self.optics_max_eps.setSingleStep(0.5); self.optics_max_eps.setDecimals(3)
        self.optics_max_eps.setValue(self._cfg.get('optics_max_eps', 0.0))
        self.optics_min_cluster = QSpinBox()
        self.optics_min_cluster.setRange(0, 10000)
        self.optics_min_cluster.setValue(
            self._cfg.get('optics_min_cluster_size', 0))
        self.optics_pred_corr = QCheckBox("predecessor_correction")
        self.optics_pred_corr.setChecked(as_flag(
            self._cfg.get('optics_predecessor_correction'), True))
        f_optics.addRow("min_samples:", self.optics_min_samp)
        f_optics.addRow("metric:", self.optics_metric)
        f_optics.addRow("cluster_method:", self.optics_cluster_method)
        f_optics.addRow("xi:", self.optics_xi)
        f_optics.addRow("max_eps (0 = inf):", self.optics_max_eps)
        f_optics.addRow("min_cluster_size (0 = auto):", self.optics_min_cluster)
        f_optics.addRow(self.optics_pred_corr)
        self._algo_pages['OPTICS'] = self.algo_stack.addWidget(p_optics)

        p_gmm = QWidget(); f_gmm = QFormLayout(p_gmm)
        f_gmm.setContentsMargins(4, 4, 4, 4)
        self.gmm_cov = QComboBox()
        self.gmm_cov.addItems(['full', 'tied', 'diag', 'spherical'])
        self.gmm_cov.setCurrentText(self._cfg.get('gmm_covariance_type', 'full'))
        self.gmm_n_init = QSpinBox(); self.gmm_n_init.setRange(1, 20)
        self.gmm_n_init.setValue(self._cfg.get('gmm_n_init', 1))
        self.gmm_init_params = QComboBox()
        self.gmm_init_params.addItems(
            ['kmeans', 'k-means++', 'random', 'random_from_data'])
        self.gmm_init_params.setCurrentText(
            self._cfg.get('gmm_init_params', 'kmeans'))
        self.gmm_tol = QDoubleSpinBox(); self.gmm_tol.setRange(0.000001, 0.1)
        self.gmm_tol.setDecimals(6); self.gmm_tol.setSingleStep(0.0001)
        self.gmm_tol.setValue(self._cfg.get('gmm_tol', 0.001))
        self.gmm_reg_covar = QDoubleSpinBox()
        self.gmm_reg_covar.setRange(0.000000001, 0.01)
        self.gmm_reg_covar.setDecimals(9); self.gmm_reg_covar.setSingleStep(0.000001)
        self.gmm_reg_covar.setValue(self._cfg.get('gmm_reg_covar', 0.000001))
        f_gmm.addRow("covariance_type:", self.gmm_cov)
        f_gmm.addRow("n_init:", self.gmm_n_init)
        f_gmm.addRow("init_params:", self.gmm_init_params)
        f_gmm.addRow("tol:", self.gmm_tol)
        f_gmm.addRow("reg_covar:", self.gmm_reg_covar)
        self._algo_pages['Gaussian Mixture'] = self.algo_stack.addWidget(p_gmm)

        def _switch_page(text):
            """Show the settings panel for the chosen algorithm.

            Args:
                text (str): Algorithm name as it appears in ``ALGORITHMS``.
            """
            idx = self._algo_pages.get(text, 0)
            self.algo_stack.setCurrentIndex(idx)
        self.algo_combo.currentTextChanged.connect(_switch_page)
        _switch_page(self.algo_combo.currentText())

        vl.addWidget(self.algo_stack)
        layout.addWidget(g)

        g = QGroupBox("Evaluation & Metrics")
        fl = QFormLayout(g)
        w = QWidget()
        hl = QHBoxLayout(w)
        hl.setContentsMargins(0, 0, 0, 0)
        self.min_k = QSpinBox()
        self.min_k.setRange(2, 10)
        self.min_k.setValue(self._cfg.get('min_clusters', 2))
        self.min_k.setMaximumWidth(55)
        self.max_k = QSpinBox()
        self.max_k.setRange(3, 500)
        self.max_k.setValue(self._cfg.get('max_clusters', 20))
        self.max_k.setMaximumWidth(55)
        hl.addWidget(QLabel("K from"))
        hl.addWidget(self.min_k)
        hl.addWidget(QLabel("to"))
        hl.addWidget(self.max_k)
        hl.addStretch()
        fl.addRow("K Range:", w)

        self.auto_k = QCheckBox("Auto-select optimal K")
        self.auto_k.setChecked(self._cfg.get('auto_select_k', True))
        fl.addRow(self.auto_k)

        enabled_m = self._cfg.get('enabled_metrics',
                                  list(DEFAULT_METRICS))
        self.metric_cbs = {}
        for m in METRICS:
            cb = QCheckBox(m)
            cb.setChecked(m in enabled_m)
            self.metric_cbs[m] = cb
            fl.addRow(cb)

        bs_w = QWidget()
        bs_hl = QHBoxLayout(bs_w)
        bs_hl.setContentsMargins(0, 0, 0, 0)
        bs_hl.setSpacing(6)
        self.bs_n = QSpinBox()
        self.bs_n.setRange(10, 1000)
        self.bs_n.setSingleStep(10)
        self.bs_n.setValue(self._cfg.get('bootstrap_n', 50))
        self.bs_n.setMaximumWidth(70)
        self.bs_seed = QSpinBox()
        self.bs_seed.setRange(0, 2_000_000_000)
        self.bs_seed.setValue(self._cfg.get('bootstrap_seed', 42))
        self.bs_seed.setMaximumWidth(90)
        bs_hl.addWidget(QLabel("n ="))
        bs_hl.addWidget(self.bs_n)
        bs_hl.addWidget(QLabel("seed ="))
        bs_hl.addWidget(self.bs_seed)
        bs_hl.addStretch()
        fl.addRow("Bootstrap:", bs_w)

        layout.addWidget(g)

        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        outer.addWidget(btns)

    def _build_dr_param_form(self, dim_reduction):
        """Rebuild the reduction-parameter rows for ``dim_reduction``.

        One widget per parameter in :data:`~results.cluster.prep.DR_PARAM_SPECS`,
        seeded from the saved config and falling back to the spec default — the
        value this pipeline used before the parameter was exposed, so an
        untouched project keeps clustering exactly as it did.

        Unlike the sweep tool's cards these are single values, not ranges: the
        clustering tab runs one pipeline, it does not explore a grid.

        Saved values are reused only for the reduction they were saved under.
        ``n_components`` and ``random_state`` exist on several reductions and
        mean different things on each, so a PCA variance ratio of 0.95 carried
        into UMAP would silently become a single component.

        Args:
            dim_reduction (str): The reduction now selected.
        """
        form = getattr(self, 'dr_param_form', None)
        if form is None:
            return
        while form.rowCount():
            form.removeRow(0)
        self.dr_param_widgets = {}
        spec = DR_PARAM_SPECS.get(dim_reduction, {}).get('params', {})
        self.dr_param_box.setVisible(bool(spec))
        if not spec:
            return
        saved = (dict(self._cfg.get('dim_reduction_params') or {})
                 if self._cfg.get('dim_reduction') == dim_reduction else {})
        defaults = dr_defaults(dim_reduction)
        for pname, pspec in spec.items():
            value = saved.get(pname, defaults.get(pname))
            if pspec['kind'] == 'choice':
                w = QComboBox()
                w.addItems([str(o) for o in pspec['options']])
                w.setCurrentText(str(value))
                getter = w.currentText
            elif pspec['kind'] == 'float_range':
                w = QDoubleSpinBox()
                w.setDecimals(int(pspec.get('decimals', 3)))
                w.setRange(float(pspec.get('min', 0.0)),
                           float(pspec.get('max', 1e6)))
                try:
                    w.setValue(float(value))
                except (TypeError, ValueError):
                    w.setValue(float(defaults.get(pname) or 0.0))
                getter = w.value
            else:
                w = QSpinBox()
                w.setRange(int(pspec.get('min', 0)), int(pspec.get('max', 10**6)))
                try:
                    w.setValue(int(value))
                except (TypeError, ValueError):
                    w.setValue(int(defaults.get(pname) or 0))
                getter = w.value
            w.setMaximumWidth(140)
            self.dr_param_widgets[pname] = getter
            form.addRow(pspec['label'] + ':', w)
        if 'n_components' in spec:
            warn = QLabel(
                "'%s' keeps every component, which is what makes PCA a plain "
                "rotation. Choosing fewer discards variance, and the first "
                "thing that usually goes is the rare particle types." % KEEP_ALL)
            warn.setWordWrap(True)
            warn.setStyleSheet("color:#B45309;font-size:10px;")
            form.addRow("", warn)

    def _collect_dr_params(self):
        """Return ``{param: value}`` for the current reduction's widgets."""
        return {p: get() for p, get in
                getattr(self, 'dr_param_widgets', {}).items()}

    def _sync_som_training(self, *_):
        """Enable only the settings the chosen SOM training reads.

        Under Batch the greyed Sigma box shows the width Batch starts from on
        the map size shown above it; the Sequential value is kept aside and
        put back when Sequential is chosen again.
        """
        batch = self.som_training.currentText().startswith('Batch')
        sigma = self.som_sigma
        if batch:
            if sigma.isEnabled():
                self._som_seq_sigma = sigma.value()
            sigma.blockSignals(True)
            sigma.setValue(som_batch_sigma(self.som_rows.value(), self.som_cols.value()))
            sigma.blockSignals(False)
        elif not sigma.isEnabled():
            sigma.setValue(self._som_seq_sigma)
        self.som_rounds.setEnabled(batch)
        for w in (sigma, self.som_lr, self.som_n_iter):
            w.setEnabled(not batch)

    def _som_is_auto(self):
        """Return True when the map size is chosen from the data."""
        return self.som_size.currentText().startswith('Auto')

    def _sync_som_size(self, *_):
        """Lock Grid rows and Grid cols while Map size is Auto, and say why.

        While Auto is chosen the two boxes show the size an Auto map gets on
        the current data, when that is known; the values typed for Manual are
        kept aside and put back when Manual is chosen again.
        """
        auto = self._som_is_auto()
        rows, cols = self.som_rows, self.som_cols
        if auto:
            if rows.isEnabled():
                self._som_manual = (rows.value(), cols.value())
            if self._som_shape:
                r, c, n = self._som_shape
                for box, v in ((rows, r), (cols, c)):
                    box.blockSignals(True)
                    box.setValue(int(v))
                    box.blockSignals(False)
                self.som_size_hint.setText(
                    f"For this data: {r} × {c} = {r * c:,} neurons ({n:,} particles)")
            else:
                self.som_size_hint.setText(
                    "Set from the data each time the map is trained (≈ 5·√n neurons)")
        else:
            if not rows.isEnabled():
                rows.setValue(self._som_manual[0])
                cols.setValue(self._som_manual[1])
            self.som_size_hint.setText("")
        rows.setEnabled(not auto)
        cols.setEnabled(not auto)
        self.som_size_hint.setVisible(auto)
        if hasattr(self, 'som_training'):
            self._sync_som_training()

    def collect(self) -> dict:
        """Collect all widget values into a configuration dictionary.

        Returns:
            dict: Updated configuration with every setting reflected from the
                current widget state; safe to pass directly to
                ``node.config.update()``.
        """
        out = dict(self._cfg)
        out['data_type_display'] = self.data_type.currentText()
        out['y_axis_unit'] = self.y_axis_unit.currentData()
        out['scaling'] = self.scaling.currentText()
        out['dim_reduction'] = self.dim_red.currentText()
        out['dim_reduction_params'] = self._collect_dr_params()
        out['filter_zeros'] = self.filter_zeros.isChecked()
        out['min_particle_type_count'] = self.min_type_count.value()
        out['min_clusters'] = self.min_k.value()
        out['max_clusters'] = self.max_k.value()
        out['auto_select_k'] = self.auto_k.isChecked()
        out['enabled_metrics'] = [m for m, cb in self.metric_cbs.items() if cb.isChecked()]
        out['bootstrap_n']    = self.bs_n.value()
        out['bootstrap_seed'] = self.bs_seed.value()

        selected = self.algo_combo.currentText()
        out['selected_algorithm'] = selected
        out['enabled_algorithms'] = [selected]

        out['kmeans_n_init']    = self.km_n_init.value()
        out['kmeans_max_iter']  = self.km_max_iter.value()
        out['kmeans_tol']       = self.km_tol.value()
        out['kmeans_algorithm'] = self.km_algorithm.currentText()

        out['hier_linkage']          = self.hier_linkage.currentText()
        out['hier_metric']           = self.hier_metric.currentText()

        out['dbscan_eps']         = self.dbscan_eps.value()
        out['dbscan_min_samples'] = self.dbscan_min_samp.value()
        out['dbscan_metric']      = self.dbscan_metric.currentText()
        out['dbscan_algorithm']   = self.dbscan_algorithm.currentText()
        out['dbscan_leaf_size']   = self.dbscan_leaf_size.value()

        out['spectral_n_neighbors'] = self.spec_n_neighbors.value()
        out['spectral_affinity']    = self.spec_affinity.currentText()
        out['spectral_gamma']         = self.spec_gamma.value()
        out['spectral_n_init']        = self.spec_n_init.value()
        out['spectral_assign_labels'] = self.spec_assign_labels.currentText()

        out['mbkm_n_init']      = self.mbkm_n_init.value()
        out['mbkm_batch_size']  = self.mbkm_batch.value()
        out['mbkm_max_iter']    = self.mbkm_max_iter.value()
        out['mbkm_max_no_improvement'] = self.mbkm_no_improve.value()
        out['mbkm_reassignment_ratio'] = self.mbkm_reassign.value()

        out['meanshift_auto_bw']      = self.ms_auto_bw.isChecked()
        out['meanshift_bandwidth']    = self.ms_bandwidth.value()
        out['meanshift_min_bin_freq'] = self.ms_min_bin_freq.value()
        out['meanshift_max_iter']     = self.ms_max_iter.value()
        out['meanshift_cluster_all']  = self.ms_cluster_all.isChecked()

        out['hdbscan_min_cluster_size'] = self.hdbscan_min_cluster.value()
        out['hdbscan_min_samples']      = self.hdbscan_min_samp.value()
        out['hdbscan_metric']           = self.hdbscan_metric.currentText()
        out['hdbscan_cluster_selection_method'] = self.hdbscan_selection.currentText()
        out['hdbscan_cluster_selection_epsilon'] = self.hdbscan_sel_eps.value()
        out['hdbscan_alpha']            = self.hdbscan_alpha.value()
        out['hdbscan_max_cluster_size'] = self.hdbscan_max_size.value()
        out['hdbscan_allow_single_cluster'] = self.hdbscan_single.isChecked()

        out['som_size']       = self.som_size.currentText()
        out['som_init']       = self.som_init.currentText()
        out['som_training']   = self.som_training.currentText()
        out['som_rounds']     = self.som_rounds.value()
        if self._som_is_auto():
            out['som_rows'], out['som_cols'] = self._som_manual
        else:
            out['som_rows']   = self.som_rows.value()
            out['som_cols']   = self.som_cols.value()
        out['som_sigma']      = (self._som_seq_sigma if not self.som_sigma.isEnabled()
                                 else self.som_sigma.value())
        out['som_lr']         = self.som_lr.value()
        out['som_n_iter']     = self.som_n_iter.value()
        out['som_final_algo']      = self.som_final_algo.currentText()

        out['birch_threshold']        = self.birch_threshold.value()
        out['birch_branching_factor'] = self.birch_branching.value()

        out['optics_min_samples']    = self.optics_min_samp.value()
        out['optics_metric']         = self.optics_metric.currentText()
        out['optics_cluster_method'] = self.optics_cluster_method.currentText()
        out['optics_xi']                     = self.optics_xi.value()
        out['optics_max_eps']                = self.optics_max_eps.value()
        out['optics_min_cluster_size']       = self.optics_min_cluster.value()
        out['optics_predecessor_correction'] = self.optics_pred_corr.isChecked()

        out['gmm_covariance_type'] = self.gmm_cov.currentText()
        out['gmm_n_init']      = self.gmm_n_init.value()
        out['gmm_init_params'] = self.gmm_init_params.currentText()
        out['gmm_tol']         = self.gmm_tol.value()
        out['gmm_reg_covar']   = self.gmm_reg_covar.value()

        return out


def _font_scale(cfg, role='label'):
    """Return a (FontProperties, color) pair scaled for a given text role.

    All figure text derives its family, style, weight and color from the user's
    font settings via :func:`make_font_properties`.  This helper additionally
    applies a consistent *relative* size offset per role so the visual
    hierarchy (title > label > tick/legend > cell) scales proportionally with
    the chosen base size.  For example, at base size 12 the legend renders at
    10; at base size 16 it renders at 14.

    Role offsets (relative to the base size, floored so text never vanishes):
        * ``'title'``  → base + 1, bold
        * ``'label'``  → base + 0
        * ``'tick'``   → base - 2
        * ``'legend'`` → base - 3
        * ``'annot'``  → base - 2
        * ``'cell'``   → base - 5

    Args:
        cfg (dict): Configuration dictionary providing font settings.
        role (str): One of ``'title'``, ``'label'``, ``'tick'``, ``'legend'``,
            ``'annot'`` or ``'cell'``.

    Returns:
        tuple[matplotlib.font_manager.FontProperties, str]: A freshly-copied
            FontProperties sized for the role, and the text color string.
    """
    offsets = {'title': 1, 'label': 0, 'tick': -2,
               'legend': -3, 'annot': -2, 'cell': -5}
    floors = {'title': 8, 'label': 7, 'tick': 6,
              'legend': 6, 'annot': 6, 'cell': 5}
    fp = make_font_properties(cfg).copy()
    fc = get_font_config(cfg)
    family = fp.get_family()
    family = list(family) if isinstance(family, (list, tuple)) else [family]
    if 'DejaVu Sans' not in family:
        fp.set_family(family + ['DejaVu Sans'])
    base = fp.get_size_in_points() or fc['size']
    fp.set_size(max(base + offsets.get(role, 0), floors.get(role, 6)))
    if role == 'title':
        fp.set_weight('bold')
    return fp, _text_color(cfg)


def _text_color(cfg):
    """Resolve the colour for figure text in a theme-consistent way.

    The user's explicit font colour (``font_color``) always wins. When it is
    left at the default black (``#000000``) — i.e. the user never overrode it —
    the active theme's text colour is used instead, so titles, labels, ticks
    and annotations read correctly in both light and dark mode across every
    figure in the dialog.

    Args:
        cfg (dict): Configuration dictionary.

    Returns:
        str: Hex colour string for figure text.
    """
    fc = get_font_config(cfg)
    user_col = (fc.get('color') or '').strip().lower()
    if user_col not in ('', '#000000', '#000', 'black'):
        return fc['color']
    return _plot_theme(cfg)['text']


def _muted_color(cfg):
    """Theme-aware muted colour for placeholder / empty-state text."""
    pal = cfg.get('_theme') or _current_plot_palette()
    return pal.get('text_muted', '#64748B')


def _empty_message(ax, cfg, text):
    """Draw a centered, theme- and font-consistent placeholder message.

    Used for empty/no-data states so they share the same font family and a
    legible muted colour across every figure instead of a bare hardcoded
    ``fontsize`` + grey.

    Args:
        ax (matplotlib.axes.Axes): Target axes.
        cfg (dict): Configuration dictionary.
        text (str): Message to display.
    """
    fp_lbl, _ = _font_scale(cfg, 'label')
    ax.text(0.5, 0.5, text, ha='center', va='center',
            transform=ax.transAxes,
            fontproperties=fp_lbl, color=_muted_color(cfg))


def _plot_theme(cfg):
    """Return plot colours (face, grid, text) for the active theme.

    Reads the palette stashed in ``cfg['_theme']`` by the dialog's
    ``_apply_theme``; falls back to light-mode values when absent (e.g. when a
    figure is drawn before the theme is applied or outside the dialog).

    Args:
        cfg (dict): Configuration dictionary.

    Returns:
        dict: Keys ``face``, ``grid``, ``text``, ``dark`` (bool).
    """
    pal = cfg.get('_theme') or _current_plot_palette()
    return {
        'face': pal.get('plot_face', '#FAFAFA'),
        'grid': pal.get('grid', '#CBD5E1'),
        'text': pal.get('text', '#1E293B'),
        'border': pal.get('border_str', '#CBD5E1'),
        'dark': bool(pal.get('dark', cfg.get('_dark', False))),
    }


def _bar_edge(cfg):
    """Return the colour that separates neighbouring bars: the plot background.

    White edges glow on a dark plot, so bars are outlined in the plot's own
    face colour instead, which reads as a thin gap in both themes.
    """
    return _plot_theme(cfg)['face']


def _style_ax(ax, cfg, xlabel='', ylabel='', title=''):
    """Apply consistent visual styling to a matplotlib Axes.

    Args:
        ax (matplotlib.axes.Axes): Target axes to style.
        cfg (dict): Configuration dictionary providing font settings.
        xlabel (str): X-axis label text; omitted when empty.
        ylabel (str): Y-axis label text; omitted when empty.
        title (str): Axes title text; omitted when empty.
    """
    th = _plot_theme(cfg)
    fp_lbl, _ = _font_scale(cfg, 'label')
    fp_title, _ = _font_scale(cfg, 'title')
    fp_tick, _ = _font_scale(cfg, 'tick')
    col = th['text']
    ax.set_facecolor(th['face'])
    ax.grid(True, alpha=0.25, linewidth=0.5, color=th['grid'])
    for spine in ax.spines.values():
        spine.set_color(th['border'])
        spine.set_linewidth(0.8)
    if xlabel:
        ax.set_xlabel(units.relabel(xlabel), fontproperties=fp_lbl, color=col)
    if ylabel:
        ax.set_ylabel(units.relabel(ylabel), fontproperties=fp_lbl, color=col)
    if title:
        ax.set_title(title, fontproperties=fp_title, color=col, pad=10)
    ax.tick_params(labelsize=fp_tick.get_size_in_points(), colors=col)
    for lab in (*ax.get_xticklabels(), *ax.get_yticklabels()):
        lab.set_fontproperties(fp_tick)
        lab.set_color(col)


_ELEMENT_PALETTE = [
    '#2563EB', '#DC2626', '#16A34A', '#D97706', '#7C3AED',
    '#0891B2', '#DB2777', '#65A30D', '#EA580C', '#4F46E5',
    '#0D9488', '#C026D3', '#CA8A04', '#E11D48', '#2DD4BF',
    '#6366F1', '#F59E0B', '#10B981', '#EF4444', '#8B5CF6',
    '#0EA5E9', '#A855F7', '#F97316', '#84CC16', '#06B6D4',
]


def _element_color(element, all_elements_sorted):
    """Return a deterministic colour for an element symbol.

    The palette index is the element's position in the mass-sorted list, so
    the same symbol always maps to the same colour within a given dataset.
    That keeps the strip legend and the right-side panel visually
    consistent across re-draws.

    Args:
        element (str): Element symbol to look up.
        all_elements_sorted (list[str]): Full element list sorted by mass.
    Returns:
        str: Hex colour string from ``_ELEMENT_PALETTE``.
    """
    try:
        idx = all_elements_sorted.index(element)
    except ValueError:
        _itk_log.exception("Handled exception in _element_color")

        idx = abs(hash(element)) % len(_ELEMENT_PALETTE)
    return _ELEMENT_PALETTE[idx % len(_ELEMENT_PALETTE)]


def _cluster_label_short(cid):
    """Return a user-facing display tag for a cluster ID.

    sklearn returns 0-indexed labels; displayed labels are shifted by +1 so
    the first cluster reads C1. Noise (label -1) renders as 'Noise'. Internal
    dict keys and label arrays stay 0-based — this only affects what the user sees. Noise
    (label -1, from the density-based algorithms) renders as 'Noise'.

    Args:
        cid (int | str): Internal cluster identifier.
    Returns:
        str: Display label such as 'C1', 'C2', or 'Noise'.
    """
    try:
        c = int(cid)
    except (TypeError, ValueError):
        _itk_log.exception("Handled exception in _cluster_label_short")
        return f'C{cid}'
    return 'Noise' if c < 0 else f'C{c + 1}'


def _cluster_per_ml_value(cd, input_data):
    """Convert a cluster's particle count to particles per mL.

    Uses the per-sample breakdown when available (multi-sample input) so each
    sample's particles are scaled by its own transport factor, mirroring the
    heatmap convention. Falls back to ``particle_count`` times the single
    sample factor otherwise.

    Args:
        cd (dict): Cluster characterisation dict (holds ``particle_count`` and
            optionally ``sample_breakdown``).
        input_data (dict | None): Node input payload carrying concentration
            metadata.

    Returns:
        float: Concentration in particles per mL for this cluster.
    """
    meta = (input_data or {}).get('concentration_meta', {})
    breakdown = cd.get('sample_breakdown') or {}
    if isinstance(meta, dict) and len(breakdown) > 1:
        total = 0.0
        for sname, info in breakdown.items():
            total += int(info.get('count', 0)) * per_ml_factor(input_data, str(sname))
        return total
    single_key = None
    if isinstance(meta, dict) and len(meta) == 1:
        single_key = next(iter(meta))
    elif isinstance(meta, dict) and len(breakdown) == 1:
        single_key = next(iter(breakdown))
    return int(cd.get('particle_count', 0)) * per_ml_factor(input_data, single_key)


def _cluster_size_str(cd, cfg, input_data, renderer=Renderer.MATHTEXT):
    """Return the size annotation for a cluster honouring the y-axis unit.

    When the per-mL unit is active a transport-scaled concentration string is
    returned; otherwise the plain comma-grouped particle count is returned.

    Args:
        cd (dict): Cluster characterisation dict.
        cfg (dict): Plot configuration.
        input_data (dict | None): Node input payload.
        renderer (Renderer): Renderer for the per-mL formatter.

    Returns:
        str: Formatted size string (no surrounding parentheses).
    """
    if per_ml_active(cfg, input_data):
        return format_per_ml(_cluster_per_ml_value(cd, input_data), renderer, cfg)
    return f"{int(cd.get('particle_count', 0)):,}"


def _build_cluster_label(cd, threshold_pct=0.1, max_elems=5, include_count=True,
                         label_mode='Symbol', cfg=None, input_data=None):
    """Build a "Fe, O, Si (1,234)" style row label from a cluster's
    characterisation dict, honouring the user's threshold + cap settings.

    Uses ``composition`` (already sorted descending) if present, else
    falls back to ``dominant_elements``. Caps the element list so a really
    mixed cluster doesn't produce a 12-element label that breaks the axis.

    Args:
        include_count: When False, returns the bare element signature with no
            trailing "(count)". The heatmap renderer appends the count itself,
            so the count-free form avoids a doubled "(245) (245)" label.
        label_mode: Element label style ('Symbol' | 'Mass + Symbol' |
            'Atomic Notation'). Applied to every element token so the row
            labels match the rest of the figures.
    

    Returns:
        str: Formatted label such as ``'Fe, O, Si (1,234)'``.
    """
    sig = cd.get('composition') or []
    keep = [e for e, p in sig if p >= threshold_pct]
    if not keep:
        dom = cd.get('dominant_elements') or []
        keep = [e for e, _ in dom[:1]] or ['?']
    ellipsis = len(keep) > max_elems
    if ellipsis:
        keep = keep[:max_elems]
    disp = [format_element_label(e, label_mode, Renderer.MATHTEXT) for e in keep]
    if ellipsis:
        disp.append('…')
    sig_str = ', '.join(disp)
    if not include_count:
        return sig_str
    if cfg is not None and per_ml_active(cfg, input_data):
        return f"{sig_str} ({_cluster_size_str(cd, cfg, input_data)})"
    n = cd.get('particle_count', 0)
    return f"{sig_str} ({n:,})"


def _cluster_primary(cd):
    """Return the primary dominant element of a cluster.

    Args:
        cd (dict): Cluster characterisation dict.

    Returns:
        str: Element symbol of the most dominant element, or '?' when none
            is available.
    """
    dom = cd.get('dominant_elements') or []
    if dom:
        return dom[0][0]
    sig = cd.get('composition') or []
    if sig:
        return sig[0][0]
    return '?'


def _order_clusters(char_for_algo, group_by_dominant=True):
    """Return cluster IDs in display order.

    With ``group_by_dominant=True`` (default), clusters sharing the same
    primary dominant element are placed adjacent (Fe-block, then Ti-block,
    etc.); within a group, sorted by particle count descending. Returns
    a list of ``(cid, primary_elem)`` tuples so the caller can insert
    small visual gaps between groups.
    

    Args:
        char_for_algo (dict): ``{cluster_id: characterisation_dict}`` for one
            algorithm.
        group_by_dominant (bool): Whether to group by primary element.

    Returns:
        list[tuple[int, str]]: Ordered ``(cluster_id, primary_element)`` pairs.
    """
    items = list(char_for_algo.items())
    if not group_by_dominant:
        items.sort(key=lambda kv: kv[1].get('particle_count', 0), reverse=True)
        return [(cid, _cluster_primary(cd)) for cid, cd in items]

    buckets = {}
    for cid, cd in items:
        buckets.setdefault(_cluster_primary(cd), []).append((cid, cd))
    bucket_totals = {
        elem: sum(cd.get('particle_count', 0) for _, cd in lst)
        for elem, lst in buckets.items()
    }
    out = []
    for elem in sorted(buckets, key=lambda e: bucket_totals[e], reverse=True):
        lst = sorted(buckets[elem],
                     key=lambda kv: kv[1].get('particle_count', 0),
                     reverse=True)
        for cid, cd in lst:
            out.append((cid, elem))
    return out


def _build_sample_data_from_characterisation(char_for_algo, elements,
                                             threshold_pct=0.1,
                                             max_elems=5,
                                             group_by_dominant=True,
                                             label_mode='Symbol',
                                             input_data=None):
    """Synthesise a ``sample_data`` dict from per-cluster characterisation data.

    Each cluster becomes one row in the heatmap. The row's ``total_values``
    carries the per-element mean wrapped in a single-element list so that
    ``draw_combinations_heatmap``'s internal ``np.mean(vals)`` collapses
    back to the original mean.

    Args:
        char_for_algo (dict): ``{cluster_id: characterisation_dict}`` for one
            algorithm.
        elements (list[str]): Full element list used as heatmap columns.
        threshold_pct (float): Minimum percentage threshold for row labels.
        max_elems (int): Maximum elements shown per row label.
        group_by_dominant (bool): Whether to group rows by primary element.
        label_mode (str): Element label style for row label tokens.

    Returns:
        dict: Mapping of row label strings to dicts with keys ``count``,
            ``particle_count``, and ``total_values``.
    """
    ordered = _order_clusters(char_for_algo, group_by_dominant=group_by_dominant)
    out = {}
    for cid, _primary in ordered:
        cd = char_for_algo[cid]

        label = _build_cluster_label(cd, threshold_pct, max_elems,
                                     include_count=False,
                                     label_mode=label_mode)

        if label in out:
            label = f"{label} #{cid}"
        total_values = {}
        estats = cd.get('element_stats', {})
        for el in elements:
            mean = estats.get(el, {}).get('mean', 0)
            if mean and mean > 0:
                total_values[el] = [float(mean)]
        out[label] = {
            'count': cd.get('particle_count', 0),
            'particle_count': cd.get('particle_count', 0),
            'pml': _cluster_per_ml_value(cd, input_data),
            'total_values': total_values,
        }
    return out


def _draw_composition_strips(ax, char_for_algo, elements, cfg,
                              algo_name='', input_data=None):
    """Draw one horizontal stacked bar per cluster showing mass composition.

    Each bar is normalised to 100% so segment widths read as composition
    proportions. Rows are grouped by primary dominant element with a small
    visual gap between groups when ``overview_group_by_dominant`` is enabled.

    Args:
        ax (matplotlib.axes.Axes): Target axes.
        char_for_algo (dict): ``{cluster_id: characterisation_dict}`` for one
            algorithm.
        elements (list[str]): Element list; used for colour assignment.
        cfg (dict): Configuration dictionary.
        algo_name (str): Algorithm name appended to the axes title.
    """
    threshold = cfg.get('display_min_pct', 1.0)
    max_elems = int(cfg.get('display_max_isotopes', 4))
    group = cfg.get('overview_group_by_dominant', True)
    fp_title, col = _font_scale(cfg, 'title')
    fp_lbl, _ = _font_scale(cfg, 'label')
    fp_tick, _ = _font_scale(cfg, 'tick')
    fp_legend, _ = _font_scale(cfg, 'legend')
    fp_cell, _ = _font_scale(cfg, 'cell')

    lm = cfg.get('label_mode', cfg.get('overview_label_mode', 'Symbol'))

    ordered = _order_clusters(char_for_algo, group_by_dominant=group)
    if not ordered:
        ax.text(0.5, 0.5, 'No clusters to display',
                ha='center', va='center', transform=ax.transAxes,
                fontproperties=fp_lbl, color=_muted_color(cfg))
        return

    sorted_elements = sort_elements_by_mass(list(elements))

    y_pos = []
    labels = []
    primaries = []
    prev = None
    cursor = 0.0
    for cid, primary in ordered:
        if prev is not None and primary != prev and group:
            cursor += 0.5
        cd = char_for_algo[cid]
        y_pos.append(cursor)
        labels.append(_build_cluster_label(
            cd, threshold, max_elems,
            label_mode=cfg.get('label_mode',
                               cfg.get('overview_label_mode', 'Symbol')),
            cfg=cfg, input_data=input_data))
        primaries.append(primary)
        cursor += 1.0
        prev = primary

    rendered_elements = set()
    for (cid, _), y in zip(ordered, y_pos):
        cd = char_for_algo[cid]

        estats = cd.get('element_stats') or {}
        raw = {e: float(estats.get(e, {}).get('mean', 0.0) or 0.0)
               for e in sorted_elements}
        raw_total = sum(v for v in raw.values() if v > 0)
        if raw_total > 0:
            pcts = {e: (v / raw_total * 100.0) for e, v in raw.items() if v > 0}
        else:
            pcts = cd.get('element_pcts') or {}

        ordered_pcts = [(e, pcts.get(e, 0.0)) for e in sorted_elements
                        if pcts.get(e, 0.0) > 0]
    
        kept = [(e, p) for e, p in ordered_pcts if p >= threshold]
        if not kept and ordered_pcts:
            kept = ordered_pcts[:1]
        total = sum(p for _, p in kept) or 1.0
        kept = [(e, p / total * 100.0) for e, p in kept]

        left = 0.0
        for elem, pct in kept:
            color = _element_color(elem, sorted_elements)
            ax.barh(y, pct, left=left, height=0.85, color=color,
                    edgecolor=_bar_edge(cfg), linewidth=0.6)
            rendered_elements.add(elem)

            if pct >= 8:
                t = ax.text(left + pct / 2, y,
                            format_element_label(elem, lm, Renderer.MATHTEXT),
                            ha='center', va='center',
                            color='white', fontproperties=fp_cell)
                t.set_fontweight('bold')
            left += pct

    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, color=col)
    for lab in ax.get_yticklabels():
        lab.set_fontproperties(fp_tick)
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_xticklabels(['0%', '25%', '50%', '75%', '100%'], color=col)
    for lab in ax.get_xticklabels():
        lab.set_fontproperties(fp_tick)
    dt_label = cfg.get('data_type_display', 'Counts')
    ax.set_xlabel(f'Composition (% of cluster {dt_label.lower()})',
                  fontproperties=fp_lbl, color=col)
    for spine in ('top', 'right'):
        ax.spines[spine].set_visible(False)
    ax.grid(axis='x', alpha=0.25, linewidth=0.5, color=_plot_theme(cfg)['grid'])
    ax.set_axisbelow(True)
    ax.tick_params(colors=col)

    legend_elems = [e for e in sorted_elements if e in rendered_elements]
    if legend_elems:
        from matplotlib.patches import Patch
        handles = [Patch(facecolor=_element_color(e, sorted_elements),
                         edgecolor=_bar_edge(cfg),
                         label=format_element_label(e, lm,
                                                    Renderer.MATHTEXT))
                   for e in legend_elems]
        ax.legend(handles=handles,
                  loc='lower center',
                  bbox_to_anchor=(0.5, 1.0),
                  ncol=min(len(handles), 12),
                  frameon=False,
                  prop=fp_legend,
                  labelcolor=col,
                  handlelength=1.0,
                  handletextpad=0.5,
                  columnspacing=1.2,
                  borderaxespad=0.3)


def _draw_sample_share_strip(ax, char_for_algo, sample_names, cfg,
                              group_by_dominant=True):
    """Draw a per-cluster sample-fraction strip for multi-sample input.

    Each horizontal bar represents one cluster; segments are coloured by
    source sample and widths represent the fraction of particles from each
    sample. Rows are aligned with ``_draw_composition_strips``.

    Args:
        ax (matplotlib.axes.Axes): Target axes (right panel).
        char_for_algo (dict): ``{cluster_id: characterisation_dict}`` for one
            algorithm.
        sample_names (list[str]): Ordered list of sample identifiers.
        cfg (dict): Configuration dictionary.
        group_by_dominant (bool): Whether to apply the same group gaps as
            the left strip panel.
    """
    fp_title, col = _font_scale(cfg, 'title')
    fp_tick, _ = _font_scale(cfg, 'tick')
    fp_legend, _ = _font_scale(cfg, 'legend')
    ordered = _order_clusters(char_for_algo,
                              group_by_dominant=group_by_dominant)


    sample_colors = {sn: DEFAULT_SAMPLE_COLORS[i % len(DEFAULT_SAMPLE_COLORS)]
                     for i, sn in enumerate(sample_names)}

    y_pos = []
    prev = None
    cursor = 0.0
    for cid, primary in ordered:
        if prev is not None and primary != prev and group_by_dominant:
            cursor += 0.5
        y_pos.append(cursor)
        cursor += 1.0
        prev = primary

    for (cid, _), y in zip(ordered, y_pos):
        cd = char_for_algo[cid]
        breakdown = cd.get('sample_breakdown') or {}
        total = sum(d.get('count', 0) for d in breakdown.values()) or 1
        left = 0.0
        for sn in sample_names:
            d = breakdown.get(sn) or breakdown.get(str(sn)) or {}
            frac = d.get('count', 0) / total * 100.0
            if frac <= 0:
                continue
            ax.barh(y, frac, left=left, height=0.85,
                    color=sample_colors[sn], edgecolor=_bar_edge(cfg),
                    linewidth=0.6)
            left += frac

    ax.set_yticks([])
    ax.set_xlim(0, 100)
    ax.set_xticks([0, 50, 100])
    ax.set_xticklabels(['0%', '50%', '100%'], color=col)
    for lab in ax.get_xticklabels():
        lab.set_fontproperties(fp_tick)
    ax.set_title('Sample share', fontproperties=fp_title, color=col, pad=10)
    ax.tick_params(colors=col)
    ax.invert_yaxis()
    for spine in ('top', 'right', 'left'):
        ax.spines[spine].set_visible(False)
    ax.grid(axis='x', alpha=0.25, linewidth=0.5, color=_plot_theme(cfg)['grid'])
    ax.set_axisbelow(True)

    from matplotlib.patches import Patch
    handles = [Patch(facecolor=sample_colors[sn], edgecolor=_bar_edge(cfg), label=sn)
               for sn in sample_names]
    ax.legend(handles=handles, loc='upper center',
              bbox_to_anchor=(0.5, -0.12),
              ncol=min(len(handles), 3), frameon=False,
              prop=fp_legend, labelcolor=col)


def _draw_detection_panel(ax, char_for_algo, selected_elements, cfg,
                           group_by_dominant=True, input_data=None):
    """Draw per-cluster real detection counts for selected elements.

    For each cluster, shows ``particle_count × frequency[elem]`` — the
    number of particles where ``elem`` was actually detected. Falls back
    to a plain cluster-size bar when no elements are selected.

    Args:
        ax (matplotlib.axes.Axes): Target axes (right panel).
        char_for_algo (dict): ``{cluster_id: characterisation_dict}`` for one
            algorithm.
        selected_elements (list[str]): Elements to validate; empty list
            triggers the cluster-size fallback.
        cfg (dict): Configuration dictionary.
        group_by_dominant (bool): Whether to apply group gaps matching
            the left strip panel.
    """
    fp_title, col = _font_scale(cfg, 'title')
    fp_lbl, _ = _font_scale(cfg, 'label')
    fp_annot, _ = _font_scale(cfg, 'annot')
    metric = cfg.get('overview_panel_metric', 'Detections')
    ordered = _order_clusters(char_for_algo,
                              group_by_dominant=group_by_dominant)
    sel = list(selected_elements or [])

    y_pos = []
    prev = None
    cursor = 0.0
    for cid, primary in ordered:
        if prev is not None and primary != prev and group_by_dominant:
            cursor += 0.5
        y_pos.append(cursor)
        cursor += 1.0
        prev = primary

    per_ml = per_ml_active(cfg, input_data)
    if not sel:
        sizes = [(_cluster_per_ml_value(char_for_algo[cid], input_data)
                  if per_ml else char_for_algo[cid].get('particle_count', 0))
                 for cid, _ in ordered]
        all_elements = sorted({
            _cluster_primary(char_for_algo[cid]) for cid, _ in ordered
        })
        for (cid, _), y, sz in zip(ordered, y_pos, sizes):
            primary = _cluster_primary(char_for_algo[cid])
            color = _element_color(primary, all_elements) if primary != '?' else '#94A3B8'
            ax.barh(y, sz, left=0, height=0.85, color=color,
                    edgecolor=_bar_edge(cfg), linewidth=0.6)
            txt = (format_per_ml(sz, Renderer.MATHTEXT, cfg) if per_ml
                   else f'{sz:,}')
            ax.text(sz, y, f' {txt}', va='center', ha='left',
                    fontproperties=fp_annot, color=col)
        ax.set_yticks([])
        ax.set_xlabel('Particles/mL' if per_ml else 'Particle count',
                      fontproperties=fp_lbl, color=col)
        ax.set_title('Cluster sizes', fontproperties=fp_title, color=col, pad=10)
        ax.tick_params(colors=col)
        if sizes:
            ax.set_xlim(0, max(sizes) * 1.18)
        ax.invert_yaxis()
        for spine in ('top', 'right', 'left'):
            ax.spines[spine].set_visible(False)
        ax.grid(axis='x', alpha=0.25, linewidth=0.5, color=_plot_theme(cfg)['grid'])
        ax.set_axisbelow(True)
        return

    sorted_elements = sort_elements_by_mass(sel)
    n_sel = len(sorted_elements)
    bar_h = 0.85 / max(n_sel, 1)

    is_pct = metric == 'Detections %'
    is_mean = metric == 'Mean'

    max_val = 0.0
    for (cid, _), y in zip(ordered, y_pos):
        cd = char_for_algo[cid]
        n = cd.get('particle_count', 0)
        n_scaled = _cluster_per_ml_value(cd, input_data) if per_ml else n
        estats = cd.get('element_stats', {})
        for i, elem in enumerate(sorted_elements):
            es = estats.get(elem, {})
            freq = es.get('frequency', 0.0)
            mean = es.get('mean', 0.0)
            if is_pct:
                value = freq * 100.0
            elif is_mean:
                value = mean
            else:
                value = freq * n_scaled
            max_val = max(max_val, value)
            color = _element_color(elem, sorted_elements)
            yi = y - 0.425 + (i + 0.5) * bar_h
            ax.barh(yi, value, left=0, height=bar_h * 0.92, color=color,
                    edgecolor=_bar_edge(cfg), linewidth=0.4)

            if value > 0:
                sym = format_element_label(
                    elem,
                    cfg.get('label_mode',
                            cfg.get('overview_label_mode', 'Symbol')),
                    Renderer.MATHTEXT)
                if is_pct:
                    vtxt = f'{value:.1f}%'
                elif is_mean:
                    vtxt = f'{value:.2f}'
                elif per_ml:
                    vtxt = format_per_ml(value, Renderer.MATHTEXT, cfg)
                else:
                    vtxt = f'{int(round(value)):,}'
                ax.text(value, yi, f'  {sym} ({vtxt})', va='center', ha='left',
                        fontproperties=fp_annot, color=col)

    ax.set_yticks([])
    if is_pct:
        ax.set_xlabel('Detection frequency (%)',
                      fontproperties=fp_lbl, color=col)
        ax.set_xlim(0, 125)
    elif is_mean:
        ax.set_xlabel('Mean per particle',
                      fontproperties=fp_lbl, color=col)
        if max_val > 0:
            ax.set_xlim(0, max_val * 1.30)
    else:
        ax.set_xlabel('Detected particles/mL' if per_ml else 'Detected particles',
                      fontproperties=fp_lbl, color=col)
        if max_val > 0:
            ax.set_xlim(0, max_val * 1.30)
    ax.set_title('Real detections', fontproperties=fp_title, color=col, pad=10)
    ax.tick_params(colors=col)
    ax.invert_yaxis()
    for spine in ('top', 'right', 'left'):
        ax.spines[spine].set_visible(False)
    ax.grid(axis='x', alpha=0.25, linewidth=0.5, color=_plot_theme(cfg)['grid'])
    ax.set_axisbelow(True)


_METRIC_CHIP = {'Silhouette': 'Sil', 'Calinski-Harabasz': 'CH', 'Davies-Bouldin': 'DB',
                'S_Dbw': 'S_Dbw', 'Xie-Beni': 'XB', 'PBM': 'PBM', 'Dunn-Sym': 'Dunn',
                'C-index': 'C-idx'}
"""Short metric names for the toolbar chips when more than three metrics are on."""

_METRIC_LINE_COLORS = ['#2563EB', '#E67E22', '#16A085', '#9333EA',
                       '#DC2626', '#0891B2', '#CA8A04', '#DB2777']
_METRIC_SHORT = {'Calinski-Harabasz': 'Calinski-H.', 'Davies-Bouldin': 'Davies-B.'}


def _eval_font(cfg, role, scale=0.82, bold=False):
    """Return a font for the ① Evaluation summary, a little smaller than other figures.

    The summary packs a card, a heatmap and one chart per metric into one
    figure, so its text uses the user's font settings at ``scale`` of their
    usual size.

    Args:
        cfg (dict): Node configuration with the font settings.
        role (str): A role accepted by :func:`_font_scale`.
        scale (float): Size factor.
        bold (bool): Use a bold weight.

    Returns:
        matplotlib.font_manager.FontProperties: The font.
    """
    fp = _font_scale(cfg, role)[0].copy()
    fp.set_size(max(fp.get_size_in_points() * scale, 6.5))
    if bold:
        fp.set_weight('bold')
    return fp


def _style_eval_ax(ax, cfg, title='', xlabel=''):
    """Style one ① Evaluation chart with the summary's smaller fonts."""
    _style_ax(ax, cfg)
    th = _plot_theme(cfg)
    tick = _eval_font(cfg, 'tick')
    for lab in (*ax.get_xticklabels(), *ax.get_yticklabels()):
        lab.set_fontproperties(tick)
    ax.tick_params(labelsize=tick.get_size_in_points(), colors=th['text'])
    if xlabel:
        ax.set_xlabel(xlabel, fontproperties=_eval_font(cfg, 'label'), color=th['text'])
    if title:
        ax.set_title(title, fontproperties=_eval_font(cfg, 'label', bold=True),
                     color=th['text'], loc='left', pad=6)


def _compact_number(x, _pos=None):
    """Format an axis value briefly: 6,072 → 6.1k, 1.5e7 → 15M."""
    a = abs(x)
    if a >= 1e6:
        return f"{x / 1e6:.3g}M"
    if a >= 1e4:
        return f"{x / 1e3:.3g}k"
    if a >= 1e3:
        return f"{x:,.0f}"
    return f"{x:.3g}"


def _k_text(ks):
    """Describe one or more candidate K values: ``5``, ``4 or 5``, ``2, 3 or 5``, ``3–9``."""
    ks = sorted(set(int(k) for k in ks))
    if not ks:
        return '—'
    if len(ks) == 1:
        return str(ks[0])
    if len(ks) <= 3:
        return ', '.join(str(k) for k in ks[:-1]) + f" or {ks[-1]}"
    return f"{ks[0]}–{ks[-1]}"


def _scaled_better_up(scores, metric):
    """Rescale a metric curve to 0–1 with 1 at its best value.

    Args:
        scores (list[float]): The metric at each K.
        metric (str): Metric name, for its direction.

    Returns:
        np.ndarray: Values in [0, 1]; NaN where the score is not finite, and
            0.5 everywhere when the curve is flat.
    """
    v = np.asarray(scores, dtype=float)
    if METRIC_REGISTRY[metric]['direction'] == 'min':
        v = -v
    ok = np.isfinite(v)
    out = np.full(v.shape, np.nan)
    if not ok.any():
        return out
    lo, hi = np.nanmin(v[ok]), np.nanmax(v[ok])
    out[ok] = 0.5 if hi - lo <= 1e-12 else (v[ok] - lo) / (hi - lo)
    return out


def _eval_rows(eval_results, algos, metrics):
    """Return ``[(algo, metric, k_values, scores)]`` for curves with data."""
    rows = []
    for algo in algos:
        res = eval_results.get(algo, {})
        k_vals = list(res.get('k_values', []))
        for metric in metrics:
            scores = res.get(METRIC_REGISTRY[metric]['key'], [])
            if k_vals and scores and len(scores) == len(k_vals):
                rows.append((algo, metric, k_vals, list(scores)))
    return rows


def _draw_k_card(ax, cfg, pal, metrics, optimal_per_metric, optimal_k,
                 selected_metric, k_rule, bootstrap_stability, scope=None):
    """Draw the "Metrics suggest" card: candidate K, each metric's pick, the K in use.

    Args:
        scope (str or None): An algorithm name when the card shows only that
            algorithm's picks; None when it shows the picks voted across all
            algorithms.
    """
    from matplotlib.patches import FancyBboxPatch
    ax.set_axis_off()
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    accent = pal.get('accent', '#2563EB')
    text = pal.get('text', '#1E293B')
    muted = pal.get('text_muted', '#64748B')
    ax.add_patch(FancyBboxPatch((0.01, 0.01), 0.98, 0.98,
                                boxstyle='round,pad=0,rounding_size=0.03',
                                transform=ax.transAxes, fc=pal.get('plot_bg', '#FFFFFF'),
                                ec=accent, lw=1.4, clip_on=False))
    fp_label = _eval_font(cfg, 'label')
    fp_small = _eval_font(cfg, 'legend', 0.9)
    big = _eval_font(cfg, 'title', 1.9, bold=True)
    picks = {m: optimal_per_metric[m] for m in metrics if m in (optimal_per_metric or {})}
    ax.text(0.07, 0.92, f"Metrics suggest{f' for {scope}' if scope else ''}",
            fontproperties=fp_label, color=muted, va='top', transform=ax.transAxes)
    ax.text(0.07, 0.80, f"K = {_k_text(picks.values())}", fontproperties=big,
            color=accent, va='top', transform=ax.transAxes)
    agree = len(set(picks.values()))
    note = ('all metrics agree' if agree == 1 and picks
            else f"{len(picks)} metrics, {agree} answers" if picks else 'no metric could pick')
    ax.text(0.07, 0.63, note, fontproperties=fp_small, color=muted, va='top',
            transform=ax.transAxes)
    y = 0.54
    if len(picks) > 4:
        rows = []
        for k in sorted(set(picks.values())):
            names = [_METRIC_CHIP.get(m, m) for m, v in picks.items() if v == k]
            rows.append((', '.join(names), k))
    else:
        rows = [(f"{_METRIC_SHORT.get(m, m)} · {_rule_words(m, k_rule)}", k)
                for m, k in picks.items()]
    step = min(0.075, 0.24 / max(len(rows), 1))
    for label, k in rows:
        bold = fp_small.copy()
        if optimal_k is not None and k == optimal_k:
            bold.set_weight('bold')
        ax.text(0.07, y, label, fontproperties=fp_small, color=text, va='top',
                transform=ax.transAxes)
        ax.text(0.93, y, f"K = {k}", fontproperties=bold, color=text, va='top',
                ha='right', transform=ax.transAxes)
        y -= step
    if optimal_k is not None:
        used = f"② Cluster uses K = {optimal_k}"
        if selected_metric and picks.get(selected_metric) == optimal_k:
            used += f" ({_METRIC_SHORT.get(selected_metric, selected_metric)})"
        bold = fp_small.copy()
        bold.set_weight('bold')
        ax.text(0.07, 0.27, used, fontproperties=bold, color=text, va='top',
                transform=ax.transAxes)
    stab = (bootstrap_stability or {}).get(selected_metric) if selected_metric else None
    if stab and stab.get('n'):
        hint = (f"Bootstrap: K = {stab['mode_k']} in {stab['mode_frac']:.0%} "
                f"of {stab['n']} resamples")
    elif agree > 1:
        hint = 'They disagree: Bootstrap K shows\nwhich K is more stable'
    else:
        hint = 'Click a point or a column\nto use another K'
    ax.text(0.07, 0.17, hint, fontproperties=fp_small, color=muted, va='top',
            transform=ax.transAxes, linespacing=1.3)


def _draw_k_heatmap(fig, spec, cfg, pal, rows, picks, used_k, k_rule):
    """Draw every algorithm × metric as a row coloured from worst to best, plus a vote row."""
    from matplotlib.colors import LinearSegmentedColormap
    from matplotlib.patches import Rectangle
    all_k = sorted({k for _, _, ks, _ in rows for k in ks})
    grid = np.full((len(rows), len(all_k)), np.nan)
    stars = []
    for r, (algo, metric, ks, scores) in enumerate(rows):
        scaled = _scaled_better_up(scores, metric)
        for k, v in zip(ks, scaled):
            grid[r, all_k.index(k)] = v
        stars.append(all_k.index(picks[(algo, metric)]))
    votes = np.zeros(len(all_k))
    for c in stars:
        votes[c] += 1
    sub = spec.subgridspec(2, 1, height_ratios=[max(len(rows), 1), 1.3], hspace=0.08)
    ax = fig.add_subplot(sub[0])
    vx = fig.add_subplot(sub[1], sharex=ax)
    face = pal.get('plot_bg', '#FFFFFF')
    accent = pal.get('accent', '#2563EB')
    text = pal.get('text', '#1E293B')
    cmap = LinearSegmentedColormap.from_list('better', [face, accent]).with_extremes(
        bad=pal.get('surface_alt', '#F1F5F9'))
    img = ax.imshow(np.ma.masked_invalid(grid), aspect='auto', cmap=cmap, vmin=0, vmax=1,
                    interpolation='nearest', picker=True)
    img._eval_k_values = list(all_k)
    fp_tick = _eval_font(cfg, 'tick')
    fp_cell = _eval_font(cfg, 'legend', 0.75 if len(rows) > 14 else 0.9)
    for r, c in enumerate(stars):
        val = grid[r, c]
        ax.text(c, r, '★', ha='center', va='center', fontproperties=fp_cell,
                color='white' if np.isfinite(val) and val > 0.55 else text)
    prev = None
    for r, (algo, _, _, _) in enumerate(rows):
        if prev is not None and algo != prev:
            ax.axhline(r - 0.5, color=pal.get('bg', '#FFFFFF'), lw=2.5)
        prev = algo
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([f"{a} · {_METRIC_SHORT.get(m, m)}" for a, m, _, _ in rows],
                       fontproperties=fp_cell, color=text)
    ax.tick_params(axis='x', bottom=False, labelbottom=False)
    ax.tick_params(axis='y', length=0)
    vimg = vx.imshow(votes[None, :], aspect='auto', cmap=cmap, vmin=0,
                     vmax=max(votes.max(), 1), interpolation='nearest', picker=True)
    vimg._eval_k_values = list(all_k)
    bold = fp_cell.copy()
    bold.set_weight('bold')
    for c, v in enumerate(votes):
        if v:
            vx.text(c, 0, f"{int(v)}", ha='center', va='center', fontproperties=bold,
                    color='white' if v > votes.max() / 2 else text)
    vx.set_yticks([0])
    vx.set_yticklabels(['Votes'], fontproperties=bold, color=text)
    vx.set_xticks(range(len(all_k)))
    vx.set_xticklabels([str(k) for k in all_k], fontproperties=fp_tick, color=text)
    vx.tick_params(length=0)
    vx.set_xlabel('Number of clusters (K)', fontproperties=_eval_font(cfg, 'label'),
                  color=text)
    for a in (ax, vx):
        for sp in a.spines.values():
            sp.set_visible(False)
    if used_k in all_k:
        c = all_k.index(used_k)
        for a, n in ((ax, len(rows)), (vx, 1)):
            a.add_patch(Rectangle((c - 0.5, -0.5), 1, n, fill=False, ec=accent, lw=2,
                                  zorder=5))
    ax.set_title("Every algorithm and metric  ·  darker = better  ·  ★ = each row's pick",
                 fontproperties=_eval_font(cfg, 'label', bold=True), color=text, loc='left',
                 pad=6)


def _draw_k_single(fig, spec, cfg, pal, rows, picks, used_k, algo):
    """Draw one algorithm's metrics on a shared 0–1 'higher is better' scale."""
    ax = fig.add_subplot(spec)
    _style_eval_ax(ax, cfg, xlabel='Number of clusters (K)',
                   title=f"{algo}  ·  every metric scaled 0–1, higher = better")
    for i, (_, metric, ks, scores) in enumerate(rows):
        color = _METRIC_LINE_COLORS[i % len(_METRIC_LINE_COLORS)]
        g = _scaled_better_up(scores, metric)
        ax.plot(ks, g, '-o', color=color, lw=cfg.get('eval_line_width', 1.8) + 0.4,
                ms=cfg.get('eval_marker_size', 5), label=metric, picker=5)
        k = picks[(algo, metric)]
        if k in ks:
            ax.plot([k], [g[ks.index(k)]], marker='*', ms=15, color=color,
                    mec=pal.get('plot_bg', '#FFFFFF'), zorder=6)
    if used_k is not None:
        ax.axvspan(used_k - 0.4, used_k + 0.4, color=pal.get('accent', '#2563EB'),
                   alpha=0.12, lw=0)
    ax.set_ylim(-0.06, 1.1)
    ax.set_yticks([0, 0.5, 1])
    ax.set_yticklabels(['worst', '', 'best'])
    ax.xaxis.set_major_locator(mticker.MaxNLocator(integer=True))
    leg = ax.legend(prop=_eval_font(cfg, 'legend'), loc='best', framealpha=0.9,
                    facecolor=pal.get('plot_bg', '#FFFFFF'),
                    edgecolor=pal.get('border_str', '#CBD5E1'),
                    labelcolor=pal.get('text', '#1E293B'))
    if leg:
        leg.get_frame().set_linewidth(0.5)


def _draw_evaluation(fig, eval_results, cfg, optimal_k=None,
                     view_algo='All Algorithms',
                     optimal_per_metric=None, selected_metric=None,
                     bootstrap_stability=None):
    """Draw the ① Evaluation summary on a matplotlib Figure.

    The top row answers "which K?": a card with the K the metrics suggest
    (a range when they disagree), each metric's own pick and rule, and the K
    ② Cluster will use. Next to it, with every algorithm shown, a heatmap has
    one row per algorithm and metric scaled from worst to best, a ★ at each
    row's pick and a row counting the votes per K; with one algorithm shown,
    its metrics share one 0–1 "higher is better" chart instead. The bottom row
    keeps one chart per metric with the raw values. Clicking a point, a heatmap
    cell or a vote sets K.

    Args:
        fig (matplotlib.figure.Figure): Figure to draw on.
        eval_results (dict): ``{algo: {'k_values': [...], '<key>': [...]}}``.
        cfg (dict): Node configuration (metrics, fonts, theme, ``k_rule``).
        optimal_k (int or None): The K ② Cluster will use.
        view_algo (str): ``'All Algorithms'`` or a single algorithm name.
        optimal_per_metric (dict or None): ``{metric: k}`` picked per metric.
        selected_metric (str or None): The metric whose K is in use.
        bootstrap_stability (dict or None): Bootstrap summary per metric.
    """
    fig.clear()
    pal = cfg.get('_theme') or _current_plot_palette()
    k_rule = cfg.get('k_rule', K_RULE_USUAL)
    enabled_metrics = cfg.get('enabled_metrics', list(DEFAULT_METRICS))
    metrics = [m for m in enabled_metrics if m in METRIC_REGISTRY]
    if not metrics:
        _empty_message(fig.add_subplot(111), cfg, 'No metrics selected')
        return
    algos = list(eval_results.keys()) if view_algo == 'All Algorithms' else (
        [view_algo] if view_algo in eval_results else [])
    rows = _eval_rows(eval_results, algos, metrics)
    if not rows:
        _empty_message(fig.add_subplot(111), cfg, 'No algorithm data')
        return
    picks = {(a, m): _metric_pick_k(ks, sc, m, k_rule=k_rule) for a, m, ks, sc in rows}
    shown_metrics = [m for m in metrics if any(r[1] == m for r in rows)]
    gmm_res = (eval_results.get('Gaussian Mixture', {})
               if 'Gaussian Mixture' in algos else {})
    has_bic = bool(gmm_res.get('gmm_bic'))
    n_panels = len(shown_metrics) + (1 if has_bic else 0)
    cols = min(n_panels, 4)
    n_rows = math.ceil(n_panels / cols)
    fig.set_layout_engine('none')
    fig.subplots_adjust(left=0.055, right=0.985, top=0.965, bottom=0.075)
    top_in = 3.0
    rest_in = max(fig.get_figheight() * 0.86 - top_in, 1.0)
    outer = fig.add_gridspec(2, 1, height_ratios=[top_in, rest_in], hspace=0.3)
    many = len(algos) > 1
    top = outer[0].subgridspec(1, 3, width_ratios=[1.0, 0.78 if many else 0.24, 2.45],
                               wspace=0.0)
    card_ax = fig.add_subplot(top[0])
    if many:
        _draw_k_card(card_ax, cfg, pal, shown_metrics, optimal_per_metric, optimal_k,
                     selected_metric, k_rule, bootstrap_stability)
    else:
        own = {m: picks[(algos[0], m)] for m in shown_metrics if (algos[0], m) in picks}
        _draw_k_card(card_ax, cfg, pal, shown_metrics, own, optimal_k,
                     selected_metric, k_rule, bootstrap_stability, scope=algos[0])
    if many:
        _draw_k_heatmap(fig, top[2], cfg, pal, rows, picks, optimal_k, k_rule)
    else:
        _draw_k_single(fig, top[2], cfg, pal, rows, picks, optimal_k, algos[0])
    bottom = outer[1].subgridspec(n_rows, cols, hspace=0.55, wspace=0.28)
    legend_done = False
    for i, metric in enumerate(shown_metrics):
        ax = fig.add_subplot(bottom[i // cols, i % cols])
        for algo, m, ks, scores in rows:
            if m != metric:
                continue
            style = ALGO_LINE_STYLES.get(algo, dict(color='#64748B', ls='-', marker='o'))
            ax.plot(ks, scores, color=style['color'], linestyle=style['ls'],
                    marker=style['marker'], markersize=cfg.get('eval_marker_size', 5) - 1,
                    linewidth=cfg.get('eval_line_width', 1.8), label=algo, alpha=0.9,
                    picker=5)
            if k_rule == K_RULE_ELBOW or _metric_rule(metric, k_rule) == 'elbow':
                if len(algos) == 1 and len(ks) >= 3:
                    ax.plot([ks[0], ks[-1]], [scores[0], scores[-1]], ls=':', lw=1,
                            color=pal.get('text_muted', '#64748B'))
            k = picks[(algo, metric)]
            if k in ks:
                ax.plot([k], [scores[ks.index(k)]], marker='*', ms=11,
                        color=style['color'], mec=pal.get('plot_bg', '#FFFFFF'), zorder=6)
        if many:
            k_metric = (optimal_per_metric or {}).get(metric)
        else:
            k_metric = picks.get((algos[0], metric))
        if k_metric is not None:
            active = metric == selected_metric and k_metric == optimal_k
            ax.axvline(k_metric, color=pal.get('accent', '#2563EB') if active
                       else pal.get('text_muted', '#94A3B8'),
                       linestyle='--', linewidth=1.6 if active else 1.0,
                       alpha=0.9 if active else 0.6)
        arrow = '↓' if METRIC_REGISTRY[metric]['direction'] == 'min' else '↑'
        _style_eval_ax(ax, cfg, xlabel='K',
                       title=f"{_METRIC_SHORT.get(metric, metric)} {arrow}  ·  "
                             f"{_rule_words(metric, k_rule)}"
                             + (f" → {k_metric}" if k_metric is not None else ''))
        ax.xaxis.set_major_locator(mticker.MaxNLocator(integer=True))
        ax.yaxis.set_major_formatter(mticker.FuncFormatter(_compact_number))
        if len(algos) > 1 and not legend_done:
            leg = ax.legend(prop=_eval_font(cfg, 'legend'), loc='best',
                            framealpha=0.9, facecolor=pal.get('plot_bg', '#FFFFFF'),
                            edgecolor=pal.get('border_str', '#CBD5E1'),
                            labelcolor=pal.get('text', '#1E293B'))
            if leg:
                leg.get_frame().set_linewidth(0.5)
            legend_done = True
    if has_bic:
        i = len(shown_metrics)
        ax = fig.add_subplot(bottom[i // cols, i % cols])
        k_vals = gmm_res.get('k_values', [])
        bic = gmm_res.get('gmm_bic', [])
        aic = gmm_res.get('gmm_aic', [])
        if k_vals and len(bic) == len(k_vals):
            ax.plot(k_vals, bic, color='#9333EA', marker='o',
                    markersize=cfg.get('eval_marker_size', 5) - 1,
                    linewidth=cfg.get('eval_line_width', 1.8), label='BIC', picker=5)
            if len(aic) == len(k_vals):
                ax.plot(k_vals, aic, color='#F59E0B', marker='s', linestyle='--',
                        markersize=cfg.get('eval_marker_size', 5) - 2,
                        linewidth=cfg.get('eval_line_width', 1.8) - 0.2, label='AIC',
                        picker=5)
            best_k = k_vals[int(np.argmin(bic))]
            ax.axvline(best_k, color=pal.get('text_muted', '#94A3B8'), linestyle='--',
                       linewidth=1.0)
            _style_eval_ax(ax, cfg, xlabel='K',
                           title=f"BIC / AIC (GMM) ↓  ·  lowest → {best_k}")
            ax.xaxis.set_major_locator(mticker.MaxNLocator(integer=True))
            ax.yaxis.set_major_formatter(mticker.FuncFormatter(_compact_number))
            leg = ax.legend(prop=_eval_font(cfg, 'legend'), loc='best', framealpha=0.9,
                            facecolor=pal.get('plot_bg', '#FFFFFF'),
                            edgecolor=pal.get('border_str', '#CBD5E1'),
                            labelcolor=pal.get('text', '#1E293B'))
            if leg:
                leg.get_frame().set_linewidth(0.5)


def _draw_ps_card(ax, cfg, pal, used_k, sample_picks, k_rule):
    """Draw the per-sample card: the pooled K ② Cluster uses and what each sample alone suggests."""
    from matplotlib.patches import FancyBboxPatch
    ax.set_axis_off()
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    accent = pal.get('accent', '#2563EB')
    text = pal.get('text', '#1E293B')
    muted = pal.get('text_muted', '#64748B')
    ax.add_patch(FancyBboxPatch((0.01, 0.01), 0.98, 0.98,
                                boxstyle='round,pad=0,rounding_size=0.03',
                                transform=ax.transAxes, fc=pal.get('plot_bg', '#FFFFFF'),
                                ec=accent, lw=1.4, clip_on=False))
    fp_label = _eval_font(cfg, 'label')
    fp_small = _eval_font(cfg, 'legend', 0.9)
    big = _eval_font(cfg, 'title', 1.9, bold=True)
    ax.text(0.07, 0.92, '② Cluster uses the pooled K', fontproperties=fp_label,
            color=muted, va='top', transform=ax.transAxes)
    ax.text(0.07, 0.80, f"K = {used_k}" if used_k is not None else 'K = —',
            fontproperties=big, color=accent, va='top', transform=ax.transAxes)
    ax.text(0.07, 0.62, 'all samples in one fit, so a cluster is the\nsame particle type in every sample',
            fontproperties=fp_small, color=muted, va='top', transform=ax.transAxes,
            linespacing=1.25)
    ax.text(0.07, 0.45, 'Each sample alone suggests', fontproperties=fp_small,
            color=text, va='top', transform=ax.transAxes)
    names = list(sample_picks)
    shown = names[:5]
    step = min(0.075, 0.27 / max(len(shown), 1))
    y = 0.37
    for name in shown:
        ks = list((sample_picks[name] or {}).values())
        bold = fp_small.copy()
        if used_k is not None and used_k in ks:
            bold.set_weight('bold')
        label = str(name) if len(str(name)) <= 22 else str(name)[:21] + '…'
        ax.text(0.07, y, label, fontproperties=fp_small, color=text, va='top',
                transform=ax.transAxes)
        ax.text(0.93, y, f"K = {_k_text(ks)}" if ks else '—', fontproperties=bold,
                color=text, va='top', ha='right', transform=ax.transAxes)
        y -= step
    if len(names) > len(shown):
        ax.text(0.07, y, f"+ {len(names) - len(shown)} more in the table",
                fontproperties=fp_small, color=muted, va='top', transform=ax.transAxes)
    agree = sum(1 for n in names if used_k in (sample_picks[n] or {}).values())
    ax.text(0.07, 0.07, f"{agree} of {len(names)} samples include K = {used_k}"
            if used_k is not None else '', fontproperties=fp_small, color=muted,
            va='bottom', transform=ax.transAxes)


def _draw_ps_table(fig, spec, cfg, pal, metrics, pooled_picks, sample_picks, used_k,
                   k_rule):
    """Draw the K each metric picks, pooled and for each sample, as a clickable table."""
    from matplotlib.colors import ListedColormap
    rows = ['Pooled (used by ② Cluster)'] + [str(s) for s in sample_picks]
    sources = [pooled_picks or {}] + [sample_picks[s] or {} for s in sample_picks]
    ks = np.full((len(rows), len(metrics)), np.nan)
    for r, src in enumerate(sources):
        for c, m in enumerate(metrics):
            if src.get(m) is not None:
                ks[r, c] = src[m]
    match = np.where(np.isnan(ks), np.nan, (ks == used_k).astype(float))
    ax = fig.add_subplot(spec)
    accent = pal.get('accent', '#2563EB')
    text = pal.get('text', '#1E293B')
    cmap = ListedColormap([pal.get('surface_alt', '#F1F5F9'), accent]).with_extremes(
        bad=pal.get('plot_bg', '#FFFFFF'))
    img = ax.imshow(np.ma.masked_invalid(match), aspect='auto', cmap=cmap, vmin=0, vmax=1,
                    interpolation='nearest', picker=True)
    img._eval_k_grid = ks
    fp = _eval_font(cfg, 'legend', 0.95 if len(rows) <= 8 else 0.8)
    bold = fp.copy()
    bold.set_weight('bold')
    for r in range(len(rows)):
        for c in range(len(metrics)):
            if np.isfinite(ks[r, c]):
                on = match[r, c] == 1
                ax.text(c, r, f"{int(ks[r, c])}", ha='center', va='center',
                        fontproperties=bold if on else fp,
                        color='white' if on else text)
    ax.axhline(0.5, color=pal.get('bg', '#FFFFFF'), lw=4)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels(rows, fontproperties=fp, color=text)
    ax.set_xticks(range(len(metrics)))
    ax.set_xticklabels([f"{_METRIC_SHORT.get(m, m)}\n{_rule_words(m, k_rule)}" for m in metrics],
                       fontproperties=fp, color=text)
    ax.xaxis.tick_top()
    ax.tick_params(length=0)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_title(f"K each metric picks  ·  filled = the K in use ({used_k})",
                 fontproperties=_eval_font(cfg, 'label', bold=True), color=text,
                 loc='left', pad=34)


def _draw_evaluation_per_sample(fig, per_sample_eval, cfg,
                                per_sample_optk=None,
                                view_algo='All Algorithms',
                                selected_metric=None, used_k=None,
                                pooled_picks=None):
    """Draw the per-sample check of ① Evaluation.

    ② Cluster always fits every sample together with one K, so this view
    compares each sample on its own against that pooled K. The top row has a
    card with the pooled K and what each sample alone suggests, and a table of
    the K every metric picks, pooled and per sample, filled where it matches
    the K in use; clicking a cell sets K. Below, one column per sample and one
    row per metric show the raw curves, one line per algorithm, with a dashed
    line at that sample's own pick and a shaded band at the K in use. Cells
    scale their y-axis independently: the shape of each curve and where each
    sample's K lands matter, not values across samples.

    Args:
        fig (Figure): Target figure (cleared and redrawn).
        per_sample_eval (dict): ``{sample_name: eval_results_dict}``.
        cfg (dict): Config (fonts, metric set, line/marker sizing, ``k_rule``).
        per_sample_optk (dict|None): ``{sample_name: {metric_label: k}}``.
        view_algo (str): ``'All Algorithms'`` or a single algorithm name.
        selected_metric (str|None): The metric whose K is in use.
        used_k (int|None): The K ② Cluster will use.
        pooled_picks (dict|None): ``{metric: k}`` from the pooled evaluation.
    """
    fig.clear()
    per_sample_optk = per_sample_optk or {}
    pal = cfg.get('_theme') or _current_plot_palette()
    k_rule = cfg.get('k_rule', K_RULE_USUAL)
    enabled_metrics = cfg.get('enabled_metrics', list(DEFAULT_METRICS))
    active = [(m, METRIC_KEYS[m][0], METRIC_KEYS[m][1])
              for m in enabled_metrics if m in METRIC_KEYS]
    samples = list(per_sample_eval.keys())
    if not active or not samples:
        _empty_message(fig.add_subplot(111), cfg,
                       'No metrics selected' if not active else 'No per-sample data')
        return
    metrics = [m for m, _, _ in active]
    sample_picks = {s: {m: k for m, k in (per_sample_optk.get(s) or {}).items()
                        if m in metrics} for s in samples}
    fig.set_layout_engine('none')
    fig.subplots_adjust(left=0.07, right=0.985, top=0.94, bottom=0.1)
    n_rows = len(active)
    n_cols = len(samples)
    top_in = 2.5
    rest_in = max(fig.get_figheight() * 0.85 - top_in, 1.0)
    outer = fig.add_gridspec(2, 1, height_ratios=[top_in, rest_in], hspace=0.3)
    top = outer[0].subgridspec(1, 3, width_ratios=[1.0, 0.62, 2.45], wspace=0.0)
    _draw_ps_card(fig.add_subplot(top[0]), cfg, pal, used_k, sample_picks, k_rule)
    _draw_ps_table(fig, top[2], cfg, pal, metrics, pooled_picks, sample_picks, used_k,
                   k_rule)
    grid = outer[1].subgridspec(n_rows, n_cols, hspace=0.95 if n_rows > 1 else 0.5,
                                wspace=0.3)
    legend_handles = {}
    accent = pal.get('accent', '#2563EB')
    muted = pal.get('text_muted', '#64748B')
    for r, (metric_label, metric_name, metric_key) in enumerate(active):
        for c, sname in enumerate(samples):
            ax = fig.add_subplot(grid[r, c])
            ev = per_sample_eval.get(sname, {}) or {}
            algos = (list(ev.keys()) if view_algo == 'All Algorithms'
                     else ([view_algo] if view_algo in ev else []))
            drew_any = False
            for algo_name in algos:
                res = ev.get(algo_name, {})
                k_vals = res.get('k_values', [])
                scores = res.get(metric_key, [])
                if not k_vals or not scores or len(k_vals) != len(scores):
                    continue
                style = ALGO_LINE_STYLES.get(
                    algo_name, dict(color='#64748B', ls='-', marker='o'))
                line, = ax.plot(
                    k_vals, scores, color=style['color'], linestyle=style['ls'],
                    marker=style['marker'],
                    markersize=cfg.get('eval_marker_size', 4) - 1,
                    linewidth=cfg.get('eval_line_width', 1.6),
                    alpha=0.9, label=algo_name, picker=5)
                legend_handles.setdefault(algo_name, line)
                drew_any = True
            if used_k is not None:
                ax.axvspan(used_k - 0.4, used_k + 0.4, color=accent, alpha=0.12, lw=0)
            opt_k = (per_sample_optk.get(sname, {}) or {}).get(metric_label)
            if opt_k is not None:
                same = opt_k == used_k
                ax.axvline(opt_k, color=accent if same else muted, linestyle='--',
                           linewidth=1.4 if same else 1.1, alpha=0.9)
            if not drew_any:
                ax.text(0.5, 0.5, 'not enough\nparticles', ha='center', va='center',
                        fontproperties=_eval_font(cfg, 'legend'), color=muted,
                        transform=ax.transAxes)
            arrow = '↓' if METRIC_REGISTRY[metric_label]['direction'] == 'min' else '↑'
            title = (f"{_METRIC_SHORT.get(metric_label, metric_label)} {arrow}"
                     + (f" → {opt_k}" if opt_k is not None else ''))
            _style_eval_ax(ax, cfg, title=title,
                           xlabel='K' if r == n_rows - 1 else '')
            if r == 0:
                ax.annotate(str(sname), xy=(0.5, 1.0), xycoords='axes fraction',
                            xytext=(0, 22), textcoords='offset points', ha='center',
                            va='bottom', color=pal.get('text', '#1E293B'),
                            fontproperties=_eval_font(cfg, 'label', 1.05, bold=True))
            ax.xaxis.set_major_locator(mticker.MaxNLocator(integer=True))
            ax.yaxis.set_major_formatter(mticker.FuncFormatter(_compact_number))
    if legend_handles:
        fig.legend(list(legend_handles.values()), list(legend_handles.keys()),
                   loc='lower center', ncol=min(len(legend_handles), 6),
                   prop=_eval_font(cfg, 'legend'), framealpha=0.9,
                   facecolor=pal.get('plot_bg', '#FFFFFF'),
                   edgecolor=pal.get('border_str', '#CBD5E1'),
                   labelcolor=pal.get('text', '#1E293B'),
                   bbox_to_anchor=(0.5, 0.005))


def _draw_stability(fig, stab, cfg):
    """Draw bootstrap stability results: cluster Jaccard bars + particle histogram.

    Left panel: one horizontal bar per reference cluster showing its mean
    bootstrap Jaccard coefficient, colour-coded with the thresholds of Hennig
    (2007): >= 0.85 highly stable, 0.6-0.85 usable, < 0.6 unreliable
    (< 0.5 "dissolved"). Right panel: histogram of per-particle stability —
    the fraction of resamples in which each particle was reassigned to its
    original cluster.

    References:
        C. Hennig, "Cluster-wise assessment of cluster stability,"
        *Comput. Stat. Data Anal.* 52(1), 2007, 258-271,
        doi:10.1016/j.csda.2006.11.025.

    Args:
        fig (Figure): Target matplotlib figure; cleared on entry.
        stab (dict): Payload with ``cluster_jaccard`` (``{cid: mean_j}``),
            ``particle_stability`` (np.ndarray), ``algo`` and ``n_boot``.
        cfg (dict): Node configuration for fonts and theming.
    """
    fig.clear()
    theme = _plot_theme(cfg)
    fig.patch.set_facecolor(theme['face'])

    cj = stab.get('cluster_jaccard') or {}
    ps = np.asarray(stab.get('particle_stability', []))
    if not cj or ps.size == 0:
        ax = fig.add_subplot(111)
        _empty_message(ax, cfg, "No stability results.")
        return

    algo = stab.get('algo', '')
    n_boot = stab.get('n_boot', 0)
    lbl_fp, lbl_col = _font_scale(cfg, 'label')
    tick_fp, _ = _font_scale(cfg, 'tick')

    ax1 = fig.add_subplot(121)
    cids = sorted(cj)
    vals = [cj[c] for c in cids]

    def _bar_color(j):
        """Return the traffic-light colour for one Jaccard value."""
        if j >= 0.85:
            return '#16A34A'
        if j >= 0.6:
            return '#F59E0B'
        return '#DC2626'

    ypos = np.arange(len(cids))
    ax1.barh(ypos, vals, color=[_bar_color(v) for v in vals],
             edgecolor=theme['border'], height=0.6)
    for y, v in zip(ypos, vals):
        ax1.text(min(v + 0.02, 0.98), y, f'{v:.2f}', va='center',
                 fontproperties=tick_fp, color=lbl_col)
    ax1.axvline(0.85, color='#16A34A', linestyle='--', linewidth=1.2,
                alpha=0.7, label='stable ≥ 0.85')
    ax1.axvline(0.5, color='#DC2626', linestyle='--', linewidth=1.2,
                alpha=0.7, label='dissolved < 0.5')
    ax1.set_yticks(ypos)
    ax1.set_yticklabels([_cluster_label_short(c) for c in cids],
                        fontproperties=tick_fp, color=lbl_col)
    ax1.set_xlim(0, 1.05)
    ax1.invert_yaxis()
    _style_ax(ax1, cfg, xlabel='Mean bootstrap Jaccard',
              title=f'Cluster stability — {algo} (B={n_boot})')
    leg = ax1.legend(prop=_font_scale(cfg, 'legend')[0], loc='lower right',
                     framealpha=0.9, edgecolor='#CBD5E1')
    if leg:
        leg.get_frame().set_linewidth(0.5)

    ax2 = fig.add_subplot(122)
    ax2.hist(ps, bins=20, range=(0, 1), color='#2563EB',
             edgecolor=theme['border'], alpha=0.85)
    ax2.axvline(float(np.mean(ps)), color='#DC2626', linestyle='--',
                linewidth=1.5, label=f'mean = {np.mean(ps):.2f}')
    _style_ax(ax2, cfg, xlabel='Per-particle stability',
              ylabel='Particles',
              title='Assignment stability across resamples')
    leg2 = ax2.legend(prop=_font_scale(cfg, 'legend')[0], loc='upper left',
                      framealpha=0.9, edgecolor='#CBD5E1')
    if leg2:
        leg2.get_frame().set_linewidth(0.5)

    fig.tight_layout(pad=1.5)


def _algo_params_str(cfg, algo):
    """Return a human-readable parameter summary for one algorithm.

    Args:
        cfg (dict): Node configuration dictionary.
        algo (str): Algorithm display name (e.g. ``'K-Means'``).

    Returns:
        str: Comma-separated ``name = value`` pairs for the parameters the
            selected algorithm actually uses, or an empty string when the
            algorithm has no exposed parameters.
    """
    g = cfg.get
    parts = {
        'K-Means': [
            ('n_init', g('kmeans_n_init', 10)),
            ('max_iter', g('kmeans_max_iter', 300)),
            ('tol', g('kmeans_tol', 0.0001)),
            ('algorithm', g('kmeans_algorithm', 'lloyd')),
        ],
        'Mini-Batch K-Means': [
            ('n_init', g('mbkm_n_init', 3)),
            ('batch_size', g('mbkm_batch_size', 1024)),
            ('max_iter', g('mbkm_max_iter', 100)),
            ('max_no_improvement', g('mbkm_max_no_improvement', 10)),
            ('reassignment_ratio', g('mbkm_reassignment_ratio', 0.01)),
        ],
        'Hierarchical': [
            ('linkage', g('hier_linkage', 'ward')),
            ('metric', g('hier_metric', 'euclidean')),
        ],
        'DBSCAN': [
            ('eps', g('dbscan_eps', 0.5)),
            ('min_samples', g('dbscan_min_samples', 5)),
            ('metric', g('dbscan_metric', 'euclidean')),
            ('algorithm', g('dbscan_algorithm', 'auto')),
            ('leaf_size', g('dbscan_leaf_size', 30)),
        ],
        'HDBSCAN': [
            ('min_cluster_size', g('hdbscan_min_cluster_size', 5)),
            ('min_samples', g('hdbscan_min_samples', 5)),
            ('metric', g('hdbscan_metric', 'euclidean')),
            ('cluster_selection_method',
             g('hdbscan_cluster_selection_method', 'eom')),
            ('cluster_selection_epsilon',
             g('hdbscan_cluster_selection_epsilon', 0.0)),
            ('alpha', g('hdbscan_alpha', 1.0)),
            ('max_cluster_size',
             g('hdbscan_max_cluster_size', 0) or 'none'),
            ('allow_single_cluster',
             as_flag(g('hdbscan_allow_single_cluster'), False)),
        ],
        'OPTICS': [
            ('min_samples', g('optics_min_samples', 5)),
            ('metric', g('optics_metric', 'euclidean')),
            ('cluster_method', g('optics_cluster_method', 'xi')),
            ('xi', g('optics_xi', 0.05)),
            ('max_eps', g('optics_max_eps', 0.0) or 'inf'),
            ('min_cluster_size', g('optics_min_cluster_size', 0) or 'auto'),
            ('predecessor_correction',
             as_flag(g('optics_predecessor_correction'), True)),
        ],
        'Mean Shift': [
            ('bandwidth', 'estimated' if g('meanshift_auto_bw', True)
             else g('meanshift_bandwidth', 1.0)),
            ('min_bin_freq', g('meanshift_min_bin_freq', 1)),
            ('max_iter', g('meanshift_max_iter', 300)),
            ('cluster_all', as_flag(g('meanshift_cluster_all'), True)),
        ],
        'Spectral': [
            ('affinity', g('spectral_affinity', 'rbf')),
            ('n_neighbors', g('spectral_n_neighbors', 10)),
            ('gamma', g('spectral_gamma', 1.0)),
            ('n_init', g('spectral_n_init', 10)),
            ('assign_labels', g('spectral_assign_labels', 'kmeans')),
        ],
        'GMM': [
            ('covariance_type', g('gmm_covariance_type', 'full')),
            ('n_init', g('gmm_n_init', 1)),
            ('init_params', g('gmm_init_params', 'kmeans')),
            ('tol', g('gmm_tol', 0.001)),
            ('reg_covar', g('gmm_reg_covar', 0.000001)),
        ],
        'Birch': [
            ('threshold', g('birch_threshold', 0.5)),
            ('branching_factor', g('birch_branching_factor', 50)),
        ],
        'SOM': [
            ('grid', 'auto (5·√n neurons)'
             if str(g('som_size', SOM_SIZE_AUTO)).startswith('Auto')
             else f"{g('som_rows', 10)} x {g('som_cols', 10)}"),
            ('init', 'linear (PC1 × PC2)'
             if str(g('som_init', SOM_INIT_LINEAR)).startswith('Linear')
             else 'random'),
            *([('training', 'batch'), ('rounds', g('som_rounds', 20)),
               ('sigma', 'map size / 4 to 1')]
              if str(g('som_training', SOM_TRAIN_BATCH)).startswith('Batch')
              else [('training', 'sequential'), ('sigma', g('som_sigma', 1.0)),
                    ('learning_rate', g('som_lr', 0.5)),
                    ('n_iter', g('som_n_iter', 2000))]),
            ('neuron_clustering', g('som_final_algo', 'Hierarchical (Ward)')),
        ],
    }.get(algo, [])
    return ', '.join(f'{k} = {v}' for k, v in parts)


def build_methods_paragraph(cfg, optimal_k=None, algorithm=None,
                            n_particles=None, n_elements=None, sampled=None):
    """Generate a publication-ready methods paragraph from the node settings.

    Describes the full pipeline — data type, particle filtering, compositional
    scaling, dimensionality reduction, clustering algorithm with its parameters
    and the K-selection procedure — in plain prose with a reference list, so the
    exact analysis can be pasted into a manuscript's methods section.

    Args:
        cfg (dict): Node configuration dictionary.
        optimal_k (int or None): Selected number of clusters, when available.
        algorithm (str or None): Algorithm actually used; falls back to the
            configured ``selected_algorithm``.
        n_particles (int or None): Number of particles in the analysed matrix.
        n_elements (int or None): Number of element channels in the matrix.
        sampled (dict or None): The memory-guard entry when the algorithm ran
            on a sample (see :mod:`results.cluster.safe_switch`).

    Returns:
        str: Methods paragraph followed by a ``References:`` list.
    """
    g = cfg.get
    algo = algorithm or g('selected_algorithm', 'K-Means')
    refs = []

    size = ''
    if n_particles is not None and n_elements is not None:
        size = f' ({n_particles} particles x {n_elements} element channels)'
    lines = [
        f"Single-particle multi-element data{size} were clustered on the "
        f"'{g('data_type_display', 'Counts')}' data type."
    ]
    if g('filter_zeros', True):
        lines.append("Particles with no signal in any selected element "
                     "channel were removed.")
    min_count = g('min_particle_type_count', 0)
    if min_count and min_count > 1:
        lines.append(f"Particle types (unique element combinations) occurring "
                     f"fewer than {min_count} times were removed.")

    scaling = g('scaling', 'None')
    if scaling == 'CLR':
        lines.append("Compositions were transformed with the centred "
                     "log-ratio (CLR; Aitchison, 1986), flooring zeros at "
                     "1e-10 before taking logarithms.")
        refs.append("Aitchison, J. (1986). The Statistical Analysis of "
                    "Compositional Data. Chapman & Hall.")
    elif scaling == 'ILR':
        lines.append("Compositions were transformed with the isometric "
                     "log-ratio (ILR; Egozcue et al., 2003), flooring zeros "
                     "at 1e-10 before taking logarithms.")
        refs.append("Egozcue, J. J., Pawlowsky-Glahn, V., Mateu-Figueras, G. "
                    "& Barcelo-Vidal, C. (2003). Isometric logratio "
                    "transformations for compositional data analysis. "
                    "Mathematical Geology, 35(3), 279-300.")
    elif scaling == 'Robust Z-score':
        lines.append("Each element channel was scaled with a robust z-score "
                     "(median centring, 1.4826 x MAD; Rousseeuw & Croux, "
                     "1993).")
        refs.append("Rousseeuw, P. J. & Croux, C. (1993). Alternatives to "
                    "the median absolute deviation. Journal of the American "
                    "Statistical Association, 88(424), 1273-1283.")
    else:
        lines.append("No feature scaling was applied.")

    dr = g('dim_reduction', 'None')
    nc = reduction_components(dr, n_elements) if n_elements else None
    nc_txt = f"{nc}" if nc else "the full set of"
    dr_params = g('dim_reduction_params') or {}
    dr_txt = dr_params_str(dr, {**dr_defaults(dr), **dr_params})
    settings = f" ({dr_txt})" if dr_txt else ""
    kept_all = str(dr_params.get('n_components', KEEP_ALL)) == KEEP_ALL
    if dr == 'PCA' and kept_all:
        lines.append("The scaled matrix was rotated onto its full set of "
                     "principal components (PCA). Retaining every component "
                     "makes the transform an orthonormal rotation, so "
                     "inter-particle distances — and therefore the clustering "
                     "— are identical to those of the scaled element matrix, "
                     "while the figures can be drawn against the leading "
                     f"components{settings}.")
    elif dr == 'PCA':
        lines.append("The scaled matrix was projected onto a reduced set of "
                     "principal components (PCA)"
                     f"{settings}. Discarding components changes "
                     "inter-particle distances, so the clustering is not "
                     "equivalent to clustering the scaled element matrix.")
    elif dr == 't-SNE':
        lines.append(f"The scaled matrix was embedded into {nc_txt} "
                     f"dimensions with t-SNE (van der Maaten & Hinton, 2008)"
                     f"{settings}.")
        refs.append("van der Maaten, L. & Hinton, G. (2008). Visualizing "
                    "data using t-SNE. Journal of Machine Learning Research, "
                    "9, 2579-2605.")
    elif dr == 'UMAP':
        lines.append(f"The scaled matrix was embedded into {nc_txt} dimensions "
                     f"with UMAP (McInnes et al., 2018){settings}.")
        refs.append("McInnes, L., Healy, J. & Melville, J. (2018). UMAP: "
                    "Uniform Manifold Approximation and Projection for "
                    "dimension reduction. arXiv:1802.03426.")

    params = _algo_params_str(cfg, algo)
    k_txt = f" with k = {optimal_k}" if optimal_k else ""
    if params:
        lines.append(f"Particles were clustered with {algo}{k_txt} "
                     f"({params}).")
    else:
        lines.append(f"Particles were clustered with {algo}{k_txt}.")
    if sampled:
        lines.append(safe_switch.methods_sentence(sampled))

    if algo not in DENSITY_BASED_ALGOS:
        metrics = g('enabled_metrics') or []
        metric_txt = (', '.join(metrics) if metrics
                      else 'the enabled internal validity indices')
        if g('k_rule', K_RULE_USUAL) == K_RULE_ELBOW:
            rule_txt = ("each index proposed the k at the elbow of its curve "
                        "(Kneedle; Satopää et al., 2011)")
            refs.append("Satopää, V., Albrecht, J., Irwin, D. & Raghavan, B. "
                        "(2011). Finding a \"Kneedle\" in a haystack: detecting "
                        "knee points in system behavior. 31st International "
                        "Conference on Distributed Computing Systems Workshops, "
                        "166-171.")
        else:
            rule_txt = ("each index proposed the k at its best value, or at the "
                        "elbow of its curve for Calinski-Harabasz")
        lines.append(f"The number of clusters was evaluated over "
                     f"k = {g('min_clusters', 2)}-{g('max_clusters', 10)} "
                     f"using {metric_txt}; {rule_txt}, and the k proposed most "
                     f"often across algorithms was kept for each index.")
        bs_n = g('bootstrap_n', 0)
        if bs_n:
            lines.append(f"Stability of the selected k was assessed with "
                         f"{bs_n} bootstrap resamples "
                         f"(seed = {g('bootstrap_seed', 42)}).")

    if algo == 'SOM':
        lines.append("The self-organising map was trained with the "
                     "application's built-in implementation and its neurons "
                     "were subsequently grouped as configured.")
        refs.append("Kohonen, T. (1990). The self-organizing map. "
                    "Proceedings of the IEEE, 78(9), 1464-1480.")
    else:
        lines.append("Clustering algorithms were run with scikit-learn "
                     "(Pedregosa et al., 2011).")
        refs.append("Pedregosa, F. et al. (2011). Scikit-learn: Machine "
                    "learning in Python. Journal of Machine Learning "
                    "Research, 12, 2825-2830.")

    text = ' '.join(lines)
    if refs:
        text += '\n\nReferences:\n' + '\n'.join(f'- {r}' for r in refs)
    return text


class _ClusterWorker(QThread):
    """Background worker that runs the clustering pipeline off the UI thread.

    The worker performs the expensive, CPU-bound stages — data preparation,
    fitting every enabled algorithm, and characterisation — without blocking
    the GUI.  Progress and results are delivered back to the main thread via
    signals; the dialog connects to these and does all drawing on the main
    thread, since matplotlib/Qt widgets are not thread-safe.

    Signals:
        progressed (int, str): Percent complete (0-100) and a status message.
        done (object): Emitted on success with a results payload dict.
        failed (str): Emitted on error with the exception message.
    """

    progressed = Signal(float, str)
    done = Signal(object)
    failed = Signal(str)
    decision_needed = Signal(object)
    cancelled = Signal()

    def __init__(self, dialog, sel_k, elements, data, enabled, parent=None, plan=None):
        super().__init__(parent)
        self._dlg = dialog
        self._sel_k = sel_k
        self._elements = elements
        self._data = data
        self._enabled = enabled
        self._plan = list(plan or [])

    def _at(self, stage, fallback):
        """Percent of the run done when ``stage`` starts, weighted by its expected time.

        Args:
            stage (str): ``prepare``, an algorithm name or ``characterise``.
            fallback (float): Percent to use when the stage is not in the plan.

        Returns:
            float: Percent complete.
        """
        names = [k for k, _ in self._plan]
        if stage not in names:
            return fallback
        total = sum(w for _, w in self._plan) or 1.0
        before = sum(w for _, w in self._plan[:names.index(stage)])
        return 100.0 * before / total
        self._decision_event = threading.Event()
        self._decision = False

    def answer(self, accepted):
        """Deliver the user's choice from the memory notice to the waiting run.

        Args:
            accepted (bool): True to run with the switches, False to cancel.
        """
        self._decision = bool(accepted)
        self._decision_event.set()

    def _ask(self, entries):
        """Pause until the user answers the memory notice.

        Returns:
            bool | None: The answer, or None when the dialog is closing.
        """
        self.decision_needed.emit(entries)
        while not self._decision_event.wait(0.2):
            if self.isInterruptionRequested():
                return None
        return self._decision

    def run(self):
        """Execute the pipeline on the worker thread, its fits in the helper process."""
        self._dlg._run_with_helper(self._run)

    def _run(self):
        """The clustering pipeline itself."""
        try:
            dlg = self._dlg
            data = self._data
            if data is None:
                self.progressed.emit(self._at('prepare', 10), "Preparing data…")
                data = dlg._prepare_data(self._elements)
            if data is None:
                self.failed.emit("No data available after preparation.")
                return

            elements_eff = dlg._elements_filtered or self._elements

            first = self._enabled[0] if self._enabled else None
            self.progressed.emit(self._at(first, 15), "Checking memory…")
            entries = dlg._safe_switch_plan(self._enabled, data)
            if entries:
                accepted = self._ask(entries)
                if accepted is None:
                    return
                if not accepted:
                    self.cancelled.emit()
                    return
            switches = {e['algo']: e for e in entries}

            final_results = {}
            n_algos = max(len(self._enabled), 1)
            for i, algo in enumerate(self._enabled):
                dlg._check_stop()
                pct = self._at(algo, 20 + int(50 * i / n_algos))
                switch = switches.get(algo)
                if switch is not None:
                    self.progressed.emit(
                        pct, f"Fitting {algo} on {switch['n_fit']:,} "
                             f"sampled particles…")
                    labels, _ = safe_switch.sample_and_assign(
                        lambda x, a=algo: dlg._run_algo(a, self._sel_k, x),
                        data, switch['n_fit'],
                        metric=dlg._assign_metric(algo))
                    _itk_log.info("Memory guard: %s", safe_switch.describe(switch))
                else:
                    self.progressed.emit(pct, f"Fitting {algo}…")
                    if algo == 'SOM':
                        labels = dlg._som_where_stoppable(
                            self._sel_k, data, dlg.node.config,
                        )
                    else:
                        labels = dlg._run_algo(algo, self._sel_k, data)
                if labels is not None:
                    final_results[algo] = {
                        'labels': labels,
                        'n_clusters': len(np.unique(labels[labels >= 0])),
                        'n_noise': int(np.sum(labels == -1)),
                    }
                    if switch is not None:
                        final_results[algo]['sampled'] = dict(switch)
                    if (algo == 'Gaussian Mixture'
                            and getattr(dlg, '_last_gmm', None) is not None):
                        proba = dlg._last_gmm.predict_proba(data)
                        thr = float(dlg.node.config.get(
                            'gmm_ambiguous_threshold', 0.7))
                        max_p = proba.max(axis=1)
                        final_results[algo]['proba'] = proba
                        final_results[algo]['max_proba'] = max_p
                        final_results[algo]['ambiguous'] = int(
                            (max_p < thr).sum())

            dlg._check_stop()
            dlg.final_results = final_results
            self.progressed.emit(self._at('characterise', 75), "Characterising clusters…")
            dlg._characterise(elements_eff, data)

            self.progressed.emit(99, "Rendering…")
            self.done.emit({
                'data': data,
                'elements_eff': elements_eff,
                'sel_k': self._sel_k,
            })
        except _StopRequested:
            _itk_log.info("② Cluster stopped by the user")
        except Exception as exc: 
            _itk_log.exception("Handled exception in run")
            self.failed.emit(str(exc))


class _EvalWorker(QThread):
    """Background worker that runs K-evaluation off the UI thread.

    Mirrors :class:`_ClusterWorker` but for the ① Evaluate K step: it prepares
    the data and runs the (potentially slow) multi-K, multi-algorithm scoring
    sweep — plus the per-sample sweep for multi-sample input — without freezing
    the GUI.  All widget updates happen on the main thread in the dialog's
    ``_on_eval_done`` handler.

    Signals:
        progressed (int, str): Percent complete (0-100) and a status message.
        done (object): Emitted on success with a results payload dict.
        failed (str): Emitted on error with the exception message.
    """

    progressed = Signal(float, str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, dialog, elements, parent=None):
        super().__init__(parent)
        self._dlg = dialog
        self._elements = elements

    def run(self):
        """Run the job with its own helper process, so Stop ends it at once."""
        self._dlg._run_with_helper(self._run)

    def _run(self):
        """Run preparation and K-evaluation, emitting progress and results."""
        try:
            dlg = self._dlg
            self.progressed.emit(5.0, "Preparing data…")
            data = dlg._prepare_data(self._elements)
            if data is None or len(data) < 2:
                self.failed.emit("Insufficient data for clustering.")
                return

            multi = dlg._is_multi()
            pooled_span = (10.0, 55.0) if multi else (10.0, 90.0)

            def _pooled_progress(frac):
                lo, hi = pooled_span
                self.progressed.emit(lo + (hi - lo) * frac,
                                     "Scoring cluster counts…")

            eval_results = dlg._evaluate_data(
                data, collect_som=True, progress_cb=_pooled_progress)

            if multi:
                self.progressed.emit(58.0, "Scoring per sample…")
                per_sample_eval, per_sample_optk = dlg._evaluate_per_sample(data)
            else:
                per_sample_eval, per_sample_optk = {}, {}

            self.progressed.emit(95.0, "Selecting optimal K…")
            self.done.emit({
                'data': data,
                'eval_results': eval_results,
                'per_sample_eval': per_sample_eval,
                'per_sample_optk': per_sample_optk,
            })
        except _StopRequested:
            _itk_log.info("① Evaluate K stopped by the user")
        except Exception as exc: 
            _itk_log.exception("Handled exception in run")
            self.failed.emit(str(exc))


class _BootstrapWorker(QThread):
    """Background worker that runs the K-stability bootstrap off the UI thread.

    For each of ``n_boot`` resamples drawn with replacement from the prepared
    data matrix, the full evaluation pipeline is rerun and the per-metric
    optimal K is recorded. Aggregating across resamples yields, per metric, the
    most-frequently selected K and the fraction of resamples that agreed — a
    direct, non-parametric measure of how stable each metric's K choice is to
    sampling variation. This is the bootstrap-stability assessment recommended
    for cluster-validity selection by Ikotun, Habyarimana & Ezugwu
    (*Heliyon* 11, 2025, e41953) and follows the classic non-parametric
    bootstrap of Efron & Tibshirani (*An Introduction to the Bootstrap*,
    Chapman & Hall, 1993).

    Running this on a :class:`QThread` (rather than a ``processEvents`` loop on
    the GUI thread) keeps the interface fully responsive and lets the user
    cancel cleanly via a thread-safe flag. Only bootstrap-safe metrics are
    evaluated, so expensive O(n^2) indices are skipped automatically.

    Signals:
        progressed (float, str): Percent complete (0-100) and a status message.
        done (object): Emitted on success with
            ``{'stability': {...}, 'results': {...}, 'cancelled': bool,
            'completed': int, 'n_boot': int}``.
        failed (str): Emitted on error with the exception message.
    """

    progressed = Signal(float, str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, dialog, data, enabled_algos, bootstrap_metrics,
                 n_boot, seed, parent=None):
        super().__init__(parent)
        self._dlg = dialog
        self._data = data
        self._enabled_algos = enabled_algos
        self._metrics = bootstrap_metrics
        self._n_boot = n_boot
        self._seed = seed
        self._cancel = False

    def cancel(self):
        """Request cancellation; the loop stops after the current resample."""
        self._cancel = True

    def run(self):
        """Run the job with its own helper process, so Stop ends it at once."""
        self._dlg._run_with_helper(self._run)

    def _run(self):
        """Execute the bootstrap loop on the worker thread and emit results."""
        try:
            dlg = self._dlg
            data = self._data
            rng = np.random.default_rng(self._seed)
            n_rows = len(data)
            tally = {m: [] for m in self._metrics}

            completed = 0
            for b in range(self._n_boot):
                if self._cancel:
                    break
                idx = rng.integers(0, n_rows, size=n_rows)
                data_b = data[idx]
                try:
                    eb = dlg._evaluate_data(
                        data_b, enabled_algos=self._enabled_algos,
                        enabled_metrics=self._metrics, collect_som=False)
                    picks = dlg._pick_optimal_per_metric(eb)
                except _StopRequested:
                    break
                except Exception:
                    _itk_log.exception("Handled exception in run")
                    picks = {}
                for metric, k in picks.items():
                    if metric in tally:
                        tally[metric].append(k)
                completed = b + 1
                self.progressed.emit(
                    100.0 * completed / self._n_boot,
                    f"Bootstrapping K stability ({completed}/{self._n_boot})…")

            results = {m: list(v) for m, v in tally.items() if v}
            stability = {}
            for metric, ks in results.items():
                counter = {}
                for k in ks:
                    counter[k] = counter.get(k, 0) + 1
                mode_k = sorted(counter.items(),
                                key=lambda kv: (-kv[1], kv[0]))[0][0]
                stability[metric] = {
                    'mode_k': int(mode_k),
                    'mode_frac': float(counter[mode_k] / len(ks)),
                    'distribution': counter,
                    'n': len(ks),
                }

            self.done.emit({
                'stability': stability,
                'results': results,
                'cancelled': self._cancel,
                'completed': completed,
                'n_boot': self._n_boot,
            })
        except Exception as exc: 
            _itk_log.exception("Handled exception in run")
            self.failed.emit(str(exc))



class _StabilityWorker(QThread):
    """Background worker computing bootstrap assignment stability.

    Implements the cluster-wise stability assessment of Hennig (2007): the
    selected algorithm is refit at the selected K on ``n_boot`` bootstrap
    resamples of the prepared data matrix. For every reference cluster the
    best-matching bootstrap cluster is found in each resample and their
    Jaccard coefficient recorded; the mean over resamples is that cluster's
    stability (>= 0.85 highly stable, < 0.5 "dissolved"). Simultaneously a
    per-particle score is accumulated: the fraction of resamples containing
    the particle in which its bootstrap cluster mapped back to its reference
    cluster — a consensus measure of how trustworthy each individual
    assignment is.

    References:
        C. Hennig, "Cluster-wise assessment of cluster stability,"
        *Comput. Stat. Data Anal.* 52(1), 2007, 258-271,
        doi:10.1016/j.csda.2006.11.025.

    Signals:
        progressed (float, str): Percent complete (0-100) and a status message.
        done (object): Emitted on success with ``{'algo', 'n_boot',
            'cluster_jaccard', 'particle_stability', 'cancelled'}``.
        failed (str): Emitted on error with the exception message.
    """

    progressed = Signal(float, str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, dialog, data, algo, sel_k, ref_labels,
                 n_boot, seed, parent=None):
        super().__init__(parent)
        self._dlg = dialog
        self._data = data
        self._algo = algo
        self._sel_k = sel_k
        self._ref = np.asarray(ref_labels)
        self._n_boot = n_boot
        self._seed = seed
        self._cancel = False

    def cancel(self):
        """Request cancellation; the loop stops after the current resample."""
        self._cancel = True

    def run(self):
        """Run the job with its own helper process, so Stop ends it at once."""
        self._dlg._run_with_helper(self._run)

    def _run(self):
        """Execute the stability bootstrap loop and emit aggregated results."""
        try:
            dlg = self._dlg
            data = self._data
            ref = self._ref
            n = len(data)
            rng = np.random.default_rng(self._seed)
            cids = sorted(int(c) for c in np.unique(ref) if c >= 0)
            jaccard = {c: [] for c in cids}
            hits = np.zeros(n, dtype=np.float64)
            seen = np.zeros(n, dtype=np.float64)
            completed = 0

            for b in range(self._n_boot):
                if self._cancel:
                    break
                self.progressed.emit(
                    100.0 * b / self._n_boot,
                    f"Stability resample {b + 1}/{self._n_boot}…")
                idx = rng.integers(0, n, n)
                u = np.unique(idx)
                if len(u) < 10:
                    continue
                try:
                    lb = dlg._run_algo(self._algo, self._sel_k, data[u])
                except _StopRequested:
                    break
                if lb is None:
                    continue
                lb = np.asarray(lb)
                ref_u = ref[u]
                bcids = [int(c) for c in np.unique(lb) if c >= 0]
                if not bcids:
                    continue

                mapping = {}
                for c in bcids:
                    mc = lb == c
                    overlaps = [(int(np.sum(mc & (ref_u == r))), r)
                                for r in cids]
                    mapping[c] = max(overlaps)[1]

                for r in cids:
                    mr = ref_u == r
                    if not mr.any():
                        continue
                    best = 0.0
                    for c in bcids:
                        mc = lb == c
                        union = int(np.sum(mr | mc))
                        if union:
                            best = max(best,
                                       int(np.sum(mr & mc)) / union)
                    jaccard[r].append(best)

                mapped = np.array([mapping.get(int(v), -9) for v in lb])
                valid = lb >= 0
                seen[u] += valid
                hits[u] += valid & (mapped == ref_u)
                completed += 1

            particle = hits / np.maximum(seen, 1.0)
            payload = {
                'algo': self._algo,
                'n_boot': completed,
                'cluster_jaccard': {
                    c: float(np.mean(v)) for c, v in jaccard.items() if v},
                'particle_stability': particle,
                'particle_n_sampled': seen,
                'cancelled': self._cancel,
            }
            self.done.emit(payload)
        except Exception as exc:
            _itk_log.exception("Handled exception in run")
            self.failed.emit(str(exc))


class ClusteringDisplayDialog(QDialog):
    """
    Main clustering dialog with toolbar, tabs, and right-click menus.
    """

    def __init__(self, node, parent_window=None):
        super().__init__(parent_window)
        self.node = node
        self.parent_window = parent_window
        self.setWindowTitle("Clustering Analysis")
        self.setMinimumSize(1200, 800)
        self.setWindowModality(Qt.NonModal)
        self.setWindowFlags(self.windowFlags() | Qt.Window)

        self.eval_results = {}
        self.final_results = {}
        self.characterisation = {}
        self.optimal_k = None
        self.optimal_algo = None
        self.optimal_per_metric = {}
        self.optimal_algo_per_metric = {}
        self.selected_metric = None
        self.bootstrap_results = {}
        self.bootstrap_stability = {}
        self.cluster_stability = {}
        self._bootstrap_cancel = False
        self.per_sample_eval = {}
        self.per_sample_optk = {}
        self._data_matrix_cache = None
        self._raw_matrix = None
        self._elements_cache = []
        self._elements_filtered = []
        self._particle_samples = None
        self._particle_indices = None
        self._cluster_worker = None
        self._eval_worker = None
        self._bootstrap_worker = None
        self._live_k_timer = QTimer(self)
        self._live_k_timer.setSingleShot(True)
        self._live_k_timer.setInterval(150)
        self._live_k_timer.timeout.connect(self._do_live_k)
        self._linkage_cache = None
        self._linkage_cache_key = None
        self._som_obj = None
        self._fit_estimators = {}
        self._som_neuron_labels = None
        self._reduction_info = None
        self._tree_info = None

        self._pal = _current_plot_palette()
        self._dark = self._pal['dark']

        self._build_ui()
        self._apply_theme()
        self.node.configuration_changed.connect(self._on_node_changed)

        if _app_theme is not None:
            try:
                _app_theme.themeChanged.connect(self._on_app_theme_changed)
            except Exception:
                _itk_log.exception("Handled exception in __init__")

        try:
            from results.cluster.tools import attach_to_dialog
            attach_to_dialog(self)
        except Exception:
            _itk_log.exception("Handled exception in __init__")

        QTimer.singleShot(0, self._restore_saved_results)
        QTimer.singleShot(0, fit_helper.warm)

    def _on_app_theme_changed(self, _name=None):
        """Re-theme the dialog and redraw figures when the app theme changes.

        Connected to the application's ``ThemeManager.themeChanged`` signal so
        switching dark/light anywhere in the app instantly restyles this dialog
        and its plots without needing to reopen it.

        Args:
            _name (str): Palette name emitted by the signal (unused).
        """
        self._pal = _current_plot_palette()
        self._dark = self._pal['dark']
        self._apply_theme()
        try:
            if self.eval_results:
                self._refresh_eval_plot()
            if self.final_results:
                self._draw_overview()
        except Exception:
            _itk_log.exception("Handled exception in _on_app_theme_changed")
        try:
            if getattr(self, '_live_tab', None) is not None:
                self._live_tab.apply_theme()
        except Exception:
            _itk_log.exception("Handled exception theming live tab")

    def _apply_theme(self):
        """Apply the active palette to the whole dialog as one stylesheet.

        Builds a single Qt stylesheet from ``self._pal`` covering the dialog,
        toolbar, tabs, combos, spinboxes, slider, checkboxes, progress bar and
        status strip, then sets matplotlib figure facecolors to match so the
        plots blend into the surrounding chrome in both light and dark modes.
        Re-callable at any time (e.g. when the OS theme changes).
        """
        p = self._pal
        self.node.config['_theme'] = dict(p)
        self.node.config['_dark'] = self._dark
        ac = QColor(p['accent'])
        soft = f"rgba({ac.red()}, {ac.green()}, {ac.blue()}, 0.15)"
        strong = ac.darker(115).name()
        dc = QColor(p['danger'])
        danger_soft = f"rgba({dc.red()}, {dc.green()}, {dc.blue()}, 0.12)"
        self.setStyleSheet(f"""
            QDialog, QWidget {{
                background: {p['bg']};
                color: {p['text']};
            }}
            QFrame#toolbar {{
                background: {p['surface']};
                border-bottom: 1px solid {p['border']};
            }}
            QFrame#statusbar {{
                background: {p['surface']};
                border-top: 1px solid {p['border']};
            }}
            QLabel {{ color: {p['text']}; background: transparent; }}
            QComboBox {{
                background: {p['bg']}; color: {p['text']};
                border: 1px solid {p['border_str']};
                border-radius: 4px; padding: 3px 6px;
            }}
            QComboBox:disabled {{ color: {p['text_muted']};
                background: {p['surface_alt']}; }}
            QComboBox QAbstractItemView {{
                background: {p['bg']}; color: {p['text']};
                selection-background-color: {p['accent']};
                selection-color: white;
            }}
            QSpinBox, QDoubleSpinBox {{
                background: {p['bg']}; color: {p['text']};
                border: 1px solid {p['border_str']};
                border-radius: 4px; padding: 2px 4px;
            }}
            QCheckBox {{ color: {p['text']}; background: transparent; }}
            QCheckBox:disabled {{ color: {p['text_muted']}; }}
            QCheckBox::indicator {{
                width: 14px; height: 14px; border-radius: 3px;
            }}
            QCheckBox::indicator:unchecked {{
                border: 1px solid {p['border_str']}; background: {p['surface']};
            }}
            QCheckBox::indicator:checked {{
                border: 1px solid {p['accent']}; background: {p['accent']};
            }}
            QCheckBox::indicator:disabled {{
                border: 1px solid {p['border']}; background: transparent;
            }}
            QSlider::groove:horizontal {{
                height: 4px; border-radius: 2px;
                background: {p['border_str']};
            }}
            QSlider::sub-page:horizontal {{
                height: 4px; border-radius: 2px;
                background: {p['accent']};
            }}
            QSlider::handle:horizontal {{
                background: {p['accent']};
                width: 14px; margin: -6px 0; border-radius: 7px;
            }}
            QSlider::handle:horizontal:disabled {{
                background: {p['disabled']};
            }}
            QProgressBar {{
                border: 1px solid {p['border_str']};
                border-radius: 4px; background: {p['surface_alt']};
                text-align: center; color: {p['text']};
            }}
            QProgressBar::chunk {{
                background: {p['accent']}; border-radius: 3px;
            }}
            QTabWidget::pane {{
                border: 1px solid {p['border']};
                background: {p['bg']};
            }}
            QTabBar::tab {{
                padding: 6px 18px; font-size: 12px;
                color: {p['text_muted']};
                background: {p['surface']};
                border: 1px solid {p['border']};
                border-bottom: none;
                border-top-left-radius: 4px; border-top-right-radius: 4px;
                margin-right: 2px;
            }}
            QTabBar::tab:selected {{
                font-weight: bold; color: {p['text']};
                background: {p['bg']};
            }}
            QTableWidget {{
                background: {p['bg']}; color: {p['text']};
                gridline-color: {p['border']};
                selection-background-color: {p['accent']};
                selection-color: white;
            }}
            QHeaderView::section {{
                background: {p['surface_alt']}; color: {p['text']};
                border: 1px solid {p['border']}; padding: 3px;
            }}
            QMenu {{
                background: {p['bg']}; color: {p['text']};
                border: 1px solid {p['border_str']};
            }}
            QMenu::item:selected {{
                background: {p['accent']}; color: white;
            }}
            QScrollArea {{ background: {p['bg']}; border: none; }}
            QPushButton#toolBtn {{
                background: {p['surface_alt']}; color: {p['text']};
                border: 1px solid {p['border_str']}; border-radius: 6px;
                padding: 4px 12px; font-weight: 600; font-size: 12px;
            }}
            QPushButton#toolBtn:hover {{ background: {soft}; border-color: {p['accent']}; }}
            QPushButton#toolBtn:disabled {{
                color: {p['text_muted']}; border-color: {p['border']};
            }}
            QPushButton#primaryBtn {{
                background: {p['accent']}; color: white;
                border: 1px solid {p['accent']}; border-radius: 6px;
                padding: 4px 14px; font-weight: 700; font-size: 12px;
            }}
            QPushButton#primaryBtn:hover {{ background: {strong}; }}
            QPushButton#primaryBtn:disabled {{
                background: {p['surface_alt']}; color: {p['text_muted']};
                border-color: {p['border']};
            }}
            QPushButton#stopBtn {{
                background: transparent; color: {p['danger']};
                border: 1px solid {p['danger']}; border-radius: 6px;
                padding: 2px 14px; font-weight: 700; font-size: 12px;
            }}
            QPushButton#stopBtn:hover {{ background: {danger_soft}; }}
            QPushButton#stopBtn:disabled {{
                color: {p['text_muted']}; border-color: {p['border']};
            }}
        """)

        if hasattr(self, 'optimal_label'):
            self.optimal_label.setStyleSheet(
                f"QToolButton {{ font-weight: bold; color: {p['accent']}; padding: 4px 8px; "
                f"font-size: 12px; background: transparent; border: none; border-radius: 6px; }}"
                f"QToolButton:hover {{ background: {soft}; }}"
                f"QToolButton::menu-indicator {{ image: none; width: 0; }}")
        if hasattr(self, 'status'):
            self.status.setStyleSheet(
                f"color: {p['text_muted']}; font-size: 11px; "
                f"padding: 2px 8px; background: transparent;")

        for fig in (getattr(self, n, None) for n in (
                'eval_fig', 'overview_fig')):
            if fig is not None:
                fig.patch.set_facecolor(p['plot_bg'])
        for canvas in (getattr(self, n, None) for n in (
                'eval_canvas', 'overview_canvas')):
            if canvas is not None:
                try:
                    canvas.draw_idle()
                except Exception:
                    _itk_log.exception("Handled exception in _apply_theme")
        if hasattr(self, 'metric_picks_layout') and getattr(self, 'optimal_per_metric', None):
            self._update_metric_picks_ui()



    def _is_multi(self):
        return bool(self.node.input_data and
                    self.node.input_data.get('type') == 'multiple_sample_data')

    def _update_color_by_visibility(self):
        """Hide the Color-by picker for single-sample input."""
        show = self._is_multi()
        if hasattr(self, 'color_by_combo'):
            self.color_by_combo.setVisible(show)
            self.color_by_label.setVisible(show)
            if not show:
                self.color_by_combo.blockSignals(True)
                self.color_by_combo.setCurrentText('Cluster')
                self.color_by_combo.blockSignals(False)
                self.node.config['cluster_color_by'] = 'Cluster'

    def _update_eval_scope_visibility(self):
        """Hide the Pooled/Per-sample scope toggle for single-sample input.

        With one sample the per-sample grid is identical to the pooled view, so
        the toggle would be noise. We hide it and force 'Pooled' so
        _refresh_eval_plot always takes the standard single-figure path.
        """
        show = self._is_multi()
        if hasattr(self, 'eval_scope_combo'):
            self.eval_scope_combo.setVisible(show)
            self.eval_scope_label.setVisible(show)
            if not show:
                self.eval_scope_combo.blockSignals(True)
                self.eval_scope_combo.setCurrentText('Pooled')
                self.eval_scope_combo.blockSignals(False)

    def _on_color_by_changed(self, text):
        """Redraw the cluster scatter when the user changes the Color-by selection.

    Only the scatter fill changes; clustering, characterisation, overview,
    dendrogram, and SOM grid are unaffected.

    Args:
        text (str): Newly selected value, either 'Cluster' or 'Sample'.
    """
        self.node.config['cluster_color_by'] = text
        if not self.final_results:
            return
        try:
            self._draw_overview()
        except Exception:
            _itk_log.exception("Handled exception in _on_color_by_changed")


    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        toolbar = QFrame()
        toolbar.setObjectName("toolbar")
        toolbar.setFixedHeight(84)
        tv = QVBoxLayout(toolbar)
        tv.setContentsMargins(8, 6, 8, 6)
        tv.setSpacing(6)
        tl = QHBoxLayout()
        tl.setSpacing(6)
        tv.addLayout(tl)
        self._toolbar_row = tl
        bl = QHBoxLayout()
        bl.setSpacing(8)
        tv.addLayout(bl)
        self._stop_event = threading.Event()
        self._stop_raises = False

        self.eval_btn = self._make_btn("① Evaluate K", '#2563EB', self._run_evaluation)
        tl.addWidget(self.eval_btn)

        self.bs_btn = self._make_btn("↻ Bootstrap K", '#2563EB', self._run_bootstrap)
        self.bs_btn.setEnabled(False)
        self.bs_btn.setToolTip(
            "Resample the data with replacement and rerun K selection "
            "B times. The chip then shows the fraction of bootstraps "
            "that picked the same K — high = stable choice.")
        tl.addWidget(self.bs_btn)

        self.stab_btn = self._make_btn("↻ Stability", '#2563EB',
                                       self._run_stability)
        self.stab_btn.setEnabled(False)
        self.stab_btn.setToolTip(
            "Refit the selected algorithm on B bootstrap resamples and "
            "score how reproducible each cluster and each particle "
            "assignment is (cluster-wise Jaccard, Hennig 2007).")
        tl.addWidget(self.stab_btn)

        self.optimal_label = QToolButton()
        self.optimal_label.setObjectName("kPicker")
        self.optimal_label.setText("Optimal K: —")
        self.optimal_label.setPopupMode(QToolButton.InstantPopup)
        self.optimal_label.setToolTip("K used by ② Cluster. Click to choose another K.")
        self._k_menu = QMenu(self.optimal_label)
        self._k_menu.aboutToShow.connect(self._fill_k_menu)
        self.optimal_label.setMenu(self._k_menu)
        tl.addWidget(self.optimal_label)

        self.metric_picks_widget = QWidget()
        self.metric_picks_widget.setAttribute(Qt.WA_StyledBackground, True)
        self.metric_picks_widget.setStyleSheet("background: transparent;")
        self.metric_picks_layout = QHBoxLayout(self.metric_picks_widget)
        self.metric_picks_layout.setContentsMargins(0, 0, 8, 0)
        self.metric_picks_layout.setSpacing(4)
        tl.addWidget(self.metric_picks_widget)

        k_title = QLabel("K:")
        k_title.setVisible(False)
        tl.addWidget(k_title)
        start_k = int((getattr(self.node, 'config', {}) or {}).get('live_k', 4))
        start_k = max(DEFAULT_K_RANGE[0], min(DEFAULT_K_RANGE[-1], start_k))
        self.k_combo = QComboBox()
        self.k_combo.setFixedWidth(60)
        self.k_combo.blockSignals(True)
        for k in DEFAULT_K_RANGE:
            self.k_combo.addItem(str(k))
        self.k_combo.setCurrentText(str(start_k))
        self.k_combo.blockSignals(False)
        self.k_combo.currentTextChanged.connect(self._on_k_combo_changed)
        self.k_combo.currentTextChanged.connect(lambda *_: self._update_optimal_label())
        self.k_combo.currentTextChanged.connect(lambda *_: self._refresh_eval_plot_later())
        self.k_combo.setVisible(False)
        tl.addWidget(self.k_combo)

        self.k_slider = QSlider(Qt.Horizontal)
        self.k_slider.setFixedWidth(120)
        self.k_slider.blockSignals(True)
        self.k_slider.setRange(DEFAULT_K_RANGE[0], DEFAULT_K_RANGE[-1])
        self.k_slider.setValue(start_k)
        self.k_slider.blockSignals(False)
        self.k_slider.setToolTip(
            "Drag to change K live (Hierarchical / K-Means only)")
        self.k_slider.valueChanged.connect(self._on_k_slider_changed)
        self.k_slider.setVisible(False)
        tl.addWidget(self.k_slider)

        self.live_k_check = QCheckBox("Live")
        self.live_k_check.setToolTip(
            "Re-cluster live as you drag K.\n"
            "Hierarchical recuts its tree instantly; K-Means refits fast.\n"
            "Other algorithms stay on the Cluster button.")
        self.live_k_check.setEnabled(False)
        self.live_k_check.setVisible(False)
        tl.addWidget(self.live_k_check)

        self.color_by_label = QLabel("Color by")
        tl.addWidget(self.color_by_label)
        self.color_by_combo = QComboBox()
        self.color_by_combo.addItems(['Cluster', 'Sample'])
        self.color_by_combo.setFixedWidth(90)
        self.color_by_combo.setCurrentText(
            self.node.config.get('cluster_color_by', 'Cluster'))
        self.color_by_combo.currentTextChanged.connect(self._on_color_by_changed)
        tl.addWidget(self.color_by_combo)

        self.cluster_btn = self._make_btn("② Cluster", '#2563EB', self._run_clustering)
        self.cluster_btn.setObjectName("primaryBtn")
        tl.addWidget(self.cluster_btn)
        self._update_optimal_label()

        tl.addStretch()

        self.export_btn = self._make_btn("Export", '#2563EB', self._export_results)
        self.export_btn.setEnabled(False)
        tl.addWidget(self.export_btn)

        self.methods_btn = self._make_btn("Methods", '#2563EB', self._export_methods)
        self.methods_btn.setEnabled(False)
        self.methods_btn.setToolTip(
            "Generate a publication-ready methods paragraph and settings "
            "JSON describing this analysis.")
        tl.addWidget(self.methods_btn)

        self._job = None
        self.progress = QProgressBar()
        self.progress.setMinimumWidth(200)
        self.progress.setFixedHeight(24)
        self.progress.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.progress.setRange(0, PROGRESS_RESOLUTION)
        self.progress.setTextVisible(True)
        bl.addWidget(self.progress, 1)
        self.stop_btn = QPushButton("■  Stop")
        self.stop_btn.setObjectName("stopBtn")
        self.stop_btn.setFixedHeight(28)
        self.stop_btn.setEnabled(False)
        self.stop_btn.setToolTip("Stop the clustering work that is running")
        self.stop_btn.clicked.connect(self._stop_current)
        bl.addWidget(self.stop_btn)
        self._bar_timer = QTimer(self)
        self._bar_timer.setInterval(500)
        self._bar_timer.timeout.connect(self._refresh_bar)
        self._bar_timer.start()
        self._refresh_bar()

        layout.addWidget(toolbar)

        self.tabs = QTabWidget()

        self._build_eval_tab()
        self._build_overview_tab()
        self._build_live_tab()

        layout.addWidget(self.tabs)
        self.tabs.currentChanged.connect(self._on_live_tab_shown)

        self.status = QLabel("Ready — connect data and run evaluation")
        self.status.setObjectName("statusbar")
        layout.addWidget(self.status)

        self._update_color_by_visibility()
        self._update_eval_scope_visibility()

    def _btn_style(self, color):
        """Return the stylesheet for a flat coloured action button.

    Args:
        color (str): Hex background colour for the button.

    Returns:
        str: Qt stylesheet string.
    """
        disabled = self._pal['disabled']
        return (
            f"QPushButton {{"
            f"  background: {color}; color: white; padding: 6px 14px;"
            f"  border-radius: 4px; font-weight: bold; font-size: 11px;"
            f"}}"
            f"QPushButton:hover {{ opacity: 0.9; }}"
            f"QPushButton:disabled {{ background: {disabled}; "
            f"color: {self._pal['text_muted']}; }}"
        )

    def _make_btn(self, text, color, slot):
        """Make a toolbar button in the app's style.

        The look comes from the dialog's theme stylesheet (``#toolBtn``), so it
        follows light and dark mode; ``color`` is kept for older callers.

        Args:
            text (str): Button label.
            color (str): Unused; the theme decides the colour.
            slot (callable): Called when the button is clicked.

        Returns:
            QPushButton: The button.
        """
        btn = QPushButton(text)
        btn.setObjectName("toolBtn")
        btn.setFixedHeight(30)
        btn.clicked.connect(slot)
        return btn


    def _build_eval_tab(self):
        tab = QWidget()
        vl = QVBoxLayout(tab)
        vl.setContentsMargins(4, 4, 4, 4)

        hl = QHBoxLayout()
        hl.addWidget(QLabel("View:"))
        self.algo_view = QComboBox()
        self.algo_view.addItem('All Algorithms')
        self.algo_view.currentTextChanged.connect(self._refresh_eval_plot)
        hl.addWidget(self.algo_view)
        self.eval_scope_label = QLabel("Scope:")
        hl.addWidget(self.eval_scope_label)
        self.eval_scope_combo = QComboBox()
        self.eval_scope_combo.addItems(['Pooled', 'Per-sample'])
        self.eval_scope_combo.setCurrentText('Per-sample')
        self.eval_scope_combo.currentTextChanged.connect(self._refresh_eval_plot)
        hl.addWidget(self.eval_scope_combo)
        hl.addSpacing(12)
        hl.addWidget(QLabel("Pick K by:"))
        self.k_rule_combo = QComboBox()
        self.k_rule_combo.addItems(K_RULE_OPTIONS)
        self.k_rule_combo.setCurrentText(self._k_rule())
        self.k_rule_combo.setToolTip(
            "Each metric's usual rule: the highest Silhouette, the elbow of "
            "Calinski-Harabasz, the lowest Davies-Bouldin, and so on.\n"
            "Elbow on every metric: the K after which more clusters stop "
            "improving each metric much. On the Combo_mass benchmark it did "
            "better with five or more true groups, worse overall, and it never "
            "picks the first or last K tried.")
        self.k_rule_combo.currentTextChanged.connect(self._on_k_rule_changed)
        hl.addWidget(self.k_rule_combo)
        hl.addStretch()
        po = self._make_popout_btn(lambda: self._pop_out_figure('eval'))
        hl.addWidget(po)
        vl.addLayout(hl)

        self.eval_fig = Figure(figsize=(12, 8), dpi=120, tight_layout=True)
        self.eval_canvas = _SafeFigureCanvas(self.eval_fig)
        self.eval_canvas.setContextMenuPolicy(Qt.CustomContextMenu)
        self.eval_canvas.customContextMenuRequested.connect(
            lambda pos: self._ctx_menu(pos, 'eval'))
        self.eval_canvas.mpl_connect('pick_event', self._on_eval_pick)
        self.eval_scroll = QScrollArea()
        self.eval_scroll.setWidgetResizable(True)
        self.eval_scroll.setFrameShape(QFrame.NoFrame)
        self.eval_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.eval_scroll.setWidget(self.eval_canvas)
        vl.addWidget(self.eval_scroll, stretch=1)

        self.eval_tab_idx = self.tabs.addTab(tab, "① Evaluation")









    def _ctx_menu(self, pos, tab):
        menu = QMenu(self)

        edit_action = menu.addAction("✎  Edit Figure…")
        edit_action.triggered.connect(lambda: self._edit_figure(tab))

        cfg_action = menu.addAction("⚙  Configure…")
        cfg_action.triggered.connect(self._open_settings)

        fig_map = {'eval': self.eval_fig, 'overview': self.overview_fig}
        names   = {'eval': 'evaluation.png', 'overview': 'overview.png'}
        dl = menu.addAction("Export Figure…")
        dl.triggered.connect(
            lambda: download_matplotlib_figure(fig_map.get(tab, self.eval_fig),
                                               self, names.get(tab, 'figure.png')))

        canvas_map = {'eval': self.eval_canvas,
                      'overview': self.overview_canvas}
        menu.addSeparator()
        act_copy_fig = menu.addAction("Copy figure")
        act_copy_fig.triggered.connect(
            lambda: copy_figure_to_clipboard(
                canvas_map.get(tab) or self.eval_canvas))

        menu.exec(QCursor.pos())


    def _make_popout_btn(self, slot):
        """Return the small "Pop out" button that opens a tab's figure in its own window.

        It takes the toolbar's ``toolBtn`` style so it follows the light and
        dark themes, and spells out what it does instead of using a glyph some
        fonts lack.
        """
        btn = QPushButton("Pop out ↗")
        btn.setObjectName("toolBtn")
        btn.setToolTip("Open this figure in a separate window")
        btn.setFixedHeight(26)
        btn.clicked.connect(slot)
        return btn

    def _pop_out_figure(self, tab: str):
        """Redraw the requested figure into a standalone resizable window."""
        titles = {'eval': 'Evaluation Metrics',
                  'overview': 'Overview Heatmap'}
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Clustering — {titles.get(tab, tab)}")
        dlg.setMinimumSize(900, 620)
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        vl = QVBoxLayout(dlg)
        vl.setContentsMargins(6, 6, 6, 6)

        new_fig = Figure(figsize=(13, 8), dpi=110, tight_layout=True)
        new_canvas = _SafeFigureCanvas(new_fig)
        vl.addWidget(new_canvas, stretch=1)

        def _popout_ctx_menu(pos):
            """Right-click menu of the pop-out figure window."""
            menu = QMenu(dlg)
            act_copy_fig = menu.addAction("Copy figure")
            act_copy_fig.triggered.connect(
                lambda: copy_figure_to_clipboard(new_canvas))
            menu.exec(new_canvas.mapToGlobal(pos))

        new_canvas.setContextMenuPolicy(Qt.CustomContextMenu)
        new_canvas.customContextMenuRequested.connect(_popout_ctx_menu)

        btn_hl = QHBoxLayout()
        dl_btn = QPushButton("💾  Save Figure…")
        dl_btn.setStyleSheet(
            "QPushButton { background:#2563EB; color:white; padding:5px 12px; "
            "border-radius:4px; font-size:11px; }")
        dl_btn.clicked.connect(
            lambda: download_matplotlib_figure(new_fig, dlg,
                                               f'{tab}_figure.png'))
        btn_hl.addStretch()
        btn_hl.addWidget(dl_btn)
        vl.addLayout(btn_hl)

        if tab == 'eval':
            view = self.algo_view.currentText() or 'All Algorithms'
            scope = (self.eval_scope_combo.currentText()
                     if hasattr(self, 'eval_scope_combo') else 'Pooled')
            if (scope == 'Per-sample' and self._is_multi()
                    and self.per_sample_eval):
                _draw_evaluation_per_sample(
                    new_fig, self.per_sample_eval, self.node.config,
                    per_sample_optk=self.per_sample_optk, view_algo=view,
                    selected_metric=self.selected_metric, used_k=self._k_in_use(),
                    pooled_picks=self.optimal_per_metric)
            else:
                _draw_evaluation(new_fig, self.eval_results, self.node.config,
                                 self._k_in_use(), view,
                                 optimal_per_metric=self.optimal_per_metric,
                                 selected_metric=self.selected_metric,
                                 bootstrap_stability=self.bootstrap_stability)
        elif tab == 'overview':
            self._draw_overview_into(new_fig)

        new_canvas.draw()
        dlg.show()


    def _edit_figure(self, tab: str):
        """Open the per-figure display settings dialog.

        Every tab shows a shared Display section (element label mode, isotope
        cap, threshold) plus a Font Settings group. Tab-specific options appear
        above the shared section.

        Args:
            tab (str): Identifier of the calling tab.
        """
        cfg = self.node.config
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Edit Figure — {tab.capitalize()}")
        dlg.setMinimumWidth(340)
        outer = QVBoxLayout(dlg)
        form = QFormLayout()

        widgets = {}

        if tab == 'eval':
            lw = QDoubleSpinBox(); lw.setRange(0.5, 5.0); lw.setSingleStep(0.2)
            lw.setValue(cfg.get('eval_line_width', 1.8))
            ms = QSpinBox(); ms.setRange(2, 14)
            ms.setValue(cfg.get('eval_marker_size', 5))
            form.addRow("Line Width:", lw)
            form.addRow("Marker Size:", ms)
            widgets = {'eval_line_width': lw, 'eval_marker_size': ms}

        elif tab == 'overview':
            view_cb = QComboBox()
            view_cb.addItems(['Strips', 'Heatmap'])
            view_cb.setCurrentText(cfg.get('overview_view', 'Strips'))

            cmap_cb = QComboBox()
            cmaps = ['YlOrRd', 'Blues', 'Greens', 'Purples', 'RdYlGn',
                     'coolwarm', 'viridis', 'plasma', 'magma', 'cividis']
            cmap_cb.addItems(cmaps)
            cur_cmap = cfg.get('overview_colormap', 'YlOrRd')
            if cur_cmap in cmaps:
                cmap_cb.setCurrentText(cur_cmap)

            av = QCheckBox("Show cell values (heatmap mode)")
            av.setChecked(cfg.get('overview_show_values', True))

            grp = QCheckBox("Group rows by dominant element")
            grp.setChecked(cfg.get('overview_group_by_dominant', True))

            metric_cb = QComboBox()
            metric_cb.addItems(['Detections', 'Detections %', 'Mean'])
            metric_cb.setCurrentText(cfg.get('overview_panel_metric', 'Detections'))

            sstrip = QCheckBox("Show sample-share strip (multi-sample)")
            sstrip.setChecked(cfg.get('overview_show_sample_strip', True))

            form.addRow("View:", view_cb)
            form.addRow("Colormap:", cmap_cb)
            form.addRow("", av)
            form.addRow("", grp)
            form.addRow("Detection panel metric:", metric_cb)
            form.addRow("", sstrip)
            widgets = {
                'overview_view':                  view_cb,
                'overview_colormap':              cmap_cb,
                'overview_show_values':           av,
                'overview_group_by_dominant':     grp,
                'overview_panel_metric':          metric_cb,
                'overview_show_sample_strip':     sstrip,
            }

        outer.addLayout(form)

        disp_grp = QGroupBox("Display Settings")
        disp_form = QFormLayout(disp_grp)

        lm = QComboBox()
        lm.addItems(['Symbol', 'Mass + Symbol', 'Atomic Notation'])
        lm.setCurrentText(cfg.get('label_mode', cfg.get('overview_label_mode', 'Symbol')))
        disp_form.addRow("Element labels:", lm)

        cap = QSpinBox(); cap.setRange(1, 20)
        cap.setValue(int(cfg.get('display_max_isotopes', 4)))
        disp_form.addRow("Max isotopes to display:", cap)

        thr = QDoubleSpinBox(); thr.setRange(0.0, 100.0)
        thr.setSingleStep(0.5); thr.setDecimals(1); thr.setSuffix(" %")
        thr.setValue(cfg.get('display_min_pct', 1.0))
        disp_form.addRow("Min. display threshold:", thr)

        outer.addWidget(disp_grp)

        font_grp = FontSettingsGroup(cfg)
        outer.addWidget(font_grp.build())

        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.accepted.connect(dlg.accept)
        btns.rejected.connect(dlg.reject)
        outer.addWidget(btns)

        result = dlg.exec()
        release_window(dlg)
        if result == QDialog.Accepted:
            for key, w in widgets.items():
                if isinstance(w, QCheckBox):
                    cfg[key] = w.isChecked()
                elif isinstance(w, QComboBox):
                    cfg[key] = w.currentText()
                else:
                    cfg[key] = w.value()
            cfg['label_mode'] = lm.currentText()
            cfg['overview_label_mode'] = lm.currentText()
            cfg['display_max_isotopes'] = cap.value()
            cfg['display_min_pct'] = thr.value()
            cfg.update(font_grp.collect())
            self._apply_display_settings()








    def _build_overview_tab(self):
        tab = QWidget()
        vl = QVBoxLayout(tab)
        vl.setContentsMargins(4, 4, 4, 4)

        hl = QHBoxLayout()
        hl.addWidget(QLabel("Algorithm:"))
        self.ov_algo = QComboBox()
        self.ov_algo.setToolTip("The clusters shown here are also the ones sent to connected nodes.")
        self.ov_algo.currentTextChanged.connect(self._draw_overview)
        self.ov_algo.currentTextChanged.connect(lambda _t: self._send_on())
        hl.addWidget(self.ov_algo)

        hl.addSpacing(12)
        hl.addWidget(QLabel("Cluster names:"))
        from results.cluster.output import NAME_MODES
        self.ov_names = QComboBox()
        for key, text in NAME_MODES.items():
            self.ov_names.addItem(text, key)
        self.ov_names.setCurrentIndex(max(0, self.ov_names.findData(
            self.node.config.get('output_names', 'composition'))))
        self.ov_names.setToolTip("How the clusters are named in connected nodes. When the node is\n"
                                 "fed more than one sample, each cluster is sent on once per\n"
                                 "sample, as 'Cluster 1 (Al, Fe) · Sample A'.")
        self.ov_names.currentIndexChanged.connect(self._on_output_names_changed)
        hl.addWidget(self.ov_names)
        self.ov_unclassified = QCheckBox("Send unclassified")
        self.ov_unclassified.setChecked(bool(self.node.config.get('output_unclassified', True)))
        self.ov_unclassified.setToolTip(
            "Send the particles the clustering left out (filtered, too rare, noise)\n"
            "to connected nodes as an 'Unclassified' sample, one per sample\n"
            "when the node is fed more than one.")
        self.ov_unclassified.toggled.connect(self._on_output_unclassified_changed)
        hl.addWidget(self.ov_unclassified)

        hl.addSpacing(12)
        hl.addWidget(QLabel("View:"))
        self.ov_view = QComboBox()
        self.ov_view.addItems(['Strips', 'Heatmap'])
        self.ov_view.setCurrentText(
            self.node.config.get('overview_view', 'Strips'))
        self.ov_view.currentTextChanged.connect(self._on_overview_view_changed)
        hl.addWidget(self.ov_view)

        hl.addSpacing(12)
        hl.addWidget(QLabel("Detections for:"))
        self.ov_elem_btn = QPushButton("(none)")
        self.ov_elem_btn.setMinimumWidth(140)
        self.ov_elem_btn.clicked.connect(self._open_overview_element_picker)
        hl.addWidget(self.ov_elem_btn)

        clear_btn = QPushButton("Clear")
        clear_btn.setMaximumWidth(60)
        clear_btn.clicked.connect(self._clear_overview_elements)
        hl.addWidget(clear_btn)

        hl.addStretch()
        po = self._make_popout_btn(lambda: self._pop_out_figure('overview'))
        hl.addWidget(po)
        vl.addLayout(hl)

        self.overview_fig = Figure(figsize=(14, 7), dpi=110, tight_layout=True)
        self.overview_canvas = _SafeFigureCanvas(self.overview_fig)
        self.overview_canvas.setContextMenuPolicy(Qt.CustomContextMenu)
        self.overview_canvas.customContextMenuRequested.connect(
            lambda pos: self._ctx_menu(pos, 'overview'))
        vl.addWidget(self.overview_canvas, stretch=1)

        self.tabs.addTab(tab, "② Overview")

    def _on_overview_view_changed(self, text):
        """Handle a change to the Strips/Heatmap toggle in the Overview toolbar.

    Args:
        text (str): Newly selected view mode ('Strips' or 'Heatmap').
    """
        self.node.config['overview_view'] = text
        self._draw_overview()

    def _open_overview_element_picker(self):
        """Pop a small multi-select menu of available elements.

        Elements come from ``self._elements_cache`` which is populated once
        characterisation runs. The current selection lives in
        ``cfg['overview_selected_elements']`` so it survives re-draws and
        export.
        """
        elements = list(getattr(self, '_elements_cache', []) or [])
        if not elements:
            return
        sorted_elems = sort_elements_by_mass(elements)
        current = set(self.node.config.get('overview_selected_elements', []))
        menu = QMenu(self.ov_elem_btn)
        for el in sorted_elems:
            act = menu.addAction(el)
            act.setCheckable(True)
            act.setChecked(el in current)

        def _accept(action):
            el = action.text()
            sel = list(self.node.config.get('overview_selected_elements', []))
            if action.isChecked():
                if el not in sel:
                    sel.append(el)
            else:
                if el in sel:
                    sel.remove(el)
            self.node.config['overview_selected_elements'] = sel
            self._refresh_overview_elem_btn()
            self._draw_overview()

        menu.triggered.connect(_accept)
        menu.exec(QCursor.pos())

    def _clear_overview_elements(self):
        """Empty the selected-elements list and redraw."""
        self.node.config['overview_selected_elements'] = []
        self._refresh_overview_elem_btn()
        self._draw_overview()

    def _refresh_overview_elem_btn(self):
        """Sync the picker button's label with the current selection."""
        sel = list(self.node.config.get('overview_selected_elements', []))
        if not sel:
            self.ov_elem_btn.setText("(none)")
        elif len(sel) <= 3:
            self.ov_elem_btn.setText(", ".join(sel))
        else:
            self.ov_elem_btn.setText(f"{len(sel)} elements")












    def _draw_overview(self):
        """Render the Overview tab: composition strips (or heatmap) on the
        left, detection / sample-share panel on the right."""
        self._draw_overview_into(self.overview_fig)
        self.overview_canvas.draw()

    def _draw_overview_into(self, target_fig):
        """Draw the Overview content into an arbitrary Figure.

    Left panel: composition strips or a heatmap depending on
    ``overview_view``. Right panel: detection counts for selected
    elements, sample-share strip for multi-sample input without a
    selection, or plain cluster-size bars as fallback.

    Args:
        target_fig (Figure): Target matplotlib Figure (cleared on entry).
    """
        algo = self.ov_algo.currentText()
        if not algo or algo not in self.characterisation:
            return
        char = self.characterisation[algo]
        elements = self._elements_cache
        if not char or not elements:
            return

        cfg = self.node.config
        target_fig.clear()

        view = cfg.get('overview_view', 'Strips')
        group = cfg.get('overview_group_by_dominant', True)
        sel = list(cfg.get('overview_selected_elements', []) or [])

        is_multi = (self.node.input_data is not None
                    and self.node.input_data.get('type') == 'multiple_sample_data')
        sample_names = (self.node.input_data.get('sample_names', [])
                        if is_multi else [])
        show_sample_strip = (is_multi
                             and cfg.get('overview_show_sample_strip', True)
                             and not sel)

        gs = target_fig.add_gridspec(1, 2, width_ratios=[3.2, 1.0],
                                     wspace=0.05)
        ax_left = target_fig.add_subplot(gs[0, 0])
        ax_right = target_fig.add_subplot(gs[0, 1])

        _face = _plot_theme(cfg)['face']
        ax_left.set_facecolor(_face)
        ax_right.set_facecolor(_face)

        right_group = group if view == 'Strips' else False

        if view == 'Heatmap':
            label_mode = cfg.get('label_mode',
                                  cfg.get('overview_label_mode', 'Symbol'))
            sample_data = _build_sample_data_from_characterisation(
                char, elements,
                threshold_pct=cfg.get('display_min_pct', 1.0),
                max_elems=int(cfg.get('display_max_isotopes', 4)),
                group_by_dominant=group,
                label_mode=label_mode,
                input_data=self.node.input_data,
            )
            hm_cfg = dict(cfg)
            hm_cfg.setdefault('colorscale',
                              cfg.get('overview_colormap', 'YlOrRd'))
            hm_cfg.setdefault('show_numbers',
                              cfg.get('overview_show_values', True))
            hm_cfg.setdefault('show_colorbar', True)
            hm_cfg.setdefault('start_range', 1)
            hm_cfg.setdefault('end_range', max(1, len(sample_data)))
            hm_cfg.setdefault('min_particles', 1)
            hm_cfg.setdefault('data_type_display',
                              cfg.get('data_type_display', 'Counts'))
            hm_cfg['label_mode'] = label_mode
            hm_cfg['y_axis_unit'] = cfg.get('y_axis_unit', 'count')
            draw_combinations_heatmap(
                ax_left, target_fig, sample_data, hm_cfg,
                title=f'Cluster overview — {algo}',
                is_multi=False,
            )
            self._restyle_heatmap_axes(ax_left, target_fig, cfg)
        else:
            _draw_composition_strips(ax_left, char, elements, cfg,
                                      algo_name=algo,
                                      input_data=self.node.input_data)

        if show_sample_strip:
            _draw_sample_share_strip(ax_right, char, sample_names, cfg,
                                      group_by_dominant=right_group)
        else:
            _draw_detection_panel(ax_right, char, sel, cfg,
                                   group_by_dominant=right_group,
                                   input_data=self.node.input_data)

        try:
            ax_right.set_ylim(ax_left.get_ylim())
        except Exception:
            _itk_log.exception("Handled exception in _draw_overview_into")

        target_fig.tight_layout(pad=1.2)


    def _restyle_heatmap_axes(self, ax, fig, cfg):
        """Re-apply font and theme to an externally-drawn heatmap axes.

        ``draw_combinations_heatmap`` lives in another module and uses its own
        default fonts/colours, so after it draws we override the title, axis
        labels, tick labels and any in-cell/annotation text on the axes (and
        attached colorbars) to match the current font settings and theme.  This
        is what makes the Overview heatmap's text follow the app theme and the
        font controls consistently.

        Args:
            ax (matplotlib.axes.Axes): The heatmap axes to restyle.
            fig (matplotlib.figure.Figure): Owning figure (for colorbar axes).
            cfg (dict): Configuration dictionary.
        """
        th = _plot_theme(cfg)
        col = th['text']
        fp_title, _ = _font_scale(cfg, 'title')
        fp_lbl, _ = _font_scale(cfg, 'label')
        fp_tick, _ = _font_scale(cfg, 'tick')
        fp_cell, _ = _font_scale(cfg, 'cell')

        ax.set_facecolor(th['face'])

        if ax.get_title():
            ax.set_title(ax.get_title(), fontproperties=fp_title, color=col)
        if ax.get_xlabel():
            ax.set_xlabel(ax.get_xlabel(), fontproperties=fp_lbl, color=col)
        if ax.get_ylabel():
            ax.set_ylabel(ax.get_ylabel(), fontproperties=fp_lbl, color=col)
        ax.tick_params(colors=col)
        for lab in (*ax.get_xticklabels(), *ax.get_yticklabels()):
            lab.set_fontproperties(fp_tick)
            lab.set_color(col)

        for txt in ax.texts:
            txt.set_fontproperties(fp_cell)

        for other in fig.axes:
            if other is ax:
                continue
            if getattr(other, '_colorbar', None) is not None or \
                    other.get_label() == '<colorbar>':
                other.tick_params(colors=col)
                for lab in other.get_yticklabels():
                    lab.set_fontproperties(fp_tick)
                    lab.set_color(col)
                if other.yaxis.label.get_text():
                    other.yaxis.label.set_fontproperties(fp_lbl)
                    other.yaxis.label.set_color(col)


    def _on_eval_pick(self, event):
        """Click a point on an evaluation curve, or a heatmap column, to set K."""
        k_values = getattr(event.artist, '_eval_k_values', None)
        k_grid = getattr(event.artist, '_eval_k_grid', None)
        if k_grid is not None:
            x = getattr(event.mouseevent, 'xdata', None)
            y = getattr(event.mouseevent, 'ydata', None)
            if x is None or y is None:
                return
            r, c = int(round(float(y))), int(round(float(x)))
            if not (0 <= r < k_grid.shape[0] and 0 <= c < k_grid.shape[1]) \
                    or not np.isfinite(k_grid[r, c]):
                return
            k = int(k_grid[r, c])
        elif k_values is not None:
            x = getattr(event.mouseevent, 'xdata', None)
            if x is None:
                return
            col = int(round(float(x)))
            if not 0 <= col < len(k_values):
                return
            k = int(k_values[col])
        else:
            if not hasattr(event, 'ind') or len(event.ind) == 0:
                return
            xdata = event.artist.get_xdata()
            k = int(round(float(xdata[event.ind[0]])))
        combo_idx = self.k_combo.findText(str(k))
        if combo_idx >= 0:
            self.k_combo.setCurrentIndex(combo_idx)
            self.status.setText(
                f"K set to {k} from evaluation curve — click ② Cluster to apply")




    def _predicted_som_shape(self):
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
        data = getattr(self, '_data_matrix_cache', None)
        if data is not None:
            key = ('cache', id(data))
        else:
            cfg = self.node.config
            particles = (self.node.input_data or {}).get('particle_data') or []
            elements = tuple(self._get_elements())
            key = ('preview', id(particles), len(particles), elements,
                   cfg.get('data_type_display'), cfg.get('filter_zeros', True),
                   cfg.get('min_particle_type_count', 5), cfg.get('scaling', 'CLR'))
        memo = getattr(self, '_som_shape_memo', None)
        if memo is not None and memo[0] == key:
            return memo[1]
        if data is None:
            scaled = self._scaled_matrix(list(key[3]))
            data = None if scaled is None else scaled[0]
        shape = None
        if data is not None and len(data) >= 2:
            rows, cols = som_auto_shape(data)
            shape = (int(rows), int(cols), int(len(data)))
        self._som_shape_memo = (key, shape)
        return shape

    def _open_settings(self):
        dlg = ClusteringSettingsDialog(self.node.config, self,
                                       input_data=self.node.input_data,
                                       som_shape=self._predicted_som_shape())
        result = dlg.exec()
        release_window(dlg)
        if result == QDialog.Accepted:
            self.node.config.update(dlg.collect())
            self._data_matrix_cache = None
            self._apply_display_settings()
            self._linkage_cache = None
            self._linkage_cache_key = None
            self._update_live_k_availability()
            # One shared parameter set: broadcast so every section (④ How it
            # works, Everything-at-once, node listeners) picks up the change.
            try:
                self.node.configuration_changed.emit()
            except Exception:
                _itk_log.exception("Handled exception broadcasting settings")
            self.status.setText("Settings updated — re-run ① Evaluate K if preprocessing changed")

    def _sync_live_tab(self):
        """Push the shared config into the ④ How it works tab.

        Marks it for rebuild and refreshes immediately when it is the visible
        tab; otherwise it updates on next show. Keeps its parameter panel equal
        to the shared configuration at all times.
        """
        lt = getattr(self, '_live_tab', None)
        if lt is None:
            return
        try:
            lt.mark_dirty()
            if self.tabs.currentIndex() == getattr(self, 'live_tab_idx', -1):
                lt.refresh_data()
        except Exception:
            _itk_log.exception("Handled exception syncing live tab")

    def _on_node_changed(self):
        self._data_matrix_cache = None
        self._update_color_by_visibility()
        self._sync_live_tab()
        # Flag the interactive Cluster tab as needing a rebuild when data/config
        # changes (isotope selection, Settings edits). It refreshes on next show,
        # or immediately if it is the current tab — never on a plain tab switch.
        try:
            lt = getattr(self, '_live_tab', None)
            if lt is not None:
                lt.mark_dirty()
                if self.tabs.currentIndex() == getattr(self, 'live_tab_idx', -1):
                    lt.refresh_data()
        except Exception:
            _itk_log.exception("Handled exception refreshing live tab on change")


    def _get_elements(self):
        if not self.node.input_data:
            return []
        isotopes = self.node.input_data.get('selected_isotopes', [])
        if isotopes:
            labels = [iso['label'] for iso in isotopes]
            return sort_elements_by_mass(labels)
        return []

    def _prepare_data(self, elements):
        """Prepare data matrix — identical logic to original."""
        scaled = self._scaled_matrix(elements)
        if scaled is None:
            self._elements_filtered = list(elements) if elements else []
            return None
        matrix, sample_labels, original_indices, raw, filtered_elements = scaled
        cfg = self.node.config
        self._elements_filtered = filtered_elements
        self._particle_indices = original_indices
        self._raw_matrix = raw
        self._particle_samples = sample_labels

        dr = cfg.get('dim_reduction', 'None')
        fitted = {}
        t_red = time.perf_counter()
        matrix = self._reduce_where_stoppable(dr, matrix, cfg.get('dim_reduction_params'), fitted)
        if dr not in (None, '', 'None'):
            eta.learn('reduce:' + dr, len(matrix), time.perf_counter() - t_red)

        cfg['_matrix_mode'] = dr if dr != 'UMAP' or _UMAP_OK else 'None'
        self._reduction_info = reduction_info(cfg['_matrix_mode'], fitted.get('model'),
                                              filtered_elements)
        return matrix

    def _scaled_matrix(self, elements):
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
        sample_names = self.node.input_data.get('sample_names', [])

        matrix = []
        sample_labels = []
        for p in particles:
            d = p.get(dk, {})
            if dt in ('Element Mass %', 'Particle Mass %',
                      'Element Mole %', 'Particle Mole %'):
                if 'Mass %' in dt:
                    total = (sum(d.get(e, 0) for e in elements)
                             if dt == 'Element Mass %'
                             else p.get('particle_mass_fg', 0))
                else:
                    total = (sum(d.get(e, 0) for e in elements)
                             if dt == 'Element Mole %'
                             else p.get('particle_moles_fmol', 0))
                row = [(d.get(e, 0) / total * 100 if total > 0 else 0)
                       for e in elements]
            else:
                row = [d.get(e, 0) for e in elements]
            matrix.append(row)
            sample_labels.append(p.get('source_sample', 'Sample') if is_multi
                                  else 'Sample')

        matrix = np.array(matrix)
        sample_labels = np.array(sample_labels)

        original_indices = np.arange(len(particles))

        if cfg.get('filter_zeros', True):
            mask = np.any(matrix > 0, axis=1)
            matrix = matrix[mask]
            sample_labels = sample_labels[mask]
            original_indices = original_indices[mask]


        filtered_elements = list(elements)
        if matrix.size > 0:
            min_count = int(cfg.get('min_particle_type_count', 5))
            matrix, sample_labels, original_indices = _filter_rare_particle_types(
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


    def _keep_fit(self, name, est, data):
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
            self._fit_estimators[name] = est
        except Exception:
            _itk_log.exception("Handled exception keeping the fitted estimator")
        return labels

    def _helper_for_this_thread(self):
        """The helper process of the job running on this thread, if any.

        Each clustering job takes its own helper for its thread (see
        :meth:`_run_with_helper`); work on any other thread fits in the app.

        Returns:
            fit_helper.Helper or None: The helper, or None.
        """
        return (getattr(self, '_helpers', None) or {}).get(threading.get_ident())

    def _drop_helper(self, exc):
        """Fall back to fitting in the app when the helper fails.

        Args:
            exc (Exception): What went wrong with the helper.
        """
        _itk_log.warning("Clustering helper unavailable, fitting in the app instead: %s", exc)
        h = (getattr(self, '_helpers', None) or {}).pop(threading.get_ident(), None)
        if h is not None:
            h.kill()

    def _run_with_helper(self, job):
        """Run a clustering job on this thread with its own helper process.

        Args:
            job (callable): The worker's pipeline.
        """
        h = None
        try:
            h = fit_helper.acquire()
        except Exception:
            _itk_log.exception("Handled exception starting the clustering helper")
        helpers = self.__dict__.setdefault('_helpers', {})
        tid = threading.get_ident()
        if h is not None:
            helpers[tid] = h
        try:
            job()
        finally:
            fit_helper.release(helpers.pop(tid, None))

    def _fit_where_stoppable(self, name, k, data):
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
        h = self._helper_for_this_thread()
        if h is None:
            return self._fit_one(name, k, data)
        if name == 'SOM':
            return self._som_where_stoppable(k, data, self.node.config)
        try:
            labels, est, gmm = h.fit(name, k, data, dict(self.node.config), self._stop_event)
        except fit_helper.HelperFailed as exc:
            self._drop_helper(exc)
            return self._fit_one(name, k, data)
        if est is not None:
            self._fit_estimators[name] = est
        if name == 'Gaussian Mixture':
            self._last_gmm = gmm
        return labels

    def _som_where_stoppable(self, k, data, cfg):
        """Train the SOM in the job's helper process, so Stop ends it at once.

        The trained map and its neuron labels come back to
        ``_som_obj`` / ``_som_neuron_labels``, as :meth:`_run_som` leaves them,
        so the SOM tab draws the same maps.

        Args:
            k (int): Number of final clusters.
            data (np.ndarray): Preprocessed data matrix.
            cfg (dict): Configuration dictionary.

        Returns:
            np.ndarray or None: Cluster label per data point.
        """
        h = self._helper_for_this_thread()
        if h is not None:
            try:
                labels, som, neuron_labels = h.som(k, data, dict(cfg), self._stop_event)
                self._som_obj = som
                self._som_neuron_labels = neuron_labels
                return labels
            except fit_helper.HelperFailed as exc:
                self._drop_helper(exc)
        return self._run_som(k, data, cfg)

    def _embed_where_stoppable(self, xs, projection, n_dims, params):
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
        h = self._helper_for_this_thread()
        if h is not None:
            try:
                return h.embed(xs, projection, n_dims, params, self._stop_event)
            except fit_helper.HelperFailed as exc:
                self._drop_helper(exc)
        return _embed(xs, projection, n_dims, params)

    def _reduce_where_stoppable(self, method, matrix, params, fitted):
        """Run the t-SNE, UMAP or PCA step in the job's helper process.

        Args:
            method (str): Reduction name.
            matrix (np.ndarray): Scaled particle matrix.
            params (dict or None): Reduction settings.
            fitted (dict): Receives the fitted reduction model.

        Returns:
            np.ndarray: The reduced matrix.
        """
        h = self._helper_for_this_thread()
        if h is not None and method not in (None, '', 'None'):
            try:
                out, got = h.reduce(method, matrix, params, self._stop_event)
                fitted.update(got or {})
                return out
            except fit_helper.HelperFailed as exc:
                self._drop_helper(exc)
        return apply_reduction(method, matrix, params, keep=fitted)

    def _check_stop(self):
        """Stop the running ② Cluster or ① Evaluate K if the user pressed Stop.

        Called before every fit, so the work ends after the fit in progress.

        Raises:
            _StopRequested: When Stop was pressed for a job that stops this way.
        """
        ev = getattr(self, '_stop_event', None)
        if ev is not None and ev.is_set() and getattr(self, '_stop_raises', False):
            raise _StopRequested()

    def _stop_current(self):
        """Stop whatever clustering work is running, from the one Stop button."""
        job = getattr(self, '_job', None)
        if job is None:
            return
        self._stop_event.set()
        self.stop_btn.setEnabled(False)
        job.report(job.done, "Stopping")
        if getattr(self, '_bootstrap_worker', None) is not None:
            self._cancel_bootstrap()
        elif getattr(self, '_stability_worker', None) is not None:
            self._cancel_stability()
        elif job.label in ("② Cluster", "① Evaluate K", "③ Clusters"):
            self.status.setText("Stopping…")
        else:
            self.status.setText("Stopping after the current fit…")
        self._stopped_after = job.elapsed()
        self._refresh_bar()

    def _after_stop(self):
        """Tell the user the work stopped, once its thread has ended."""
        if self._stop_event.is_set():
            secs = getattr(self, '_stopped_after', 0.0) or 0.0
            self.status.setText(
                f"Stopped by you after {eta.clock_text(secs)} — earlier results kept")
            self._stop_event.clear()

    def _prepare_stop(self, raises):
        """Arm the Stop button for a job that is about to start.

        Args:
            raises (bool): True for jobs stopped between fits (② Cluster,
                ① Evaluate K); False for those with their own cancel flag
                (Bootstrap K, Stability).
        """
        self._stop_event.clear()
        self._stop_raises = raises

    def _timed_metric(self, key, data, labels):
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
        h = self._helper_for_this_thread()
        if h is not None:
            try:
                value = h.metric(key, data, labels, self._stop_event)
            except fit_helper.HelperFailed as exc:
                self._drop_helper(exc)
                h = None
        if h is None:
            value = CVI_FUNCS[key](data, labels)
        eta.learn('metric:' + key, len(data), time.perf_counter() - t0)
        return value

    def _run_algo(self, name, k, data):
        """Fit one algorithm and teach the time estimate how long it took.

        Args:
            name (str): Algorithm name.
            k (int): Cluster count.
            data (np.ndarray): The prepared matrix.

        Returns:
            np.ndarray or None: Integer labels, or None when unavailable.
        """
        self._check_stop()
        t0 = time.perf_counter()
        labels = self._fit_where_stoppable(name, k, data)
        if labels is not None and data is not None:
            eta.learn(name, len(data), time.perf_counter() - t0)
        return labels

    def _fit_one(self, name, k, data):
        """Fit one algorithm on the prepared matrix and return its labels.

        The fitted estimator is kept on ``self._fit_estimators`` so the ③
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
                return self._keep_fit(name, KMeans(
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
                return self._keep_fit(name, AgglomerativeClustering(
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
                return self._keep_fit(name, SpectralClustering(**kw), data)

            elif name == 'MiniBatch K-Means':
                return self._keep_fit(name, MiniBatchKMeans(
                    n_clusters=k,
                    random_state=42,
                    n_init=cfg.get('mbkm_n_init', 3),
                    batch_size=cfg.get('mbkm_batch_size', 1024),
                    max_iter=cfg.get('mbkm_max_iter', 100),
                    max_no_improvement=cfg.get('mbkm_max_no_improvement', 10),
                    reassignment_ratio=cfg.get('mbkm_reassignment_ratio', 0.01),
                ), data)

            elif name == 'Birch':
                return self._keep_fit(name, Birch(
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
                labels = self._keep_fit(name, gm, data)
                self._last_gmm = gm
                return labels

            elif name == 'DBSCAN':
                return self._keep_fit(name, DBSCAN(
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
                return self._keep_fit(name, MeanShift(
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
                return self._keep_fit(name, OPTICS(**kw), data)

            elif name == 'HDBSCAN':
                if not _HDBSCAN_OK or _HDBSCAN_CLS is None:
                    return None
                max_size = int(cfg.get('hdbscan_max_cluster_size', 0) or 0)
                with numba_serial("HDBSCAN (cluster)"):
                    return self._keep_fit(name, _HDBSCAN_CLS(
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
                return self._run_som(k, data, cfg)

        except Exception as e:
            _itk_log.exception("Handled exception in _run_algo")
            _itk_log.error(f"Clustering failed for {name}: {e}")
        return None

    def _run_som(self, k, data, cfg, progress_cb=None):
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
                forwarded to :meth:`_SOM.fit`; receives
                ``(current_iter, total_iter, weights_copy)``.

        Returns:
            np.ndarray or None: Cluster label per data point.

        Notes:
            * The fitted SOM is stashed on ``self._som_obj`` and the per-neuron
              cluster labels on ``self._som_neuron_labels`` so the SOM tab can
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

        som = _SOM(rows, cols, data.shape[1], sigma=sigma, lr=lr, n_iter=n_iter,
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

        self._som_obj = som
        self._som_neuron_labels = neuron_cluster_labels
        return neuron_cluster_labels[bmu_labels]

    def _evaluate_data(self, data, *, enabled_algos=None,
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
                ``self._som_obj``. Bootstrap iterations pass False so they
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

        som_obj_backup = self._som_obj
        som_labels_backup = self._som_neuron_labels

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
                labels = self._run_algo(algo, min_k, data)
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
                                pending[key] = self._timed_metric(key, data, labels)
                            res['k_values'].append(n_clusters)
                            for mk, sv in pending.items():
                                res[mk].append(sv)
                        except Exception:
                            _itk_log.exception("Handled exception in _evaluate_data")
                step += 1
                done_w += step_w[algo]
                if progress_cb is not None:
                    progress_cb(done_w / total_w)
                results[algo] = res
                continue

            for k in range(min_k, max_k + 1):
                labels = self._run_algo(algo, k, data)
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
                        pending[key] = self._timed_metric(key, data, labels)
                    if (algo == 'Gaussian Mixture'
                            and getattr(self, '_last_gmm', None) is not None):
                        pending['gmm_bic'] = float(self._last_gmm.bic(data))
                        pending['gmm_aic'] = float(self._last_gmm.aic(data))
                except Exception:
                    _itk_log.exception("Handled exception in _evaluate_data")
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
            self._som_obj = som_obj_backup
            self._som_neuron_labels = som_labels_backup

        return results

    def _pick_optimal_per_metric(self, eval_results):
        """Reduce an eval-results dict to ``{metric: K}`` using vote+tiebreak.

        Thin wrapper over :func:`_vote_optimal_per_metric`, restricted to the
        metrics currently enabled in the node configuration. Each algorithm
        votes once per metric under that metric's registry selection rule
        (max / min / elbow) and ties are broken by the best mean score in the
        metric's ``direction``. Used both by the per-sample evaluation and by
        each bootstrap iteration so the bootstrap distribution is directly
        comparable to the user's active chip picks.

        Args:
            eval_results: Output of :meth:`_evaluate_data`.

        Returns:
            dict: ``{metric: optimal_k}`` — empty if no metric could decide.
        """
        if not eval_results:
            return {}
        enabled = self.node.config.get('enabled_metrics', list(DEFAULT_METRICS))
        enabled = [m for m in enabled if m in METRIC_REGISTRY]
        picks, _ = _vote_optimal_per_metric(eval_results, self._elbow_k, enabled,
                                            k_rule=self._k_rule())
        return picks

    def _k_rule(self):
        """Return the node's K selection rule, one of :data:`K_RULE_OPTIONS`."""
        rule = self.node.config.get('k_rule', K_RULE_USUAL)
        return rule if rule in K_RULE_OPTIONS else K_RULE_USUAL


    def _evaluate_per_sample(self, data):
        """Run the evaluation sweep independently on each sample's particles.

        Multi-sample only. The prepared (scaled + reduced) matrix is sliced by
        the row-aligned sample labels in ``self._particle_samples`` and the same
        algorithm × K × metric sweep is rerun on each subset, so every sample
        gets its OWN metric curves and its OWN per-metric optimal K.

        The feature set (element columns) is the one chosen on the pooled data
        in :meth:`_prepare_data`; we deliberately do NOT re-filter columns per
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
        if self._particle_samples is None or data is None:
            return per_sample_eval, per_sample_optk

        samples = self._particle_samples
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
            ev = self._evaluate_data(sub, enabled_algos=enabled_algos,
                                     collect_som=False)
            per_sample_eval[sname] = ev
            per_sample_optk[sname] = self._pick_optimal_per_metric(ev)

        return per_sample_eval, per_sample_optk


    def _run_evaluation(self):
        """Launch K-evaluation on a background worker thread.

        Validates inputs, disables the trigger, and starts an
        :class:`_EvalWorker`.  Results are applied on the main thread in
        :meth:`_on_eval_done` as the worker signals arrive, so the progress bar
        animates and the UI stays responsive during the scoring sweep.
        """
        if getattr(self, '_eval_worker', None) is not None \
                and self._eval_worker.isRunning():
            return

        elements = self._get_elements()
        if not elements:
            QMessageBox.warning(self, "Warning", "No elements available.")
            return

        self.status.setText("Evaluating cluster numbers…")
        cfg = self.node.config
        prior = self._eval_seconds(
            cfg.get('enabled_algorithms', ['K-Means', 'Hierarchical', 'DBSCAN']),
            cfg.get('enabled_metrics', list(DEFAULT_METRICS)),
            self._particle_count(), include_prepare=True)
        if self._is_multi():
            prior *= 1.5
        self._prepare_stop(raises=True)
        self._start_job("① Evaluate K", prior, message="Preparing data…")
        self.eval_btn.setEnabled(False)
        self.bootstrap_results = {}
        self.bootstrap_stability = {}

        worker = _EvalWorker(self, elements)
        worker.progressed.connect(self._on_cluster_progress)
        worker.done.connect(self._on_eval_done)
        worker.failed.connect(self._on_eval_failed)
        worker.finished.connect(self._on_eval_thread_finished)
        self._eval_worker = worker
        worker.start()

    def _on_eval_done(self, payload):
        """Apply evaluation results on the main thread and refresh the UI.

        Args:
            payload (dict): Bundle from the worker with the prepared ``data``,
                ``eval_results`` and the per-sample results.
        """
        try:
            self._data_matrix_cache = payload['data']
            self.eval_results = payload['eval_results']
            self.per_sample_eval = payload['per_sample_eval']
            self.per_sample_optk = payload['per_sample_optk']

            self._determine_optimal_k()

            self.algo_view.blockSignals(True)
            self.algo_view.clear()
            self.algo_view.addItem('All Algorithms')
            for a in self.eval_results:
                self.algo_view.addItem(a)
            self.algo_view.blockSignals(False)

            all_k = set()
            for r in self.eval_results.values():
                all_k.update(r['k_values'])
            self.k_combo.clear()
            sorted_k = sorted(all_k)
            for k in sorted_k:
                self.k_combo.addItem(str(k))
            if self.optimal_k:
                self.k_combo.setCurrentText(str(self.optimal_k))
            self.k_combo.setEnabled(True)

            if sorted_k:
                self.k_slider.blockSignals(True)
                self.k_slider.setRange(min(sorted_k), max(sorted_k))
                self.k_slider.setValue(self.optimal_k or sorted_k[0])
                self.k_slider.blockSignals(False)
                self.k_slider.setEnabled(True)
            self._update_live_k_availability()

            self._refresh_eval_plot()
            self._update_optimal_label()
            self._update_metric_picks_ui()

            self._set_progress(100.0)
            self.cluster_btn.setEnabled(True)
            self.bs_btn.setEnabled(True)
            if self.optimal_k:
                tail = f" via {self.selected_metric}" if self.selected_metric else ""
                self.status.setText(
                    f"Evaluation complete — suggested K={self.optimal_k}{tail}."
                    " Click a metric chip to switch, or pick K manually.")
            else:
                self.status.setText(
                    "Evaluation complete — no K could be selected (try a wider K range).")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Evaluation failed:\n{e}")
            self.status.setText("Evaluation failed")

    def _on_eval_failed(self, message):
        """Report an evaluation-worker failure to the user.

        Args:
            message (str): Exception message from the worker.
        """
        if "Insufficient data" in message:
            QMessageBox.warning(self, "Warning", message)
        else:
            QMessageBox.critical(self, "Error", f"Evaluation failed:\n{message}")
        self.status.setText("Evaluation failed")

    def _on_eval_thread_finished(self):
        """Clean up after the evaluation worker terminates."""
        self._end_job("① Evaluate K")
        self._after_stop()
        self.eval_btn.setEnabled(True)
        self._eval_worker = None

    def _run_bootstrap(self):
        """Launch the K-stability bootstrap on a background worker thread.

        Validates inputs, filters to bootstrap-safe metrics and non-SOM
        algorithms, then starts a :class:`_BootstrapWorker`. Results are
        applied on the main thread in :meth:`_on_bootstrap_done`, so the UI
        stays responsive and the high-resolution progress bar animates smoothly
        across resamples. The toolbar button toggles to a Stop control that
        requests cooperative cancellation from the worker.
        """
        if self.final_results:
            self._persist_results_to_node()
        if getattr(self, '_bootstrap_worker', None) is not None \
                and self._bootstrap_worker.isRunning():
            return

        if self._data_matrix_cache is None or not self.eval_results:
            QMessageBox.information(
                self, "Bootstrap K",
                "Run ① Evaluate K first — bootstrap reuses that data matrix.")
            return

        data = self._data_matrix_cache
        cfg = self.node.config
        n_boot = int(cfg.get('bootstrap_n', 50))
        seed = int(cfg.get('bootstrap_seed', 42))
        n_rows = len(data)
        if n_rows < 10:
            QMessageBox.information(
                self, "Bootstrap K",
                "Too few particles for a meaningful bootstrap.")
            return

        enabled_algos = [a for a in cfg.get(
            'enabled_algorithms', ['K-Means', 'Hierarchical', 'DBSCAN'])
            if a != 'SOM']
        if not enabled_algos:
            QMessageBox.information(
                self, "Bootstrap K",
                "Bootstrap needs at least one non-SOM algorithm enabled.")
            return

        enabled_metrics = cfg.get('enabled_metrics', list(DEFAULT_METRICS))
        bootstrap_metrics = [
            m for m in enabled_metrics
            if m in METRIC_REGISTRY and METRIC_REGISTRY[m]['bootstrap_safe']]
        if not bootstrap_metrics:
            QMessageBox.information(
                self, "Bootstrap K",
                "None of the enabled metrics are bootstrap-safe. Enable a "
                "cheaper index (e.g. Silhouette, S_Dbw, Xie-Beni) to bootstrap.")
            return

        self._prepare_stop(raises=False)
        self.bs_btn.setEnabled(False)
        self.stab_btn.setEnabled(False)
        per_pass = self._eval_seconds(enabled_algos, bootstrap_metrics,
                                      n_rows, include_prepare=False)
        self._start_job("↻ Bootstrap K", per_pass * n_boot, show_detail=False,
                        message=f"0/{n_boot}")
        self.eval_btn.setEnabled(False)
        self.cluster_btn.setEnabled(False)
        self.status.setText(f"Bootstrapping K stability (n={n_boot})…")

        worker = _BootstrapWorker(self, data, enabled_algos,
                                  bootstrap_metrics, n_boot, seed)
        worker.progressed.connect(self._on_cluster_progress)
        worker.done.connect(self._on_bootstrap_done)
        worker.failed.connect(self._on_bootstrap_failed)
        worker.finished.connect(self._on_bootstrap_thread_finished)
        self._bootstrap_worker = worker
        worker.start()

    def _on_bootstrap_done(self, payload):
        """Apply bootstrap stability results on the main thread.

        Args:
            payload (dict): Bundle from :class:`_BootstrapWorker` with the
                aggregated ``stability`` dict, the raw ``results`` distribution,
                a ``cancelled`` flag, and the completed / requested counts.
        """
        self.bootstrap_results = payload.get('results', {})
        self.bootstrap_stability = payload.get('stability', {})
        self._update_metric_picks_ui()
        self._refresh_eval_plot()

        completed = payload.get('completed', 0)
        n_boot = payload.get('n_boot', 0)
        if payload.get('cancelled'):
            self.status.setText(
                f"Bootstrap stopped after {completed} iterations — "
                f"stability shown is partial.")
        elif self.bootstrap_stability:
            bits = [
                f"{m}: K={s['mode_k']} ({s['mode_frac']:.0%})"
                for m, s in self.bootstrap_stability.items()]
            self.status.setText(
                f"Bootstrap done (n={n_boot}) — " + " · ".join(bits))
        else:
            self.status.setText(
                "Bootstrap done — no metric could pick K consistently.")

    def _on_bootstrap_failed(self, message):
        """Report a bootstrap-worker failure to the user.

        Args:
            message (str): Exception message from the worker.
        """
        QMessageBox.critical(self, "Error", f"Bootstrap failed:\n{message}")
        self.status.setText("Bootstrap failed")

    def _on_bootstrap_thread_finished(self):
        """Restore the toolbar and progress state after the worker terminates."""
        self.bs_btn.setEnabled(True)
        self.stab_btn.setEnabled(bool(self.final_results))
        self._end_job("↻ Bootstrap K")
        self._after_stop()
        self.eval_btn.setEnabled(True)
        self.cluster_btn.setEnabled(True)
        self._bootstrap_worker = None

    def _cancel_bootstrap(self):
        """Request the running bootstrap worker to stop after the current pass."""
        if self.final_results:
            self._persist_results_to_node()
        worker = getattr(self, '_bootstrap_worker', None)
        if worker is not None and worker.isRunning():
            worker.cancel()
            self.status.setText("Cancelling bootstrap…")

    def _determine_optimal_k(self):
        """Compute the optimal K independently for each enabled metric.

        Each algorithm casts one vote per metric for the K it prefers under
        that metric's registry selection rule (maximisation, minimisation, or
        elbow/Kneedle), and ties are broken by the best mean score in the
        metric's ``direction``. The per-metric winners populate the toolbar
        chips, and the best-scoring algorithm at each winning K is recorded for
        the chip tooltip. This follows the "use several indices and let
        agreement decide" guidance of Ikotun, Habyarimana & Ezugwu
        (*Heliyon* 11, 2025, e41953); the per-metric voting and tie-break are
        delegated to :func:`_vote_optimal_per_metric`.
        """
        self.optimal_per_metric = {}
        self.optimal_algo_per_metric = {}

        if not self.eval_results:
            self.optimal_k = None
            self.optimal_algo = None
            self.selected_metric = None
            return

        enabled = self.node.config.get('enabled_metrics', list(DEFAULT_METRICS))
        enabled = [m for m in enabled if m in METRIC_REGISTRY]

        picks, _ = _vote_optimal_per_metric(
            self.eval_results, self._elbow_k, enabled, k_rule=self._k_rule())

        for metric, chosen_k in picks.items():
            self.optimal_per_metric[metric] = int(chosen_k)
            scores_key = METRIC_REGISTRY[metric]['key']
            lower_better = (METRIC_REGISTRY[metric]['direction'] == 'min')
            best_score = np.inf if lower_better else -np.inf
            best_algo = None
            for algo, res in self.eval_results.items():
                k_vals = res.get('k_values', [])
                scores = res.get(scores_key, [])
                if chosen_k in k_vals and len(scores) == len(k_vals):
                    s = scores[k_vals.index(chosen_k)]
                    better = s < best_score if lower_better else s > best_score
                    if better:
                        best_score = s
                        best_algo = algo
            self.optimal_algo_per_metric[metric] = best_algo

        if self.optimal_per_metric:
            default = ('Silhouette' if 'Silhouette' in self.optimal_per_metric
                       else next(iter(self.optimal_per_metric)))
            self.selected_metric = default
            self.optimal_k = self.optimal_per_metric[default]
            self.optimal_algo = self.optimal_algo_per_metric.get(default)
        else:
            self.selected_metric = None
            self.optimal_k = None
            self.optimal_algo = None

    @staticmethod
    def _elbow_k(k_vals: list, scores: list) -> int:
        """Kneedle algorithm: find the K at the elbow of a curve (see :func:`_kneedle_k`)."""
        return _kneedle_k(k_vals, scores)

    def _update_optimal_label(self):
        """Show the K that ② Cluster will use, marking whether it is the suggested one."""
        if not hasattr(self, 'optimal_label'):
            return
        opt = getattr(self, 'optimal_k', None)
        metric = getattr(self, 'selected_metric', None)
        algo = getattr(self, 'optimal_algo', None)
        k_text = self.k_combo.currentText() if hasattr(self, 'k_combo') else ''
        if opt and k_text == str(opt):
            txt = f"Optimal K: {opt}  ▾"
        elif opt and k_text:
            txt = f"K: {k_text}  (optimal {opt})  ▾"
        elif k_text:
            txt = f"K: {k_text}  ▾"
        else:
            txt = "Optimal K: —"
        self.optimal_label.setText(txt)
        tip = "K used by ② Cluster. Click to choose another K."
        if opt:
            why = " ".join(x for x in (
                f"via {metric}" if metric else "",
                f"({algo})" if algo else "") if x)
            tip = f"Suggested K = {opt} {why}".rstrip() + "\n" + tip
        self.optimal_label.setToolTip(tip)

    def _fill_k_menu(self):
        """List the K values to choose from, with the suggested one marked."""
        menu = self._k_menu
        menu.clear()
        current = self.k_combo.currentText()
        opt = getattr(self, 'optimal_k', None)
        for i in range(self.k_combo.count()):
            k = self.k_combo.itemText(i)
            label = f"{k}   · suggested" if opt and k == str(opt) else k
            act = menu.addAction(label)
            act.setCheckable(True)
            act.setChecked(k == current)
            act.triggered.connect(lambda _=False, v=k: self.k_combo.setCurrentText(v))

    def _update_metric_picks_ui(self):
        """Rebuild the per-metric K-pick chips in the toolbar.

        When bootstrap data is available, each chip also displays the
        fraction of bootstraps that picked the same K, e.g. "Silhouette:
        K=4 (87%)". The chip tooltip lists the top-3 K's seen in the
        bootstrap distribution.
        """
        while self.metric_picks_layout.count():
            item = self.metric_picks_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        if not self.optimal_per_metric:
            return

        pal = self.node.config.get('_theme') or _current_plot_palette()
        compact = len(self.optimal_per_metric) > 3
        for metric, k in self.optimal_per_metric.items():
            color = pal.get('accent', METRIC_COLORS.get(metric, '#2563EB'))
            selected = (metric == self.selected_metric)
            bg = color if selected else pal.get('surface_alt', '#FFFFFF')
            fg = 'white' if selected else pal.get('text', color)
            edge = color if selected else pal.get('border_str', color)
            name = _METRIC_CHIP.get(metric, metric) if compact else metric
            algo_hint = self.optimal_algo_per_metric.get(metric, '')

            stab = self.bootstrap_stability.get(metric)
            stab_pct = None
            if stab and stab.get('n', 0) > 0:
                dist = stab.get('distribution', {})
                stab_pct = dist.get(k, 0) / stab['n']
                label_text = (f"{name} {k} · {stab_pct:.0%}" if compact
                              else f"{name}: K={k} ({stab_pct:.0%})")
            else:
                label_text = f"{name} {k}" if compact else f"{name}: K={k}"

            btn = QPushButton(label_text)
            btn.setCursor(QCursor(Qt.PointingHandCursor))
            btn.setStyleSheet(f"""
                QPushButton {{
                    background: {bg}; color: {fg};
                    border: 1px solid {edge}; padding: 3px {6 if compact else 10}px;
                    border-radius: 11px; font-size: 11px;
                    font-weight: {'bold' if selected else 'normal'};
                }}
                QPushButton:hover {{ background: {color}; color: white; border-color: {color}; }}
            """)
            btn.setMinimumWidth(btn.sizeHint().width())
            tip = f"Use K={k} (best by {metric}"
            if algo_hint:
                tip += f", top algo: {algo_hint}"
            tip += ")"
            if stab:
                top3 = sorted(stab['distribution'].items(),
                              key=lambda kv: -kv[1])[:3]
                lines = [
                    f"\n\nBootstrap stability (n={stab['n']}):",
                    f"  • This K ({k}): {stab_pct:.0%}",
                ]
                for kk, count in top3:
                    if kk == k:
                        continue
                    lines.append(
                        f"  • K={kk}: {count / stab['n']:.0%}")
                lines.append(
                    f"  Most-picked K in bootstrap: "
                    f"{stab['mode_k']} ({stab['mode_frac']:.0%})")
                tip += '\n'.join(lines)
            btn.setToolTip(tip)
            btn.clicked.connect(
                lambda _, m=metric, kk=k: self._select_metric_pick(m, kk))
            self.metric_picks_layout.addWidget(btn)

    def _select_metric_pick(self, metric, k):
        """Switch the active K selection to the given metric's suggestion.

    Args:
        metric (str): Metric name whose K should become active.
        k (int): K value to select.
    """
        self.selected_metric = metric
        self.optimal_k = k
        self.optimal_algo = self.optimal_algo_per_metric.get(metric)
        idx = self.k_combo.findText(str(k))
        if idx >= 0:
            self.k_combo.setCurrentIndex(idx)
        self._update_optimal_label()
        self._update_metric_picks_ui()
        self._refresh_eval_plot()
        self.status.setText(
            f"K={k} selected via {metric} — click ② Cluster to apply")

    def _eval_min_height(self, per_sample):
        """Height the ① Evaluation figure needs so no chart gets squeezed.

        The top row (card and heatmap or table) takes a fixed height and every
        chart row below gets enough room for its title, values and K axis.
        When the window is shorter, the tab scrolls.

        Args:
            per_sample (bool): True for the per-sample view.

        Returns:
            int: Minimum height in pixels.
        """
        cfg = self.node.config
        metrics = [m for m in cfg.get('enabled_metrics', list(DEFAULT_METRICS))
                   if m in METRIC_REGISTRY]
        if per_sample:
            return 360 + 130 * max(len(metrics), 1)
        panels = len(metrics) + (1 if 'Gaussian Mixture' in (self.eval_results or {}) else 0)
        return 380 + 250 * max(math.ceil(panels / 4), 1)

    def _refresh_eval_plot(self):
        if not self.eval_results:
            return
        view = self.algo_view.currentText() or 'All Algorithms'
        scope = (self.eval_scope_combo.currentText()
                 if hasattr(self, 'eval_scope_combo') else 'Pooled')
        per_sample = scope == 'Per-sample' and self._is_multi() and bool(self.per_sample_eval)
        if hasattr(self, 'eval_scroll'):
            self.eval_canvas.setMinimumHeight(self._eval_min_height(per_sample))
        if per_sample:
            _draw_evaluation_per_sample(
                self.eval_fig, self.per_sample_eval, self.node.config,
                per_sample_optk=self.per_sample_optk, view_algo=view,
                selected_metric=self.selected_metric, used_k=self._k_in_use(),
                pooled_picks=self.optimal_per_metric)
        else:
            _draw_evaluation(self.eval_fig, self.eval_results, self.node.config,
                             self._k_in_use(), view,
                             optimal_per_metric=self.optimal_per_metric,
                             selected_metric=self.selected_metric,
                             bootstrap_stability=self.bootstrap_stability)
        self.eval_canvas.draw()

    def _k_in_use(self):
        """Return the K ② Cluster will use: the K box, else the suggested K."""
        try:
            return int(self.k_combo.currentText())
        except (ValueError, AttributeError):
            return self.optimal_k

    def _refresh_eval_plot_later(self):
        """Redraw the ① Evaluation summary once the current event is handled.

        Several K changes can arrive together (the combo, the slider, a metric
        chip); one short single-shot timer folds them into one redraw.
        """
        timer = getattr(self, '_eval_redraw_timer', None)
        if timer is None:
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.setInterval(60)
            timer.timeout.connect(self._refresh_eval_plot)
            self._eval_redraw_timer = timer
        timer.start()

    def _on_k_rule_changed(self, rule):
        """Store the K selection rule and re-pick every metric's K with it.

        Args:
            rule (str): One of :data:`K_RULE_OPTIONS`.
        """
        if rule not in K_RULE_OPTIONS or rule == self.node.config.get('k_rule', K_RULE_USUAL):
            return
        self.node.config['k_rule'] = rule
        if not self.eval_results:
            return
        previous = self.selected_metric
        self._determine_optimal_k()
        if previous in self.optimal_per_metric:
            self.selected_metric = previous
            self.optimal_k = self.optimal_per_metric[previous]
            self.optimal_algo = self.optimal_algo_per_metric.get(previous)
        if self.optimal_k:
            self.k_combo.setCurrentText(str(self.optimal_k))
        self._update_optimal_label()
        self._update_metric_picks_ui()
        self._refresh_eval_plot()
        if self.optimal_k:
            self.status.setText(
                f"K = {self.optimal_k} by {rule.lower()} — click ② Cluster to apply")


    def _run_clustering(self):
        """Launch the clustering pipeline on a background worker thread.

        Validates the selected K, prepares the cached data reference, disables
        the trigger button, and starts a :class:`_ClusterWorker`.  All drawing
        happens later on the main thread in :meth:`_on_cluster_done` as the
        worker's signals arrive, so the UI never freezes during computation.
        """
        k_text = self.k_combo.currentText()
        sel_k = int(k_text) if k_text else self.optimal_k
        if not sel_k:
            return
        if getattr(self, '_cluster_worker', None) is not None \
                and self._cluster_worker.isRunning():
            return

        elements = self._get_elements()
        enabled = self.node.config.get('enabled_algorithms',
                                       ['K-Means', 'Hierarchical', 'DBSCAN'])

        self.status.setText(f"Clustering with K={sel_k}…")
        plan = eta.cluster_plan(enabled, self._particle_count(),
                                self.node.config.get('dim_reduction', 'None'),
                                prepare=self._data_matrix_cache is None)
        self._prepare_stop(raises=True)
        self._start_job("② Cluster", eta.plan_seconds(plan), message="Starting…")
        self.cluster_btn.setEnabled(False)

        worker = _ClusterWorker(self, sel_k, elements,
                                self._data_matrix_cache, enabled, plan=plan)
        worker.progressed.connect(self._on_cluster_progress)
        worker.done.connect(self._on_cluster_done)
        worker.failed.connect(self._on_cluster_failed)
        worker.decision_needed.connect(self._on_cluster_decision)
        worker.cancelled.connect(self._on_cluster_cancelled)
        worker.finished.connect(self._on_cluster_thread_finished)
        self._cluster_worker = worker
        worker.start()

    def _safe_switch_plan(self, algos, data):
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

    def _assign_metric(self, algo):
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

    def _on_cluster_decision(self, entries):
        """Show the memory notice and pass the answer back to the waiting worker.

        Args:
            entries (list[dict]): Algorithms that cannot fit, from the plan.
        """
        worker = getattr(self, '_cluster_worker', None)
        palette = getattr(_app_theme, 'palette', None) if _app_theme is not None else None
        self.status.setText("Some algorithms need more memory than is free")
        dlg = safe_switch.SafeSwitchDialog(self, entries, palette)
        accepted = dlg.exec() == QDialog.DialogCode.Accepted
        if worker is not None:
            worker.answer(accepted)

    def _on_cluster_cancelled(self):
        """Report that the user cancelled at the memory notice."""
        self.status.setText("Clustering cancelled")

    def _set_progress(self, pct):
        """Set the toolbar progress bar from a 0-100 percentage.

        The underlying bar runs on a high-resolution integer scale
        (``PROGRESS_RESOLUTION`` steps) so fractional percentages from the
        evaluation and bootstrap workers render smoothly with one decimal of
        precision rather than snapping to whole percents.

        Args:
            pct (float): Completion percentage in the range 0-100.
        """
        pct = max(0.0, min(100.0, float(pct)))
        job = getattr(self, '_job', None)
        if job is not None:
            job.report(pct / 100.0)
        self._refresh_bar()

    def _particle_count(self):
        """Number of particles the next run will cluster, as far as is known.

        Returns:
            int: Rows of the prepared matrix, or the input particles before it
            has been prepared, or 0.
        """
        data = getattr(self, '_data_matrix_cache', None)
        if data is not None:
            return len(data)
        try:
            return len((self.node.input_data or {}).get('particle_data', []) or [])
        except Exception:
            _itk_log.exception("Handled exception counting the particles")
            return 0

    def _idle_text(self):
        """What the bar says when nothing runs: how long ② Cluster would take."""
        cfg = getattr(getattr(self, 'node', None), 'config', None)
        if not cfg:
            return "Ready"
        n = self._particle_count()
        algos = cfg.get('enabled_algorithms', ['K-Means', 'Hierarchical', 'DBSCAN'])
        if not n or not algos:
            return "Ready"
        plan = eta.cluster_plan(algos, n, cfg.get('dim_reduction', 'None'),
                                prepare=getattr(self, '_data_matrix_cache', None) is None)
        what = algos[0] if len(algos) == 1 else f"{len(algos)} algorithms"
        return (f"Ready · ② Cluster with {what} on {n:,} particles: "
                f"{eta.rough_text(eta.plan_seconds(plan))}")

    def _eval_seconds(self, algos, metric_names, n, include_prepare):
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

    def _start_job(self, label, prior=None, show_detail=False, message=None):
        """Put a new job in the toolbar bar.

        The job's step messages ("Fitting HDBSCAN…") already show in the
        status line, so by default the bar keeps to what · done · elapsed ·
        time left and fits the toolbar.

        Args:
            label (str): What is running, for example ``"② Cluster"``.
            prior (float or None): Seconds expected before the start.
            show_detail (bool): Also show the job's messages in the bar.
            message (str or None): First message to show.
        """
        self._job = eta.Progress(label, prior, show_detail=show_detail)
        if message:
            self._job.report(0.0, message)
        self._refresh_bar()

    def _end_job(self, label=None):
        """Take a job off the bar and return it.

        Args:
            label (str or None): Only end the job if it is this one, so a job
                that has already been replaced is left alone.

        Returns:
            eta.Progress or None: The job that ended.
        """
        job = getattr(self, '_job', None)
        if job is not None and (label is None or job.label == label):
            self._job = None
            self._refresh_bar()
            return job
        self._refresh_bar()
        return None

    def _refresh_bar(self):
        """Redraw the toolbar bar from the running job, or the idle estimate."""
        bar = getattr(self, 'progress', None)
        if bar is None or not self.isVisible():
            return
        try:
            job = getattr(self, '_job', None)
            stop = getattr(self, 'stop_btn', None)
            if stop is not None:
                stop.setEnabled(job is not None and not self._stop_event.is_set())
            if job is None:
                bar.setValue(0)
                bar.setFormat(self._idle_text())
            else:
                bar.setValue(int(round(job.fraction() * PROGRESS_RESOLUTION)))
                bar.setFormat(job.text())
        except Exception:
            _itk_log.exception("Handled exception refreshing the progress bar")

    def _on_cluster_progress(self, pct, message):
        """Update the progress bar and status text from worker signals.

        Args:
            pct (float): Percent complete (0-100); fractional values are
                rendered at one-decimal resolution.
            message (str): Status message to display.
        """
        job = getattr(self, '_job', None)
        if job is not None:
            job.report(max(0.0, min(100.0, float(pct))) / 100.0, message)
        self._refresh_bar()
        self.status.setText(message)


    def _persist_results_to_node(self, sel_k=None):
        """Store the full clustering state on the workflow node so it is
        saved with the project and restored when the dialog is reopened,
        without re-running the analysis.

        The map and tree sent on with the clusters are read from this run's
        own reduction and hierarchical fit (see
        :mod:`results.cluster.output`), and kept as they are when a later
        bootstrap saves the state again without a new clustering.

        Args:
            sel_k (int): K used for the final clustering, when known.
        """
        if sel_k is not None:
            self._tree_info = tree_info((self._fit_estimators.get('Hierarchical')
                                         if 'Hierarchical' in (self.final_results or {}) else None),
                                        self.node.config.get('hier_linkage', 'ward'))
        try:
            self.node.saved_cluster_state = {
                'final_results': self.final_results,
                'characterisation': self.characterisation,
                'eval_results': self.eval_results,
                'optimal_k': self.optimal_k,
                'optimal_algo': self.optimal_algo,
                'optimal_per_metric': self.optimal_per_metric,
                'optimal_algo_per_metric': self.optimal_algo_per_metric,
                'selected_metric': self.selected_metric,
                'bootstrap_results': self.bootstrap_results,
                'bootstrap_stability': self.bootstrap_stability,
                'cluster_stability': self.cluster_stability,
                'per_sample_eval': self.per_sample_eval,
                'per_sample_optk': self.per_sample_optk,
                'data_matrix': self._data_matrix_cache,
                'raw_matrix': self._raw_matrix,
                'elements_cache': self._elements_cache,
                'elements_filtered': self._elements_filtered,
                'particle_samples': self._particle_samples,
                'particle_indices': self._particle_indices,
                'som_obj': self._som_obj,
                'som_neuron_labels': self._som_neuron_labels,
                'sel_k': sel_k,
                'reduction': getattr(self, '_reduction_info', None),
                'tree': getattr(self, '_tree_info', None),
            }
        except Exception:
            _itk_log.exception("Handled exception in _persist_results_to_node")
            return
        self._send_on()

    def _send_on(self):
        """Record the algorithm shown as the one sent on, and tell connected nodes."""
        algo = self.ov_algo.currentText() if hasattr(self, 'ov_algo') else ''
        if algo:
            self.node.config['output_algorithm'] = algo
        try:
            self.node.output_changed.emit()
        except Exception:
            _itk_log.exception("Handled exception in _send_on")

    def _on_output_unclassified_changed(self, checked):
        """Send the unclassified particles on, or leave them out."""
        self.node.config['output_unclassified'] = bool(checked)
        self._send_on()

    def _on_output_names_changed(self, _index=None):
        """Rename the clusters sent on."""
        self.node.config['output_names'] = self.ov_names.currentData()
        self._send_on()

    def _restore_saved_results(self):
        """Restore a previously saved clustering state from the workflow
        node and redraw the result figures, so reopening the dialog or
        loading a project shows the clustering without re-running it.
        """
        st = getattr(self.node, 'saved_cluster_state', None)
        if not st or not st.get('final_results'):
            return
        try:
            self.final_results = st.get('final_results', {})
            self.characterisation = st.get('characterisation', {})
            self.eval_results = st.get('eval_results', {})
            self.optimal_k = st.get('optimal_k')
            self.optimal_algo = st.get('optimal_algo')
            self.optimal_per_metric = st.get('optimal_per_metric', {})
            self.optimal_algo_per_metric = st.get('optimal_algo_per_metric', {})
            self.selected_metric = st.get('selected_metric')
            self.bootstrap_results = st.get('bootstrap_results', {})
            self.bootstrap_stability = st.get('bootstrap_stability', {})
            self.cluster_stability = st.get('cluster_stability', {})
            self.per_sample_eval = st.get('per_sample_eval', {})
            self.per_sample_optk = st.get('per_sample_optk', {})
            self._data_matrix_cache = st.get('data_matrix')
            self._raw_matrix = st.get('raw_matrix')
            self._elements_cache = st.get('elements_cache', [])
            self._elements_filtered = st.get('elements_filtered', [])
            self._particle_samples = st.get('particle_samples')
            self._particle_indices = st.get('particle_indices')
            self._som_obj = st.get('som_obj')
            self._som_neuron_labels = st.get('som_neuron_labels')
            self._reduction_info = st.get('reduction')
            self._tree_info = st.get('tree')

            data = self._data_matrix_cache
            if data is None:
                return

            if self.eval_results:
                try:
                    self._refresh_eval_plot()
                except Exception:
                    _itk_log.exception("Handled exception in _restore_saved_results")

            self.ov_algo.blockSignals(True)
            self.ov_algo.clear()
            for a in self.characterisation:
                self.ov_algo.addItem(a)
            chosen = self.node.config.get('output_algorithm', '')
            if chosen in self.characterisation:
                self.ov_algo.setCurrentText(chosen)
            elif self.optimal_algo and self.optimal_algo in self.characterisation:
                self.ov_algo.setCurrentText(self.optimal_algo)
            self.ov_algo.blockSignals(False)
            self._refresh_overview_elem_btn()
            self._draw_overview()

            self.export_btn.setEnabled(True)
            self.methods_btn.setEnabled(True)
            self.stab_btn.setEnabled(True)
            sel_k = st.get('sel_k')
            self.status.setText(
                f"Restored clustering results — K={sel_k}" if sel_k
                else "Restored clustering results")

        except Exception:
            _itk_log.exception("Handled exception in _restore_saved_results")
            self.status.setText("Could not restore saved clustering results")

    def _on_cluster_done(self, payload):
        """Finalise clustering results on the main thread and draw all figures.

        Args:
            payload (dict): Result bundle from the worker containing ``data``,
                ``elements_eff`` and ``sel_k``.
        """
        try:
            data = payload['data']
            elements_eff = payload['elements_eff']
            sel_k = payload['sel_k']
            self._data_matrix_cache = data

            _lt = getattr(self, '_live_tab', None)
            if _lt is not None:
                _lt.arm()

            self.node.config['_sample_arr'] = self._particle_samples
            self.node.config['_sample_names'] = (
                list(np.unique(self._particle_samples))
                if self._particle_samples is not None else [])
            self.node.config['_elements_filtered'] = list(
                self._elements_filtered or elements_eff or [])
            self._stamp_fit(data, sel_k)

            self._elements_cache = elements_eff

            prev_sel = list(self.node.config.get(
                'overview_selected_elements', []))
            self.node.config['overview_selected_elements'] = [
                e for e in prev_sel if e in elements_eff
            ]
            self._refresh_overview_elem_btn()

            self.ov_algo.blockSignals(True)
            self.ov_algo.clear()
            for a in self.characterisation:
                self.ov_algo.addItem(a)
            if self.optimal_algo and self.optimal_algo in self.characterisation:
                self.ov_algo.setCurrentText(self.optimal_algo)
            self.ov_algo.blockSignals(False)
            self._draw_overview()

            self.export_btn.setEnabled(True)
            self.methods_btn.setEnabled(True)
            self.stab_btn.setEnabled(True)
            self._set_progress(100.0)
            gmm_fr = self.final_results.get('Gaussian Mixture', {})
            if 'ambiguous' in gmm_fr:
                thr = float(self.node.config.get(
                    'gmm_ambiguous_threshold', 0.7))
                self.status.setText(
                    f"Clustering complete — K={sel_k} — GMM: "
                    f"{gmm_fr['ambiguous']} ambiguous particles "
                    f"(max membership < {thr:.0%})")
            else:
                self.status.setText(f"Clustering complete — K={sel_k}")
            sampled = [fr['sampled'] for fr in self.final_results.values()
                       if isinstance(fr, dict) and fr.get('sampled')]
            if sampled:
                self.status.setText(
                    self.status.text() + " — "
                    + "; ".join(safe_switch.describe(e) for e in sampled))
            self._persist_results_to_node(sel_k)


        except Exception as e:
            QMessageBox.critical(self, "Error", f"Rendering failed:\n{e}")
            self.status.setText("Clustering failed")

    def _stamp_fit(self, data, sel_k):
        """Record what this clustering run fitted, so other tabs can reuse it.

        The ③ Clusters tab shows the same clustering as ② Cluster. Without a
        stamp it has no way to tell that the result already on hand answers its
        own question, so it refits from scratch every time it is opened. The
        stamp carries a fingerprint per algorithm plus the identity of the
        particle set, and the tab adopts these labels only when both match
        exactly.

        Never raises: a missing stamp only costs the other tab a refit.

        Args:
            data (np.ndarray): The prepared matrix that was clustered.
            sel_k (int): The cluster count that was used.
        """
        try:
            from results.cluster.live import fit_fingerprint, index_signature
        except Exception:
            try:
                from .live import fit_fingerprint, index_signature
            except Exception:
                _itk_log.exception("Handled exception importing the fit stamp")
                return
        try:
            cfg = self.node.config
            dr = cfg.get('dim_reduction', 'None')
            arr = np.asarray(data)
            cfg['_fit_stamp'] = {
                'index_sig': index_signature(self._particle_indices),
                'k': int(sel_k),
                'fit_dims': int(arr.shape[1]) if arr.ndim == 2 else None,
                'fit_space': ('scaled features' if dr in (None, 'None')
                              else f'{dr} space'),
                'fingerprints': {
                    algo: fit_fingerprint(cfg, algo, sel_k)
                    for algo in (self.final_results or {})
                },
            }
        except Exception:
            _itk_log.exception("Handled exception stamping the fit")

    def _on_cluster_failed(self, message):
        """Report a worker-thread failure to the user.

        Args:
            message (str): Exception message from the worker.
        """
        QMessageBox.critical(self, "Error", f"Clustering failed:\n{message}")
        self.status.setText("Clustering failed")

    def _on_cluster_thread_finished(self):
        """Clean up after the worker thread terminates (success or failure)."""
        self._end_job("② Cluster")
        self._after_stop()
        self.cluster_btn.setEnabled(True)
        self._cluster_worker = None
        backend = getattr(getattr(self, '_live_tab', None), 'backend', None)
        if backend is not None:
            backend.host_run_ended()

    def closeEvent(self, event):
        """Ensure a running clustering worker finishes before teardown.

        Args:
            event (QCloseEvent): The close event forwarded by Qt.
        """
        for attr in ('_cluster_worker', '_eval_worker', '_bootstrap_worker'):
            w = getattr(self, attr, None)
            if w is not None and w.isRunning():
                w.requestInterruption()
                w.quit()
                if not w.wait(5000):
                    # Last resort: force-stop a stuck worker so it cannot run
                    # into interpreter teardown and crash the GC on exit.
                    w.terminate()
                    w.wait(2000)
        lt = getattr(self, '_live_tab', None)
        backend = getattr(lt, 'backend', None) if lt is not None else None
        if backend is not None:
            try:
                backend.stop()
            except Exception:
                _itk_log.exception("Handled exception stopping the live tab")
        super().closeEvent(event)

    def _live_k_supported(self):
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

    def _update_live_k_availability(self):
        """Enable or disable the Live checkbox based on the current algorithm.

        Called when eval finishes or the algorithm changes.  When live mode is
        not supported, the checkbox is unchecked and disabled with an
        explanatory tooltip so the user understands why.
        """
        ok = self._live_k_supported()
        self.live_k_check.setEnabled(ok)
        if not ok:
            self.live_k_check.setChecked(False)
            enabled = self.node.config.get('enabled_algorithms', [])
            if len(enabled) != 1:
                self.live_k_check.setToolTip(
                    "Live K needs exactly one algorithm selected.")
            else:
                self.live_k_check.setToolTip(
                    f"{enabled[0]} is too slow for live K — use the Cluster "
                    f"button.\nLive K supports Hierarchical and K-Means.")
        else:
            self.live_k_check.setToolTip(
                "Re-cluster live as you drag K.\n"
                "Hierarchical recuts its tree instantly; K-Means refits fast.")

    def _on_k_combo_changed(self, text):
        """Sync the slider to the combo when the combo changes.

        Args:
            text (str): New combo text (the selected K as a string).
        """
        if not text:
            return
        try:
            k = int(text)
        except ValueError:
            _itk_log.exception("Handled exception in _on_k_combo_changed")
            return
        if self.k_slider.value() != k:
            self.k_slider.blockSignals(True)
            self.k_slider.setValue(k)
            self.k_slider.blockSignals(False)
        # Shared parameter set: the chosen K is also the K the "How it works"
        # tab uses, so store it and sync that tab.
        self.node.config['live_k'] = k
        self._sync_live_tab()

    def _on_k_slider_changed(self, k):
        """Sync the combo to the slider and, if live mode is on, schedule a recut.

        Args:
            k (int): New K value from the slider.
        """
        txt = str(k)
        if self.k_combo.currentText() != txt:
            self.k_combo.blockSignals(True)
            idx = self.k_combo.findText(txt)
            if idx >= 0:
                self.k_combo.setCurrentIndex(idx)
            self.k_combo.blockSignals(False)
        self.node.config['live_k'] = k
        self._sync_live_tab()
        if (self.live_k_check.isChecked()
                and self._live_k_supported()
                and self._data_matrix_cache is not None):
            self.status.setText(f"K = {k} …")
            self._live_k_timer.start()

    def _do_live_k(self):
        """Recompute clustering for the current slider K on the main thread.

        Debounced via ``_live_k_timer``.  Hierarchical uses a cached linkage
        tree and recuts with ``fcluster`` (near-instant); K-Means does a fast
        refit.  Both are quick enough to run inline without freezing the UI, so
        no worker thread is needed here — that keeps the animation snappy.
        """
        if self._data_matrix_cache is None or not self._live_k_supported():
            return
        if getattr(self, '_cluster_worker', None) is not None \
                and self._cluster_worker.isRunning():
            self._live_k_timer.start()
            return

        k = self.k_slider.value()
        data = self._data_matrix_cache
        algo = self.node.config['enabled_algorithms'][0]
        cfg = self.node.config

        try:
            if algo == 'Hierarchical':
                labels = self._hier_recut(data, k, cfg)
            else:
                labels = KMeans(
                    n_clusters=k, random_state=42,
                    n_init=cfg.get('kmeans_n_init', 10),
                    max_iter=cfg.get('kmeans_max_iter', 300),
                ).fit_predict(data)

            self.final_results = {algo: {
                'labels': labels,
                'n_clusters': len(np.unique(labels[labels >= 0])),
                'n_noise': int(np.sum(labels == -1)),
            }}
            elements_eff = self._elements_cache or self._get_elements()
            self._characterise(elements_eff, data)
            self._rebuild_display_labels()



            self.ov_algo.blockSignals(True)
            self.ov_algo.clear()
            for a in self.characterisation:
                self.ov_algo.addItem(a)
            self.ov_algo.blockSignals(False)
            self._draw_overview()

            n_cl = self.final_results[algo]['n_clusters']
            self.status.setText(f"Live K = {k}  →  {n_cl} clusters")
        except Exception as e:
            _itk_log.exception("Handled exception in _do_live_k")
            self.status.setText(f"Live K failed: {e}")

    def _hier_recut(self, data, k, cfg):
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
        if self._linkage_cache_key != key or self._linkage_cache is None:
            self._linkage_cache = scipy_linkage(
                data, method=linkage_method, metric=metric)
            self._linkage_cache_key = key
        labels = scipy_fcluster(self._linkage_cache, t=k, criterion='maxclust')
        return labels - 1



    def _build_live_tab(self):
        """Add the interactive '② Cluster' tab (animated clustering).

        The algorithms can be *watched* building their answer, with
        PCA/t-SNE/UMAP projections and 2-D/3-D views, on the same data the
        other tabs use. The authoritative scikit-learn run (toolbar
        "② Cluster" button) still feeds the strips, heatmap, dendrogram and
        export.

        Fully guarded: if the module fails to import the dialog is completely
        unaffected and simply has no live tab.
        """
        self._live_tab = None
        self.live_tab_idx = -1
        try:
            from results.cluster.live import ClusterLiveTab
        except Exception:
            try:
                from .live import ClusterLiveTab
            except Exception:
                _itk_log.exception("Handled exception importing results.cluster.live")
                return
        try:
            self._live_tab = ClusterLiveTab(self)
            self.live_tab_idx = self.tabs.addTab(self._live_tab, "③ Clusters")
        except Exception:
            _itk_log.exception("Handled exception building live tab")
            self._live_tab = None

    def _on_live_tab_shown(self, idx):
        """Refresh the live view's data when its tab is opened."""
        if (getattr(self, '_live_tab', None) is not None
                and idx == getattr(self, 'live_tab_idx', -1)):
            try:
                self._live_tab.refresh_data()
            except Exception:
                _itk_log.exception("Handled exception refreshing live tab")

    def _characterise(self, elements, data):
        """Describe every cluster: its element statistics, composition and samples.

        Args:
            elements (list[str]): The element list used to build the data
                matrix. When the low-detection filter dropped columns this is
                the filtered list (``self._elements_filtered``).
            data (Any): The embedded data matrix (unused here — kept for
                signature compatibility).
        """
        if not self.final_results:
            return
        self.characterisation = {}
        dt = self.node.config.get('data_type_display', 'Counts')
        data_key = DATA_KEY_MAP.get(dt, 'elements')

        particles = self.node.input_data.get('particle_data', [])
        if self._particle_indices is not None:
            particles = [particles[i] for i in np.asarray(self._particle_indices).tolist()
                         if i < len(particles)]
        values = IsotopeValues((p.get(data_key, {}) for p in particles), elements)
        names = codes = None
        if self._particle_samples is not None:
            names, codes = np.unique(self._particle_samples, return_inverse=True)

        for algo, result in self.final_results.items():
            labels = np.asarray(result['labels'])
            self.characterisation[algo] = self._describe_clusters(
                labels, values, elements, names, codes)

        self._rebuild_display_labels()

    @staticmethod
    def _describe_clusters(labels, values, elements, names, codes):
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

    def _rebuild_display_labels(self):
        """Recompute cluster_type_short and cluster_type from stored composition.

        Reads display_min_pct and display_max_isotopes from the current config
        to filter and cap the element list shown in every figure label.  Called
        once at the end of _characterise and again whenever display settings
        change, so labels stay live without re-clustering.
        """
        cfg = self.node.config
        _min_pct = cfg.get('display_min_pct', 1.0)
        _max_iso = int(cfg.get('display_max_isotopes', 4))
        _lm = cfg.get('label_mode', cfg.get('overview_label_mode', 'Symbol'))
        for algo in self.characterisation:
            for cd in self.characterisation[algo].values():
                full_sig = cd.get('composition', [])
                sig = [(e, p) for e, p in full_sig if p >= _min_pct]
                if sig:
                    ctype_full = '  '.join(
                        f"{format_element_label(e, _lm, Renderer.MATHTEXT)} {p:.1f}%"
                        for e, p in sig
                    )
                    ctype_short = '+'.join(
                        format_element_label(e, _lm, Renderer.MATHTEXT)
                        for e, _ in sig[:_max_iso]
                    )
                    if len(sig) > _max_iso:
                        ctype_short += f'+{len(sig) - _max_iso}…'
                else:
                    ctype_full = 'No signal'
                    ctype_short = 'No signal'
                cd['cluster_type'] = ctype_full
                cd['cluster_type_short'] = ctype_short


    def _apply_display_settings(self):
        """Rebuild display labels and redraw all figures without re-clustering.

        Safe to call whenever display-only settings change.  Skips silently if
        no clustering results are available yet.
        """
        if not self.characterisation:
            return
        self._rebuild_display_labels()
        cfg = self.node.config
        self._draw_overview()
        if self.eval_results:
            self._refresh_eval_plot()

    def _run_stability(self):
        """Launch the assignment-stability bootstrap on a worker thread.

        Requires a completed ② Cluster run. The selected algorithm is refit
        at the same K on ``bootstrap_n`` resamples; per-cluster Jaccard and
        per-particle stability scores are shown in a result window when done.
        """
        if getattr(self, '_stability_worker', None) is not None \
                and self._stability_worker.isRunning():
            return
        algo = (self.optimal_algo
                if self.optimal_algo in self.final_results
                else next(iter(self.final_results), None))
        if not algo or self._data_matrix_cache is None:
            QMessageBox.information(
                self, "Stability",
                "Run ② Cluster first — stability refits the final model.")
            return
        if algo == 'SOM':
            QMessageBox.information(
                self, "Stability",
                "Stability bootstrap is not supported for SOM.")
            return
        labels = self.final_results[algo].get('labels')
        if labels is None or len(labels) != len(self._data_matrix_cache):
            QMessageBox.information(
                self, "Stability", "No labels available — re-run ② Cluster.")
            return
        cfg = self.node.config
        n_boot = int(cfg.get('bootstrap_n', 50))
        seed = int(cfg.get('bootstrap_seed', 42))
        sel_k = int(self.final_results[algo].get('n_clusters')
                    or cfg.get('min_clusters', 2))

        self._prepare_stop(raises=False)
        self.stab_btn.setEnabled(False)
        self.bs_btn.setEnabled(False)
        self._start_job("↻ Stability",
                        n_boot * eta.predict(algo, len(self._data_matrix_cache)),
                        show_detail=False, message=f"0/{n_boot}")
        self.eval_btn.setEnabled(False)
        self.cluster_btn.setEnabled(False)
        self.status.setText(
            f"Bootstrapping assignment stability (n={n_boot})…")

        worker = _StabilityWorker(self, self._data_matrix_cache, algo,
                                  sel_k, labels, n_boot, seed)
        worker.progressed.connect(self._on_cluster_progress)
        worker.done.connect(self._on_stability_done)
        worker.failed.connect(self._on_stability_failed)
        worker.finished.connect(self._on_stability_thread_finished)
        self._stability_worker = worker
        worker.start()

    def _cancel_stability(self):
        """Request cooperative cancellation of the stability worker."""
        if getattr(self, '_stability_worker', None) is not None:
            self._stability_worker.cancel()
            self.status.setText("Stopping stability bootstrap…")

    def _on_stability_done(self, payload):
        """Store stability results, persist them, and show the result window.

        Args:
            payload (dict): Bundle from :class:`_StabilityWorker` with
                ``cluster_jaccard``, ``particle_stability``, ``algo``,
                ``n_boot`` and a ``cancelled`` flag.
        """
        self.cluster_stability = payload
        self._persist_results_to_node()
        ps = np.asarray(payload.get('particle_stability', []))
        cj = payload.get('cluster_jaccard', {})
        if ps.size and cj:
            n_stable = sum(1 for v in cj.values() if v >= 0.85)
            prefix = ("Stability stopped early"
                      if payload.get('cancelled') else "Stability done")
            self.status.setText(
                f"{prefix} (B={payload.get('n_boot', 0)}) — "
                f"{n_stable}/{len(cj)} clusters ≥ 0.85 Jaccard · "
                f"mean particle stability {ps.mean():.0%}")
            self._show_stability_dialog()
        else:
            self.status.setText("Stability done — no results to display.")

    def _on_stability_failed(self, message):
        """Report a stability-worker failure to the user.

        Args:
            message (str): Exception message from the worker.
        """
        QMessageBox.critical(self, "Error", f"Stability failed:\n{message}")
        self.status.setText("Stability failed")

    def _on_stability_thread_finished(self):
        """Restore the toolbar and progress state after the worker exits."""
        self.stab_btn.setEnabled(True)
        self.bs_btn.setEnabled(bool(self.eval_results))
        self._end_job("↻ Stability")
        self._after_stop()
        self.eval_btn.setEnabled(True)
        self.cluster_btn.setEnabled(True)
        self._stability_worker = None

    def _show_stability_dialog(self):
        """Open a window with the stability figure (Jaccard bars + histogram)."""
        if not self.cluster_stability:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Clustering — Assignment Stability")
        dlg.setMinimumSize(900, 560)
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        vl = QVBoxLayout(dlg)
        vl.setContentsMargins(6, 6, 6, 6)
        fig = Figure(figsize=(12, 7), dpi=110, tight_layout=True)
        canvas = _SafeFigureCanvas(fig)
        vl.addWidget(canvas, stretch=1)
        btn_hl = QHBoxLayout()
        dl_btn = QPushButton("💾  Save Figure…")
        dl_btn.setStyleSheet(
            "QPushButton { background:#2563EB; color:white; padding:5px 12px; "
            "border-radius:4px; font-size:11px; }")
        dl_btn.clicked.connect(
            lambda: download_matplotlib_figure(fig, dlg, 'stability.png'))
        btn_hl.addStretch()
        btn_hl.addWidget(dl_btn)
        vl.addLayout(btn_hl)
        _draw_stability(fig, self.cluster_stability, self.node.config)
        canvas.draw()
        dlg.show()

    def _export_results(self):
        """Export the clustering results to a workbook or a JSON file.

        Excel is the default because the results are table-shaped — the
        characterisation is what goes into a paper, and a workbook opens
        without tooling. JSON stays available for an exact round-trip, since a
        workbook flattens the nesting and rounds for display.
        """
        from PySide6.QtWidgets import QFileDialog

        path, selected = QFileDialog.getSaveFileName(
            self, "Export Results", "clustering_analysis.xlsx",
            "Excel workbook (*.xlsx);;JSON (*.json);;All Files (*)")
        if not path:
            return
        wants_json = path.lower().endswith('.json') or 'JSON' in (selected or '')
        if not wants_json:
            if not path.lower().endswith('.xlsx'):
                path += '.xlsx'
            self._export_results_xlsx(path)
            return
        if not path.lower().endswith('.json'):
            path += '.json'
        self._export_results_json(path)

    def _export_results_xlsx(self, path):
        """Write the results as a multi-sheet Excel workbook.

        Args:
            path (str): Destination ``.xlsx`` path.
        """
        try:
            try:
                from results.cluster.export_workbook import export_workbook
            except ImportError:
                from .export_workbook import export_workbook
            sheets = export_workbook(self, path)
            QMessageBox.information(
                self, "Success",
                "Exported to: %s\n\nSheets: %s" % (path, ', '.join(sheets)))
        except ImportError:
            _itk_log.exception("openpyxl unavailable for the workbook export")
            QMessageBox.critical(
                self, "Error",
                "Excel export needs the openpyxl package.\n"
                "Choose JSON in the file dialog instead.")
        except Exception as e:
            _itk_log.exception("workbook export failed")
            QMessageBox.critical(self, "Error", f"Export failed: {e}")

    def _export_results_json(self, path):
        """Write the results as a single nested JSON document.

        Args:
            path (str): Destination ``.json`` path.
        """
        import json

        try:
            export = {
                'configuration': self.node.config,
                'optimal_k': self.optimal_k,
                'optimal_algorithm': self.optimal_algo,
                'evaluation_results': self.eval_results,
                'cluster_characterisation': {},
            }
            gmm_fr = self.final_results.get('Gaussian Mixture', {})
            if gmm_fr.get('proba') is not None:
                mp = np.asarray(gmm_fr['max_proba'])
                export['gmm_soft_membership'] = {
                    'ambiguous_threshold': self.node.config.get(
                        'gmm_ambiguous_threshold', 0.7),
                    'ambiguous_count': gmm_fr.get('ambiguous'),
                    'mean_max_probability': float(mp.mean()),
                    'max_probability_per_particle': [
                        round(float(v), 4) for v in mp],
                    'membership_probabilities': np.round(
                        np.asarray(gmm_fr['proba']), 4).tolist(),
                }
            if self.cluster_stability:
                cs = self.cluster_stability
                ps = np.asarray(cs.get('particle_stability', []))
                export['assignment_stability'] = {
                    'algorithm': cs.get('algo'),
                    'n_bootstrap': cs.get('n_boot'),
                    'cluster_jaccard': {
                        str(c): round(float(v), 4)
                        for c, v in (cs.get('cluster_jaccard') or {}).items()},
                    'mean_particle_stability': (
                        float(ps.mean()) if ps.size else None),
                    'particle_stability': [
                        round(float(v), 4) for v in ps],
                }
            for algo, clusters in self.characterisation.items():
                export['cluster_characterisation'][algo] = {}
                for cid, cd in clusters.items():
                    entry = {
                        'cluster_label': _cluster_label_short(cid),
                        'cluster_type': cd['cluster_type'],
                        'particle_count': cd['particle_count'],
                        'dominant_elements': cd['dominant_elements'],
                    }
                    if cd.get('sample_breakdown'):
                        entry['sample_breakdown'] = cd['sample_breakdown']
                    export['cluster_characterisation'][algo][str(cid)] = entry
            with open(path, 'w') as f:
                json.dump(export, f, indent=2, default=str)
            QMessageBox.information(self, "Success", f"Exported to: {path}")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Export failed: {e}")


    def _export_methods(self):
        """Preview and export an auto-generated methods paragraph.

        Builds a publication-ready description of the current preprocessing,
        algorithm and K-selection settings via
        :func:`build_methods_paragraph`, previews it in a dialog, and offers
        to copy it to the clipboard or save it as a text file together with a
        sibling settings JSON for exact reproducibility.
        """
        from PySide6.QtWidgets import QFileDialog, QPlainTextEdit, QApplication
        import json
        import os

        data = self._data_matrix_cache
        elements = getattr(self, '_elements_filtered', None) or []
        algo = (self.optimal_algo
                or self.node.config.get('selected_algorithm'))
        text = build_methods_paragraph(
            self.node.config,
            optimal_k=self.optimal_k,
            algorithm=algo,
            n_particles=data.shape[0] if data is not None else None,
            n_elements=len(elements) or None,
            sampled=((self.final_results or {}).get(algo) or {}).get('sampled'),
        )

        dlg = QDialog(self)
        dlg.setWindowTitle("Methods Export")
        dlg.resize(680, 480)
        lay = QVBoxLayout(dlg)
        edit = QPlainTextEdit(text)
        edit.setReadOnly(True)
        lay.addWidget(edit)

        row = QHBoxLayout()
        copy_btn = QPushButton("Copy")
        save_btn = QPushButton("Save…")
        close_btn = QPushButton("Close")
        row.addStretch()
        row.addWidget(copy_btn)
        row.addWidget(save_btn)
        row.addWidget(close_btn)
        lay.addLayout(row)

        def _copy():
            """Copy the methods text to the system clipboard."""
            QApplication.clipboard().setText(edit.toPlainText())
            self.status.setText("Methods paragraph copied to clipboard")

        def _save():
            """Save the methods text and a sibling settings JSON."""
            path, _ = QFileDialog.getSaveFileName(
                dlg, "Save Methods", "clustering_methods.txt",
                "Text (*.txt);;All Files (*)")
            if not path:
                return
            try:
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(edit.toPlainText())
                json_path = os.path.splitext(path)[0] + '_settings.json'
                with open(json_path, 'w', encoding='utf-8') as f:
                    json.dump(self.node.config, f, indent=2, default=str)
                QMessageBox.information(
                    dlg, "Success",
                    f"Saved:\n{path}\n{json_path}")
            except Exception as e:
                QMessageBox.critical(dlg, "Error", f"Save failed: {e}")

        copy_btn.clicked.connect(_copy)
        save_btn.clicked.connect(_save)
        close_btn.clicked.connect(dlg.accept)
        dlg.exec()
        release_window(dlg)


class ClusteringPlotNode(QObject):
    """Clustering analysis node with matplotlib figures."""

    position_changed = Signal(object)
    configuration_changed = Signal()
    output_changed = Signal()
    """Emitted when the clusters sent to connected nodes change."""

    DEFAULT_CONFIG = {
        'data_type_display': 'Counts',
        'scaling': 'CLR',
        'output_algorithm': '',
        'output_names': 'composition',
        'output_unclassified': True,
        'dim_reduction': 'None',
        'dim_reduction_params': {},
        'filter_zeros': True,
        'min_particle_type_count': 5,
        'cluster_color_by': 'Cluster',
        'bootstrap_n': 50,
        'bootstrap_seed': 42,
        'selected_algorithm': 'K-Means',
        'enabled_algorithms': ['K-Means'],
        'kmeans_n_init': 10,
        'kmeans_max_iter': 300,
        'hier_linkage': 'ward',
        'hier_metric': 'euclidean',
        'dbscan_eps': 0.5,
        'dbscan_min_samples': 5,
        'dbscan_metric': 'euclidean',
        'hdbscan_min_cluster_size': 5,
        'hdbscan_min_samples': 5,
        'hdbscan_metric': 'euclidean',
        'spectral_n_neighbors': 10,
        'spectral_affinity': 'rbf',
        'mbkm_n_init': 3,
        'mbkm_batch_size': 1024,
        'mbkm_max_iter': 100,
        'birch_threshold': 0.5,
        'birch_branching_factor': 50,
        'meanshift_auto_bw': True,
        'meanshift_bandwidth': 1.0,
        'meanshift_min_bin_freq': 1,
        'optics_min_samples': 5,
        'optics_metric': 'euclidean',
        'optics_cluster_method': 'xi',
        'gmm_covariance_type': 'full',
        'som_size': SOM_SIZE_AUTO,
        'som_init': SOM_INIT_LINEAR,
        'som_training': SOM_TRAIN_BATCH,
        'som_rounds': 20,
        'som_rows': 10,
        'som_cols': 10,
        'som_sigma': 1.0,
        'som_lr': 0.5,
        'som_n_iter': 2000,
        'som_final_algo': 'Hierarchical (Ward)',
        'y_axis_unit': 'count',
        'min_clusters': 2,
        'max_clusters': 20,
        'auto_select_k': True,
        'enabled_metrics': list(DEFAULT_METRICS),
        'k_rule': K_RULE_USUAL,
        'font_family': 'Times New Roman',
        'font_size': 12,
        'font_bold': False,
        'font_italic': False,
        'font_color': '#000000',
        'label_mode': 'Symbol',
        'overview_view':            'Strips',
        'overview_colormap':        'YlOrRd',
        'overview_show_values':     True,
        'display_min_pct':             1.0,
        'display_max_isotopes':        4,
        'overview_group_by_dominant':  True,
        'overview_selected_elements': [],
        'overview_panel_metric':       'Detections',
        'overview_show_sample_strip':  True,
        'overview_label_mode':         'Symbol',
    }

    def __init__(self, parent_window=None):
        super().__init__()
        self.title = "Clustering Analysis"
        self.node_type = "clustering_plot"
        self.parent_window = parent_window
        self.position = None
        self._has_input = True
        self._has_output = True
        self.input_channels = ["input"]
        self.output_channels = ["output"]
        from results.shared_plot_utils import deep_copy_config
        self.config = deep_copy_config(self.DEFAULT_CONFIG)
        self.input_data = None
        self.plot_widget = None

    def set_position(self, pos):
        if self.position != pos:
            self.position = pos
            self.position_changed.emit(pos)

    def upgrade_restored_config(self):
        """Keep a project saved before Auto map size and Linear start as it was.

        Such a project has no ``som_size`` or ``som_init``; it is given the
        Manual size and Random start it was fitted with, in the node settings
        and in a saved sweep set-up, so its maps come out exactly as before.
        New nodes start from :attr:`DEFAULT_CONFIG`, which picks Auto and
        Linear.
        """
        cfg = self.config if isinstance(self.config, dict) else None
        if cfg is not None:
            for key, value in SOM_LEGACY.items():
                cfg.setdefault(key, value)
        state = getattr(self, '_cluster_test_state', None)
        som = ((state or {}).get('algos') or {}).get('SOM') if isinstance(state, dict) else None
        if isinstance(som, dict) and isinstance(som.get('params'), dict):
            for key, value in SOM_LEGACY.items():
                som['params'].setdefault(key, [value])

    def configure(self, parent_window):
        self._active_dialog = ClusteringDisplayDialog(self, parent_window)
        self._active_dialog.show()
        return True

    def process_data(self, input_data):
        if not input_data:
            return
        input_data = units.convert_input(input_data)
        self.input_data = input_data
        self.configuration_changed.emit()

    def get_output_data(self):
        """The particles with each cluster as a sample (see :mod:`results.cluster.output`).

        ``None`` until a clustering has been run on the current input.
        """
        from results.cluster.output import cluster_output
        try:
            return cluster_output(self.input_data, getattr(self, 'saved_cluster_state', None),
                                  self.config)
        except Exception:
            _itk_log.exception("Handled exception in ClusteringPlotNode.get_output_data")
            return None
