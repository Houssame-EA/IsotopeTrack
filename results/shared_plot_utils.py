import re
import enum
import math
import copy
import numpy as np
import pandas as pd
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as _FigureCanvasBase
from matplotlib.patches import Rectangle
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPen, QTextDocument
from PySide6.QtWidgets import (
    QColorDialog, QFileDialog, QMessageBox, QDialog, QVBoxLayout,
    QHBoxLayout, QFormLayout, QGroupBox, QLabel, QComboBox,
    QSpinBox, QCheckBox, QPushButton, QLineEdit, QWidget,
    QDialogButtonBox
)
from PySide6.QtCore import Qt, QObject, QEvent, QTimer
import pyqtgraph as pg
from utils.unit import units as app_units
from results.utils_sort import sort_isotopes_by_mass
import logging
_itk_log = logging.getLogger("IsotopeTrack.results.shared_plot_utils")


def compute_bin_edges_fixed_geo(values, bin_width, log_x=False, bin_mode='geometric'):
    """Compute bin edges for a single array of (possibly log-transformed) values.

    Geometric mode always uses a fixed 0.1-decade bin width (10 bins per decade), ignoring
    ``bin_width`` (used by Histogram / Element Bar Chart nodes).

    Args:
        values:   1-D array of already-prepared values (log10-transformed when log_x=True).
        bin_width: Bin width in data units for Linear mode; ignored for Geometric mode
                   (which always uses a fixed 0.1-decade width).
        log_x:    When True, values are already in log10 space.
        bin_mode: 'geometric' = equal-width bins in log₁₀ space (0.1-decade fixed);
                  'linear'    = equal-width bins in data units using bin_width.
                  These are independent of log_x: all four (mode × axis) combos are valid.

    Returns:
        np.ndarray of bin edges in the same coordinate space as *values*, with ≥2 elements.
    """
    arr = np.asarray(values, dtype=float)
    arr = arr[np.isfinite(arr)]
    if len(arr) == 0:
        return np.array([0.0, max(float(bin_width), 1.0)])
    v_min = float(np.nanmin(arr))
    v_max = float(np.nanmax(arr))

    if bin_mode == 'geometric':
        GEO_BW = 0.1
        if log_x:
            # Values already in log space → bin directly.
            start = np.floor(v_min / GEO_BW) * GEO_BW
            stop  = np.ceil(v_max  / GEO_BW) * GEO_BW + GEO_BW
            edges = np.arange(start, stop, GEO_BW)  # log-space edges
        else:
            # Values in linear space → compute in log space, return as linear.
            safe_min = max(v_min, 1e-300)
            safe_max = max(v_max, 1e-300)
            log_min = float(np.log10(safe_min))
            log_max = float(np.log10(safe_max))
            start = np.floor(log_min / GEO_BW) * GEO_BW
            stop  = np.ceil(log_max  / GEO_BW) * GEO_BW + GEO_BW
            log_edges = np.arange(start, stop, GEO_BW)
            edges = 10.0 ** log_edges  # convert to linear space
    else:
        # Linear mode: equal-width additive bins.
        bw = float(bin_width) if float(bin_width) > 0 else 1.0
        if log_x:
            # Values in log space → compute linear edges, return as log-space.
            real_min = 10.0 ** v_min
            real_max = 10.0 ** v_max
            r_start = np.floor(real_min / bw) * bw
            r_stop  = np.ceil(real_max  / bw) * bw + bw
            real_edges = np.arange(r_start, r_stop, bw)
            real_edges = real_edges[real_edges > 0]
            if len(real_edges) < 2:
                return np.array([v_min - 0.5, v_max + 0.5])
            edges = np.log10(real_edges)  # log-space edges (unequal widths)
        else:
            # Values in linear space → pure linear edges.
            start = np.floor(v_min / bw) * bw
            stop  = np.ceil(v_max  / bw) * bw + bw
            edges = np.arange(start, stop, bw)

    if len(edges) < 2:
        fallback = float(bin_width) if float(bin_width) > 0 else 1.0
        edges = np.array([v_min - fallback, v_max + fallback])
    return edges


def compute_global_bin_edges_fixed_geo(all_values_list, bin_width, log_x=False, bin_mode='geometric'):
    """Compute shared bin edges from multiple value arrays.

    Ensures all histograms in a multi-element or multi-sample view share
    the same bin edges, keeping x-axis comparison scientifically valid.

    Args:
        all_values_list: List of 1-D prepared (possibly log-transformed) arrays.
        bin_width: Desired bin width (data units for Linear mode; ignored for Geometric).
        log_x: Whether values are already in log10 space.
        bin_mode: 'geometric' or 'linear' — see compute_bin_edges_fixed_geo.

    Returns:
        np.ndarray of shared bin edges, or None when no valid data found.
    """
    arrays = [np.asarray(v, dtype=float) for v in all_values_list if v is not None]
    if not arrays:
        return None
    combined = np.concatenate(arrays)
    combined = combined[np.isfinite(combined)]
    if len(combined) == 0:
        return None
    return compute_bin_edges_fixed_geo(combined, bin_width, log_x, bin_mode=bin_mode)


def compute_bin_edges_width_geo(values, bin_width, log_x=True, bin_mode='geometric'):
    """Compute bin edges anchored to clean grid boundaries.

    Unlike :func:`compute_bin_edges_fixed_geo`, Geometric mode here uses the
    user-supplied ``bin_width`` (in log₁₀ units) rather than a fixed 0.25
    decade (used by the Molar Ratio node).

    bin_mode and log_x are independent — all four combinations are valid:

    - bin_mode='geometric', log_x=True : values in log space; bin_width in log₁₀
      units → equal-width log bins drawn on a log axis (bars look even).
    - bin_mode='geometric', log_x=False: values in linear space; bin_width in
      log₁₀ units → compute in log space, return linear edges (bars look uneven
      on a linear axis).
    - bin_mode='linear',    log_x=False: values in linear space; bin_width in
      ratio units → equal-width linear bins (bars look even on a linear axis).
    - bin_mode='linear',    log_x=True : values in log space; bin_width in ratio
      units → compute linear edges then log-transform (bars look uneven on a log
      axis).

    Args:
        values:    1-D array already in plot-space (log10 when log_x=True).
        bin_width: Bin width in log₁₀ units (Geometric mode) or ratio units
                   (Linear mode).
        log_x:     True when values are log10-transformed.
        bin_mode:  'geometric' or 'linear'.

    Returns:
        np.ndarray of bin edges in the same coordinate space as *values*, ≥2 elements.
    """
    arr = np.asarray(values, dtype=float)
    arr = arr[np.isfinite(arr)]
    if len(arr) == 0:
        return np.array([0.0, 1.0])
    v_min, v_max = float(np.nanmin(arr)), float(np.nanmax(arr))
    bw = max(float(bin_width), 1e-9)

    if bin_mode == 'geometric':
        if log_x:
            # Values already in log space; bw is in log₁₀ units.
            start = np.floor(v_min / bw) * bw
            stop  = np.ceil(v_max  / bw) * bw + bw
            edges = np.arange(start, stop, bw)
        else:
            # Values in linear space; compute log-space edges, return linear.
            safe_min = max(v_min, 1e-300)
            safe_max = max(v_max, 1e-300)
            log_min = float(np.log10(safe_min))
            log_max = float(np.log10(safe_max))
            start = np.floor(log_min / bw) * bw
            stop  = np.ceil(log_max  / bw) * bw + bw
            log_edges = np.arange(start, stop, bw)
            edges = 10.0 ** log_edges
    else:  # linear
        if log_x:
            # Values in log space; bw is in ratio units; return log-space edges.
            real_min = 10.0 ** v_min
            real_max = 10.0 ** v_max
            r_start = np.floor(real_min / bw) * bw
            r_stop  = np.ceil(real_max  / bw) * bw + bw
            real_edges = np.arange(r_start, r_stop, bw)
            real_edges = real_edges[real_edges > 0]
            if len(real_edges) < 2:
                return np.array([v_min - 0.5, v_max + 0.5])
            edges = np.log10(real_edges)
        else:
            # Values in linear space; bw is in ratio units.
            start = np.floor(v_min / bw) * bw
            stop  = np.ceil(v_max  / bw) * bw + bw
            edges = np.arange(start, stop, bw)

    if len(edges) < 2:
        edges = np.array([v_min - bw, v_max + bw])
    return edges


def compute_global_bin_edges_width_geo(all_values_list, bin_width, log_x=True, bin_mode='geometric'):
    """Compute shared bin edges from multiple per-sample arrays.

    Ensures every panel in a multi-sample view uses identical bin boundaries
    so x-axis alignment is exact and counts are directly comparable.

    Args:
        all_values_list: List of 1-D prepared (possibly log-transformed) arrays.
        bin_width:       Bin width in log₁₀ units (Geometric) or ratio units (Linear).
        log_x:           Whether values are already in log10 space.
        bin_mode:        'geometric' or 'linear' — see compute_bin_edges_width_geo.

    Returns:
        np.ndarray of shared bin edges, or None when no valid data.
    """
    arrays = [np.asarray(v, dtype=float) for v in all_values_list
              if v is not None and len(v) > 0]
    if not arrays:
        return None
    combined = np.concatenate(arrays)
    combined = combined[np.isfinite(combined)]
    if len(combined) == 0:
        return None
    return compute_bin_edges_width_geo(combined, bin_width, log_x, bin_mode=bin_mode)


def deep_copy_config(cfg):
    """Return a fully independent copy of a config dict.

    A shallow ``dict(cfg)`` would leave nested values (e.g. ``element_colors``,
    ``sample_colors``, ``custom_titles``, ``element_groups``) shared between
    figures, so editing one figure's settings would bleed into the others. A
    deep copy keeps every figure's settings independent. Falls back to a shallow
    copy only if deep copy fails.

    This matters at **node construction** as much as per-figure: a viz node
    doing ``self.config = dict(DEFAULT_CONFIG)`` aliases every nested dict in
    the class-level ``DEFAULT_CONFIG``, so anything that mutates one in place
    -- notably :func:`seed_suggested_element_colors`, which does
    ``config.setdefault('element_colors', {})`` and writes into whatever comes
    back -- silently writes into the shared class default. That leaked
    classifier bucket colors across every instance of a node class for the
    process lifetime, and persisted them into all of them. Node ``__init__``
    must use this, never ``dict(...)``.
    """
    if not cfg:
        return {}
    try:
        return copy.deepcopy(dict(cfg))
    except Exception:
        _itk_log.exception("Handled exception in deep_copy_config")
        return dict(cfg)


#: Back-compat alias -- this helper was private before it was needed across
#: modules (viz node ``__init__``s). Kept so any existing internal reference
#: keeps resolving.
_deep_copy_config = deep_copy_config


class _HideOnCloseFilter(QObject):
    """Event filter: closing a figure window hides it instead of destroying it.

    Installed on a figure dialog so its window close button keeps the window
    (and all its state) alive. Set ``dialog._force_close = True`` to allow a
    real close/teardown (e.g. when the owning node is deleted).
    """

    def eventFilter(self, obj, event):
        try:
            if (event.type() == QEvent.Type.Close
                    and not getattr(obj, '_force_close', False)):
                view = getattr(obj, '_owner_view', None)
                if view is not None:
                    capture_view_thumbnail(view)
                else:
                    capture_figure_thumbnail(getattr(obj, '_owner_node', None), obj)
                event.ignore()
                obj.hide()
                return True
        except Exception:
            _itk_log.exception("Handled exception in _HideOnCloseFilter")
        return False


def _figure_alive(dlg):
    """Return True if the dialog's underlying C++ object still exists."""
    if dlg is None:
        return False
    try:
        dlg.objectName()
        return True
    except RuntimeError:
        return False


def capture_figure_thumbnail(node, dlg):
    """Grab a small snapshot of the figure's plot for the node hover preview.

    Stored on the node as ``_figure_thumbnail`` (a QPixmap). Called after a
    figure is shown and again when it is hidden, so the preview reflects the
    user's latest view. Best-effort: never raises.
    """
    if node is None or not _figure_alive(dlg):
        return
    try:
        widget = (getattr(dlg, 'pw', None)
                  or getattr(dlg, 'plot_widget', None)
                  or dlg.findChild(_FigureCanvasBase)
                  or dlg)
        pm = widget.grab()
        if pm is None or pm.isNull():
            return
        node._figure_thumbnail = pm.scaledToWidth(400, Qt.SmoothTransformation)
    except Exception:
        _itk_log.exception("Handled exception in capture_figure_thumbnail")


def _connect_thumb_refresh(node, dlg):
    """Re-capture the thumbnail (debounced) whenever the figure changes.

    The slot is kept on the window so :func:`_tear_down` can disconnect it:
    a connection held by the node's signal would otherwise keep a destroyed
    window, and everything it draws, alive for as long as the node lives.
    """
    if getattr(dlg, '_thumb_refresh_connected', False):
        return
    try:
        def refresh(n=node, d=dlg):
            QTimer.singleShot(450, lambda: capture_figure_thumbnail(n, d))
        node.configuration_changed.connect(refresh)
        dlg._thumb_refresh_connected = True
        dlg._thumb_refresh_slot = (node, refresh)
    except Exception:
        _itk_log.exception("Handled exception in _connect_thumb_refresh")


def _disconnect_thumb_refresh(dlg) -> None:
    """Undo :func:`_connect_thumb_refresh` for a window that is going away."""
    held = getattr(dlg, '_thumb_refresh_slot', None)
    if not held:
        return
    node, slot = held
    try:
        node.configuration_changed.disconnect(slot)
    except (RuntimeError, TypeError):
        pass
    dlg._thumb_refresh_slot = None
    dlg._thumb_refresh_connected = False


def maybe_warn_classifier_wip(node, parent=None):
    """Tell the user once that this node ignores an attached classifier.

    Nine viz node types embed the shared classifier role picker but never
    read it (see ``classifier_view.CLASSIFIER_WIP_NODE_TYPES``). Rather than
    let them render confident nonsense from bucket-collapsed compositions,
    they now strip the classifier structure out entirely and plot exactly
    what they would have plotted with no classifier attached -- which is
    correct, but invisible, and would otherwise look like the classifier
    silently failing.

    Only fires when a classifier is actually upstream, so a plain workflow
    never sees it. Gated by a per-node-TYPE QSettings flag, matching the
    app's existing "don't show again" pattern
    (``tools/dilution_utils.py``, ``maybe_show_classifier_onboarding``):
    the question is "has this user been told about THIS chart type", not
    "does this node instance need telling", so it must not be per-instance
    or per-project.

    Args:
        node: The viz node whose figure is being opened.
        parent: Parent widget for the modal (may be None).
    """
    from results import classifier_view as cv
    node_type = getattr(node, 'node_type', None)
    if not cv.classifier_support_is_wip(node_type):
        return
    # The node's own input_data has already been declassified by its
    # process_data, so ask the raw upstream flag it stashed at that moment.
    if not getattr(node, '_classifier_was_stripped', False):
        return
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QCheckBox, QMessageBox
    key = f"hide_classifier_wip_notice_{node_type}"
    settings = QSettings("IsotopeTrack", "IsotopeTrack")
    if settings.value(key, False, type=bool):
        return
    title = (getattr(node, 'title', None) or node_type or 'This chart')
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Information)
    box.setWindowTitle("Classifier not supported by this chart yet")
    box.setText(
        f"<b>{title}</b> does not support the Particle Classifier yet.<br><br>"
        "A classifier is connected upstream, but this chart is ignoring it "
        "completely: it is plotting the original isotopes, exactly as if no "
        "classifier were attached. Group names will not appear, and "
        "double-counted particles are counted once.<br><br>"
        "This is deliberate. Reading classifier output without support for "
        "it would show one synthetic \"isotope\" per group and produce "
        "misleading numbers.<br><br>"
        "Charts that <i>do</i> support the classifier today: histogram, "
        "element bar chart, box plot, heatmap, and correlation matrix.")
    dont_show = QCheckBox("Don't show this again for this chart type")
    box.setCheckBox(dont_show)
    box.addButton("OK", QMessageBox.ButtonRole.AcceptRole)
    box.exec()
    release_window(box)
    if dont_show.isChecked():
        settings.setValue(key, True)


def show_persistent_figure(node, factory, _parent_window=None):
    """Open a node's figure, reusing one window and hiding (not killing) it.

    The first call builds the dialog via ``factory()`` and caches it on the
    node as ``_figure_dialog``; an event filter makes the window's close button
    hide it. Later calls re-show that same window with all its state intact,
    so a figure reopens exactly as the user left it (and nothing is destroyed,
    which also avoids the PySide6 teardown segfault).
    """
    dlg = getattr(node, '_figure_dialog', None)
    if not _figure_alive(dlg):
        dlg = factory()
        node._figure_dialog = dlg
        flt = _HideOnCloseFilter(dlg)
        dlg._hide_on_close_filter = flt
        dlg.installEventFilter(flt)
        _connect_thumb_refresh(node, dlg)
        _itk_log.info("Figure window CREATED for %s", type(node).__name__)
    else:
        _itk_log.info("Figure window REUSED for %s", type(node).__name__)
    dlg._owner_node = node
    try:
        dlg.setAttribute(Qt.WA_DontShowOnScreen, False)
    except Exception:
        pass
    dlg.show()
    dlg.raise_()
    dlg.activateWindow()
    QTimer.singleShot(350, lambda: capture_figure_thumbnail(node, dlg))
    # Deferred: a modal raised inline here would block the first paint, and
    # that exact mistake already cost a debugging session on the correlation
    # scatter's zero-handling advisory.
    QTimer.singleShot(0, lambda: maybe_warn_classifier_wip(node, dlg))
    return dlg


def prime_figure_thumbnail(node, factory):
    """Build a figure off-screen once so its hover thumbnail exists before the
    user opens it. The window is kept hidden and reused on the next real open.
    """
    if getattr(node, '_figure_thumbnail', None) is not None:
        return
    if getattr(node, '_figures', None):
        return
    if _figure_alive(getattr(node, '_figure_dialog', None)):
        return
    try:
        dlg = factory()
        node._figure_dialog = dlg
        dlg._owner_node = node
        flt = _HideOnCloseFilter(dlg)
        dlg._hide_on_close_filter = flt
        dlg.installEventFilter(flt)
        _connect_thumb_refresh(node, dlg)
        dlg.setAttribute(Qt.WA_DontShowOnScreen, True)
        dlg.show()
        QTimer.singleShot(300, lambda: _finish_prime(node, dlg))
        _itk_log.info("Figure thumbnail PRIMED for %s", type(node).__name__)
    except Exception:
        _itk_log.exception("Handled exception in prime_figure_thumbnail")


def _finish_prime(node, dlg):
    """Capture the primed thumbnail, then keep the window hidden + ready.

    If the user opened the figure for real during the off-screen build (which
    clears WA_DontShowOnScreen), leave it visible instead of hiding it.
    """
    try:
        capture_figure_thumbnail(node, dlg)
    finally:
        try:
            if dlg.testAttribute(Qt.WA_DontShowOnScreen):
                dlg.hide()
                dlg.setAttribute(Qt.WA_DontShowOnScreen, False)
        except Exception:
            _itk_log.exception("Handled exception in _finish_prime")


def view_config_method(func):
    """Mark a node method as config-derived, so a per-figure view computes it
    against THAT FIGURE's config rather than the node's.

    Use on any node method whose return value depends on ``self.config`` and
    that a figure dialog may call -- see ``_FigureView._VIEW_CONFIG_PREFIXES``
    for why silently getting this wrong is so hard to notice (the method keeps
    returning its default answer forever while tests built on the raw node
    keep passing).

    Args:
        func (callable): An unbound node method.

    Returns:
        callable: The same function, marked for ``_FigureView`` to wrap.
    """
    func._reads_view_config = True
    return func


class _FigureView:
    """One figure of a node: its own ``config``, shared underlying data.

    Passed to a figure dialog in place of the node so several figures of the
    same node can each keep independent settings. ``config`` is private to the
    view; ``extract_plot_data`` runs the node's extraction with this view's
    config swapped in; everything else delegates to the real node.
    """

    _OWN = frozenset({'_node', '_dialog_class', '_parent_window',
                      'config', 'dialog', 'thumbnail'})

    def __init__(self, node, dialog_class, parent_window, config=None):
        self._node = node
        self._dialog_class = dialog_class
        self._parent_window = parent_window
        base_cfg = config if config is not None else getattr(node, 'config', None)
        self.config = _deep_copy_config(base_cfg)
        self.dialog = None
        self.thumbnail = None

    def __setattr__(self, name, value):
        """Keep config/dialog/thumbnail on the view; forward any other attribute
        write to the real node so dialogs that set node attributes still work."""
        if name in _FigureView._OWN:
            object.__setattr__(self, name, value)
            return
        try:
            node = object.__getattribute__(self, '_node')
        except AttributeError:
            node = None
        if node is not None:
            setattr(node, name, value)
        else:
            object.__setattr__(self, name, value)

    def _with_view_config(self, func):
        """Wrap a node method so it runs against this view's config.

        Args:
            func (callable): Bound method of the underlying node.

        Returns:
            callable: Wrapper that swaps the view's config onto the node for the
            duration of the call and restores the node's own config afterwards.
        """
        node = self._node

        def runner(*args, **kwargs):
            saved = node.config
            node.config = self.config
            try:
                return func(*args, **kwargs)
            finally:
                node.config = saved

        return runner

    def extract_plot_data(self, *args, **kwargs):
        """Run the node's extraction with this view's config swapped in.

        Nodes without a ``config`` attribute (e.g. Dashboard) are called through
        unchanged.
        """
        n = self._node
        if not hasattr(n, 'config'):
            return n.extract_plot_data(*args, **kwargs)
        return self._with_view_config(n.extract_plot_data)(*args, **kwargs)

    def new_figure(self):
        """Spawn another independent figure for the same node."""
        return _add_node_figure(self._node, self._dialog_class,
                                self._parent_window, base_config=self.config)

    #: Name prefixes marking node methods whose ANSWER IS DERIVED FROM
    #: ``config`` and therefore must be computed against *this figure's*
    #: config, not the node's.
    #:
    #: **Read this before adding a config-derived method to any viz node.**
    #: A figure dialog is handed a ``_FigureView``, never the node itself
    #: (see ``open_node_figures``), and the settings dialog writes the user's
    #: choices into ``view.config``. A node method reached through plain
    #: delegation still sees ``node.config`` -- which nothing writes to under
    #: multi-figure nodes -- so it silently returns the DEFAULT answer
    #: forever, no matter what the user picks.
    #:
    #: That is not hypothetical: it shipped. The heatmap classifier roles
    #: (``classifier_role``/``classifier_scope``/``classifier_denominator``/
    #: ``panel_group``) were invisible in the running app for a full day of
    #: manual QA -- PANELS rendered "No data available", COLORS drew no
    #: underlines and no legend -- while GROUPS appeared to work purely
    #: because ``extract_plot_data`` *is* wrapped and did see the right role.
    #: Every automated test passed throughout, because they all built the
    #: dialog around the raw node instead of a ``_FigureView`` (2026-08-25).
    #:
    #: Prefer :func:`view_config_method` on new methods -- it is explicit at
    #: the definition site and immune to naming drift. These prefixes stay
    #: for the many pre-existing ``extract_*`` methods across the viz nodes.
    _VIEW_CONFIG_PREFIXES = ('extract_', 'classifier_', 'panel_')

    def __getattr__(self, name):
        """Delegate to the node, applying this view's config where it matters.

        Wrapped when the attribute is a callable and either its name starts
        with one of :data:`_VIEW_CONFIG_PREFIXES` (nodes name extractions
        differently -- ``extract_matrix_data``, ``extract_network_data``, and
        so on) or it was explicitly marked with :func:`view_config_method`.
        Everything else delegates untouched.
        """
        if name == '_node':
            raise AttributeError(name)
        attr = getattr(self._node, name)
        if not (callable(attr) and hasattr(self._node, 'config')):
            return attr
        if (name.startswith(_FigureView._VIEW_CONFIG_PREFIXES)
                or getattr(attr, '_reads_view_config', False)):
            return self._with_view_config(attr)
        return attr


def _connect_view_thumb_refresh(view, dlg):
    """Re-capture one figure's thumbnail (debounced) whenever its node changes.

    The slot is kept on the window, as in :func:`_connect_thumb_refresh`, so
    :func:`_tear_down` can disconnect it when the figure is deleted.
    """
    if getattr(dlg, '_thumb_refresh_connected', False):
        return
    try:
        node = view._node

        def refresh(v=view):
            QTimer.singleShot(450, lambda: capture_view_thumbnail(v))
        node.configuration_changed.connect(refresh)
        dlg._thumb_refresh_connected = True
        dlg._thumb_refresh_slot = (node, refresh)
    except Exception:
        _itk_log.exception("Handled exception in _connect_view_thumb_refresh")


def capture_view_thumbnail(view):
    """Grab a thumbnail for one figure view (and mirror to the node)."""
    dlg = getattr(view, 'dialog', None)
    if dlg is None:
        return
    try:
        widget = (getattr(dlg, 'pw', None)
                  or getattr(dlg, 'plot_widget', None)
                  or dlg.findChild(_FigureCanvasBase) or dlg)
        pm = widget.grab()
        if pm is None or pm.isNull():
            return
        view.thumbnail = pm.scaledToWidth(400, Qt.SmoothTransformation)
        view._node._figure_thumbnail = view.thumbnail
    except Exception:
        _itk_log.exception("Handled exception in capture_view_thumbnail")


def _open_view(view):
    """Show a figure view's window, creating it on first open."""
    dlg = getattr(view, 'dialog', None)
    if not _figure_alive(dlg):
        dlg = view._dialog_class(view, view._parent_window)
        view.dialog = dlg
        dlg._owner_view = view
        flt = _HideOnCloseFilter(dlg)
        dlg._hide_on_close_filter = flt
        dlg.installEventFilter(flt)
        _connect_view_thumb_refresh(view, dlg)
    try:
        dlg.setAttribute(Qt.WA_DontShowOnScreen, False)
    except Exception:
        pass
    dlg.show()
    dlg.raise_()
    dlg.activateWindow()
    QTimer.singleShot(350, lambda: capture_view_thumbnail(view))
    # Same deferral rationale as show_persistent_figure.
    QTimer.singleShot(0, lambda: maybe_warn_classifier_wip(view._node, dlg))
    return dlg


def _add_node_figure(node, dialog_class, parent_window, base_config=None):
    """Create a new figure view for the node, append it, and open it."""
    figs = getattr(node, '_figures', None)
    if figs is None:
        figs = []
        node._figures = figs
    view = _FigureView(node, dialog_class, parent_window, config=base_config)
    figs.append(view)
    _itk_log.info("Figure ADDED (#%d) for %s", len(figs), type(node).__name__)
    _open_view(view)
    return view


def open_node_figures(node, dialog_class, parent_window, always_new=False):
    """Open a node figure. Double-click passes ``always_new=True`` so each
    double-click spawns a new independent figure; closing one only hides it,
    and it stays selectable from the node's hover fan.
    """
    figs = getattr(node, '_figures', None)
    if always_new or not figs:
        base = figs[-1].config if figs else None
        return _add_node_figure(node, dialog_class, parent_window, base_config=base)
    return _open_view(figs[0])


def _encode_pixmap(pm):
    """Encode a QPixmap to a base64 PNG string for saving (or None)."""
    if pm is None or pm.isNull():
        return None
    try:
        import base64
        from PySide6.QtCore import QByteArray, QBuffer, QIODevice
        ba = QByteArray()
        buf = QBuffer(ba)
        buf.open(QIODevice.WriteOnly)
        pm.save(buf, 'PNG')
        buf.close()
        return base64.b64encode(bytes(ba.data())).decode('ascii')
    except Exception:
        _itk_log.exception("Handled exception in _encode_pixmap")
        return None


def _decode_pixmap(s):
    """Decode a base64 PNG string from a saved project back to a QPixmap (or None)."""
    if not s:
        return None
    try:
        import base64
        from PySide6.QtGui import QPixmap
        pm = QPixmap()
        pm.loadFromData(base64.b64decode(s), 'PNG')
        return pm if not pm.isNull() else None
    except Exception:
        _itk_log.exception("Handled exception in _decode_pixmap")
        return None


def serialize_node_figures(node):
    """Return a pickle-safe list describing a node's figures for project save.

    Each entry is ``{'config': <settings dict>, 'thumb': <base64 PNG or None>}``
    so a restored project shows each figure's real preview image, not just a
    placeholder.
    """
    out = []
    for v in (getattr(node, '_figures', None) or []):
        out.append({
            'config': dict(getattr(v, 'config', {}) or {}),
            'thumb': _encode_pixmap(getattr(v, 'thumbnail', None)),
        })
    return out


def rebuild_node_figures(node, dialog_class, parent_window, saved):
    """Recreate a node's figures from saved data, without opening windows.

    Accepts either the current ``{'config', 'thumb'}`` entries or, for older
    projects, plain config dicts. Restores each figure's settings and (when
    present) its saved thumbnail so the hover fan shows the real preview before
    the figure is reopened. Returns the list of rebuilt views.
    """
    views = []
    for item in (saved or []):
        if isinstance(item, dict) and 'config' in item:
            cfg = item.get('config') or {}
            thumb = _decode_pixmap(item.get('thumb'))
        else:
            cfg = item or {}
            thumb = None
        try:
            view = _FigureView(node, dialog_class, parent_window, config=cfg)
            if thumb is not None:
                view.thumbnail = thumb
            views.append(view)
        except Exception:
            _itk_log.exception("Handled exception in rebuild_node_figures")
    if views:
        node._figures = views
        last = getattr(views[-1], 'thumbnail', None)
        if last is not None:
            node._figure_thumbnail = last
    return views


def focus_node_figure(view):
    """Bring a figure (picked from the hover fan) to the front."""
    try:
        _open_view(view)
    except Exception:
        _itk_log.exception("Handled exception in focus_node_figure")


def _free_plot_menus(dlg) -> None:
    """Delete the context menus pyqtgraph plots create without a parent window.

    Every pyqtgraph plot builds a "Plot Options" menu and a view menu that
    belong to no window. Their actions are connected back to the plot, so
    the menus and the plot keep each other alive, out of reach of Python's
    garbage collector, and the plot keeps everything it draws. Closing the
    plot items and deleting their menus breaks that loop.
    """
    try:
        import pyqtgraph as pg
    except Exception:
        return
    items = []
    for view in dlg.findChildren(pg.GraphicsView):
        try:
            scene = view.scene()
            items.extend(scene.items() if scene is not None else [])
        except RuntimeError:
            continue
    _free_item_menus(items)


def _free_item_menus(items) -> None:
    """Delete the parentless menus of pyqtgraph plots (see :func:`_free_plot_menus`).

    Only the menus are deleted. ``PlotItem.close()`` is not called and no
    attribute of the plot is reset: dropping the plot's own references from
    Python while it still has live connections crashes PySide 6.9 on macOS
    (in its connection bookkeeping). Deleting the menus already breaks the
    loop that kept the plot alive.
    """
    import pyqtgraph as pg
    seen = set()
    for item in items:
        if id(item) in seen:
            continue
        seen.add(id(item))
        try:
            if isinstance(item, pg.ViewBox):
                menu = getattr(item, 'menu', None)
            elif isinstance(item, pg.PlotItem):
                menu = getattr(item, 'ctrlMenu', None)
            else:
                continue
            if menu is not None:
                menu.deleteLater()
        except (RuntimeError, AttributeError):
            continue


def _layout_items(layout) -> list:
    """Every item a pyqtgraph layout holds, including those in nested layouts."""
    import pyqtgraph as pg
    out = []
    for item in list(getattr(layout, 'items', None) or {}):
        out.append(item)
        if isinstance(item, pg.GraphicsLayout):
            out.extend(_layout_items(item))
    return out


def clear_plot_layout(layout_widget) -> None:
    """Empty a pyqtgraph layout before it is redrawn, freeing the plots it held.

    ``GraphicsLayoutWidget.clear()`` only takes the plots out of the layout:
    each keeps its parentless menus, which keep the plot and everything it
    draws alive, so every redraw would leave one set behind. The layout's own
    plots are freed first, while still in the view as pyqtgraph expects;
    anything else in the view keeps its menu.
    """
    try:
        import pyqtgraph as pg
        items = _layout_items(layout_widget.ci)
        views = [i.vb for i in items if isinstance(i, pg.PlotItem) and i.vb is not None]
        _free_item_menus(views + items)
    except (RuntimeError, AttributeError):
        _itk_log.exception("Handled exception freeing the plots of a layout")
    layout_widget.clear()


def release_window(dlg) -> None:
    """Free a dialog once it is closed, and the plot menus pyqtgraph gave it.

    Called right after a modal ``exec()`` returns. The dialog is deleted
    once control is back in the event loop, never by Python's garbage
    collector, the path that crashed pyqtgraph windows before (see
    ``MainWindow.open_isobaric_correction``).
    """
    if not isinstance(dlg, QObject) or not _figure_alive(dlg):
        return
    try:
        _free_plot_menus(dlg)
        dlg.deleteLater()
    except RuntimeError:
        pass


def delete_on_close(dlg) -> None:
    """Free a non-modal window, and its pyqtgraph menus, as soon as it is closed."""
    dlg.setAttribute(Qt.WA_DeleteOnClose)
    dlg.finished.connect(lambda *_: _free_plot_menus(dlg))


def _tear_down(dlg) -> None:
    """Close a figure window for good and let Qt free it once control returns to the event loop."""
    if dlg is not None:
        try:
            _disconnect_thumb_refresh(dlg)
        except RuntimeError:
            pass
    if not _figure_alive(dlg):
        return
    try:
        dlg._force_close = True
        dlg.hide()
        _free_plot_menus(dlg)
        dlg.close()
        dlg.deleteLater()
    except RuntimeError:
        pass


def release_node_figures(node) -> None:
    """Destroy the figure windows a node keeps hidden for quick reopening.

    A figure window, once built by opening the node or by its hover preview,
    stays alive hidden on the node so it reopens as the user left it. When
    the node is deleted from the canvas, the undo history keeps the node,
    and with it every such window and the data it draws. This frees them;
    the small preview image is kept, and an undone node simply builds its
    window again the next time it is opened.

    Args:
        node: The workflow node being deleted.
    """
    if node is None:
        return
    try:
        _tear_down(getattr(node, '_figure_dialog', None))
        node._figure_dialog = None
        for view in list(getattr(node, '_figures', None) or []):
            _tear_down(getattr(view, 'dialog', None))
            try:
                view.dialog = None
            except Exception:
                pass
        if getattr(node, '_figures', None):
            node._figures = []
    except Exception:
        _itk_log.exception("Handled exception in release_node_figures")


def close_node_figure(view):
    """Remove a figure picked from the hover fan and free its window."""
    try:
        node = view._node
        figs = getattr(node, '_figures', None)
        if figs and view in figs:
            figs.remove(view)
        _tear_down(getattr(view, 'dialog', None))
        view.dialog = None
        node._figure_thumbnail = (getattr(figs[-1], 'thumbnail', None)
                                  if figs else None)
    except Exception:
        _itk_log.exception("Handled exception in close_node_figure")


def pick_color_hex(initial_color: str, owner=None,
                   title: str = "Select Color") -> str | None:
    """Open a safely parented color dialog and return a validated hex color.

    Args:
        initial_color (str): Current color used to seed the picker.
        owner (Any): Optional widget whose top-level window should own the
            dialog. The helper intentionally avoids using a colorized swatch as
            the direct dialog parent.
        title (str): Dialog title shown by ``QColorDialog``.

    Returns:
        str | None: Selected ``#RRGGBB`` string when accepted, otherwise
        ``None`` when the dialog is canceled.
    """
    initial = QColor(initial_color)
    if not initial.isValid():
        initial = QColor("#000000")

    parent = owner.window() if owner is not None and hasattr(owner, 'window') else owner
    picked = QColorDialog.getColor(initial, parent, title)
    if not picked.isValid():
        return None
    return picked.name()


# ─────────────────────────────────────────────
# Draggable matplotlib canvas (shared by heatmap, single/multiple, etc.)
# ─────────────────────────────────────────────

class MplDraggableCanvas(_FigureCanvasBase):
    """
    FigureCanvasQTAgg with built-in axes-drag support.

    • Left-click + drag on any axes **background** repositions that subplot
      within the figure (like the pie-chart node).
    • Middle-click anywhere resets all axes to the auto tight_layout positions.
    • Right-click is forwarded to Qt as usual (context menus work unchanged).

    Drop-in replacement for ``FigureCanvasQTAgg``:
    just pass the same ``Figure`` object::

        self.canvas = MplDraggableCanvas(self.figure)
    """

    def __init__(self, figure, parent=None):
        super().__init__(figure)
        if parent:
            self.setParent(parent)

        self._drag_ax        = None
        self._drag_start_px  = None
        self._drag_ax_pos0   = None

        self._auto_positions: dict = {}
        self._mouse_mode = "Cursor"
        self._zoom_ax = None
        self._zoom_start_data = None
        self._zoom_last_data = None
        self._zoom_rect = None
        self._zoom_background = None
        self._view_limits_enabled = False
        self._view_limits_snapshot = []

        self.mpl_connect('button_press_event',   self._drag_press)
        self.mpl_connect('motion_notify_event',  self._drag_motion)
        self.mpl_connect('button_release_event', self._drag_release)

    # ── Public API ─────────────────────────────────────────────────────

    def set_mouse_mode(self, mode: str):
        """Set the transient mouse interaction mode for this canvas.

        Args:
            mode (str): ``"Cursor"`` enables subplot drag. ``"Zoom"``
                enables rectangle zoom on left-drag. ``"TernaryZoom"``
                suppresses all shared drag handling so an external owner
                (e.g. TriangleDisplayDialog) can manage mouse events
                directly.
        """
        if mode == "Zoom":
            self._mouse_mode = "Zoom"
        elif mode == "TernaryZoom":
            self._mouse_mode = "TernaryZoom"
            self._clear_zoom_state(draw=False)
        else:
            self._mouse_mode = "Cursor"
            self._clear_zoom_state(draw=False)

    def mouse_mode(self) -> str:
        """Return the current transient mouse interaction mode."""
        return self._mouse_mode

    def enable_view_limit_tracking(self, enabled: bool):
        """Opt this canvas into baseline axis-limit snapshot/restore support.

        Args:
            enabled (bool): ``True`` enables explicit limit snapshot/restore
                helpers. ``False`` clears stored state and leaves shared reset
                behavior unchanged for callers that do not opt in.
        """
        self._view_limits_enabled = bool(enabled)
        if not self._view_limits_enabled:
            self._view_limits_snapshot = []

    def snapshot_view_limits(self):
        """Capture current axis limits for later restoration.

        This helper is inert unless the owning dialog explicitly enabled view
        limit tracking.
        """
        if not self._view_limits_enabled:
            return
        self._view_limits_snapshot = [
            {'xlim': ax.get_xlim(), 'ylim': ax.get_ylim()}
            for ax in self.figure.get_axes()
        ]

    def restore_view_limits(self):
        """Restore the last snapshotted axis limits when tracking is enabled."""
        if not self._view_limits_enabled or not self._view_limits_snapshot:
            return
        for ax, limits in zip(self.figure.get_axes(), self._view_limits_snapshot):
            ax.set_xlim(limits['xlim'])
            ax.set_ylim(limits['ylim'])
        self.draw_idle()

    def reset_layout(self):
        """Reset all axes to auto tight_layout positions."""
        try:
            self.figure.tight_layout()
        except Exception:
            _itk_log.exception("Handled exception in reset_layout")
        self._auto_positions.clear()
        self.draw_idle()

    def snapshot_positions(self):
        """
        Save the current bounding box of every axes so reset_layout can
        restore them accurately even after manual drags.
        Called automatically after every full redraw.
        """
        self._auto_positions = {
            id(ax): ax.get_position() for ax in self.figure.get_axes()
        }

    def showEvent(self, event):
        """Guard matplotlib's installEventFilter call against QWidgetItem parents.

        matplotlib's FigureCanvasQT.showEvent calls self.window().installEventFilter(self).
        When a dialog containing this canvas is shown while its parent chain passes
        through a QGraphicsScene, Qt may return a QWidgetItem (a QLayoutItem, not a
        QWidget), which has no installEventFilter method and raises AttributeError.

        Catching AttributeError here is safe: the only side-effect of that call is
        subscribing to window-level resize events, which is non-critical for dialogs
        that manage their own sizing.
        """
        try:
            super().showEvent(event)
        except AttributeError:
            pass

    # ── Drag internals ─────────────────────────────────────────────────

    def _drag_press(self, event):
        """
        Args:
            event (Any): Qt event object.
        """
        if self._mouse_mode == "Zoom":
            self._zoom_press(event)
            return
        if self._mouse_mode == "TernaryZoom":
            return
        if event.button != 1 or event.inaxes is None:
            return
        for ann in event.inaxes.get_children():
            try:
                hit, _ = ann.contains(event)
                if hit and getattr(ann, '_ann_idx', None) is not None:
                    return
            except Exception:
                _itk_log.exception("Handled exception in _drag_press")
        self._drag_ax       = event.inaxes
        self._drag_start_px = (event.x, event.y)
        self._drag_ax_pos0  = event.inaxes.get_position()

    def _drag_motion(self, event):
        """
        Args:
            event (Any): Qt event object.
        """
        if self._mouse_mode == "Zoom":
            self._zoom_motion(event)
            return
        if self._mouse_mode == "TernaryZoom":
            return
        if self._drag_ax is None or event.x is None:
            return
        w_px, h_px = self.figure.get_size_inches() * self.figure.dpi
        dx = (event.x - self._drag_start_px[0]) / w_px
        dy = (event.y - self._drag_start_px[1]) / h_px
        p  = self._drag_ax_pos0
        self._drag_ax.set_position([p.x0 + dx, p.y0 + dy, p.width, p.height])
        self.draw_idle()

    def _drag_release(self, event):
        """
        Args:
            event (Any): Qt event object.
        """
        if self._mouse_mode == "Zoom":
            self._zoom_release(event)
            return
        if self._mouse_mode == "TernaryZoom":
            return
        if event.button == 2:
            self.reset_layout()
        self._drag_ax       = None
        self._drag_start_px = None
        self._drag_ax_pos0  = None

    def _zoom_press(self, event):
        """Start a rectangle zoom drag when zoom mode is active."""
        if event.button != 1 or event.inaxes is None:
            return
        if event.xdata is None or event.ydata is None:
            return
        self._clear_zoom_state(draw=False)
        self._zoom_ax = event.inaxes
        self._zoom_start_data = (event.xdata, event.ydata)
        self._zoom_rect = Rectangle(
            (event.xdata, event.ydata), 0.0, 0.0,
            fill=False, edgecolor="#2563EB", linewidth=1.2,
            linestyle="--", zorder=1000, animated=True,
        )
        self._zoom_ax.add_patch(self._zoom_rect)
        self.draw()
        try:
            self._zoom_background = self.copy_from_bbox(self._zoom_ax.bbox)
        except Exception:
            self._zoom_background = None

    def _zoom_motion(self, event):
        """Update the active rectangle zoom overlay while dragging.

        When the mouse drifts outside the starting axes (common with dense
        plots or tight subplot spacing), matplotlib sets event.xdata=None.
        In that case we convert the raw pixel position to data coordinates
        and clamp to the axes limits so the rect keeps updating rather than
        freezing at the last valid position.
        """
        if self._zoom_ax is None or self._zoom_rect is None:
            return
        if event.xdata is not None and event.ydata is not None and event.inaxes is self._zoom_ax:
            x1, y1 = event.xdata, event.ydata
        else:
            try:
                inv = self._zoom_ax.transData.inverted()
                x1, y1 = inv.transform((event.x, event.y))
                xlim = self._zoom_ax.get_xlim()
                ylim = self._zoom_ax.get_ylim()
                x1 = max(min(xlim), min(x1, max(xlim)))
                y1 = max(min(ylim), min(y1, max(ylim)))
            except Exception:
                return
        self._zoom_last_data = (x1, y1)
        x0, y0 = self._zoom_start_data
        self._zoom_rect.set_x(min(x0, x1))
        self._zoom_rect.set_y(min(y0, y1))
        self._zoom_rect.set_width(abs(x1 - x0))
        self._zoom_rect.set_height(abs(y1 - y0))
        if self._zoom_background is not None:
            try:
                self.restore_region(self._zoom_background)
                self._zoom_ax.draw_artist(self._zoom_rect)
                self.blit(self._zoom_ax.bbox)
                return
            except Exception:
                self._zoom_background = None
        self.draw_idle()

    def _zoom_release(self, event):
        """Apply or cancel a rectangle zoom selection on mouse release.

        If the mouse is released outside the starting axes (e.g. the user
        drifted into subplot padding), fall back to the last valid data
        position recorded during motion instead of cancelling the zoom.
        """
        if self._zoom_ax is None or self._zoom_start_data is None:
            return
        if event.button != 1:
            self._clear_zoom_state()
            return
        if event.xdata is not None and event.ydata is not None and event.inaxes is self._zoom_ax:
            x1, y1 = event.xdata, event.ydata
        elif self._zoom_last_data is not None:
            x1, y1 = self._zoom_last_data
        else:
            self._clear_zoom_state()
            return

        x0, y0 = self._zoom_start_data
        cur_xlim = self._zoom_ax.get_xlim()
        cur_ylim = self._zoom_ax.get_ylim()
        x_span = abs(cur_xlim[1] - cur_xlim[0])
        y_span = abs(cur_ylim[1] - cur_ylim[0])
        if abs(x1 - x0) <= max(1e-12, x_span * 0.01) or abs(y1 - y0) <= max(1e-12, y_span * 0.01):
            self._clear_zoom_state()
            return

        x_low, x_high = sorted((x0, x1))
        y_low, y_high = sorted((y0, y1))

        if self._zoom_ax.get_xscale() == 'log' and (x_low <= 0 or x_high <= 0):
            self._clear_zoom_state()
            return
        if self._zoom_ax.get_yscale() == 'log' and (y_low <= 0 or y_high <= 0):
            self._clear_zoom_state()
            return

        if cur_xlim[0] <= cur_xlim[1]:
            self._zoom_ax.set_xlim(x_low, x_high)
        else:
            self._zoom_ax.set_xlim(x_high, x_low)
        if cur_ylim[0] <= cur_ylim[1]:
            self._zoom_ax.set_ylim(y_low, y_high)
        else:
            self._zoom_ax.set_ylim(y_high, y_low)
        self._clear_zoom_state(draw=False)
        self.draw_idle()

    def _clear_zoom_state(self, draw: bool = True):
        """Remove any temporary zoom overlay and clear in-progress state."""
        if self._zoom_rect is not None:
            try:
                self._zoom_rect.remove()
            except Exception:
                pass
        self._zoom_rect = None
        self._zoom_ax = None
        self._zoom_start_data = None
        self._zoom_last_data = None
        self._zoom_background = None
        if draw:
            self.draw_idle()



class HtmlAxisItem(pg.AxisItem):
    """AxisItem that renders tick labels as HTML using QTextDocument.

    Drop-in replacement for the default pg.AxisItem when tick labels
    contain HTML markup — e.g. atomic notation <sup>56</sup>Fe.
    Plain-text labels fall through to the standard QPainter path so
    there is no cost when Atomic Notation is not active.

    Usage::
        pi = layout.addPlot(axisItems={'bottom': HtmlAxisItem('bottom')})
    """

    def generateDrawSpecs(self, p):
        """Generate draw specs while recording the rendered width of HTML ticks.

        pyqtgraph reserves the left-axis width from the widest tick label
        measured as plain text, which over-counts HTML markup characters and
        leaves a large empty gap. This records the true rendered width of any
        HTML tick labels (via QTextDocument) so the reserved width can be
        corrected in ``_updateMaxTextSize``.

        Args:
            p (QPainter): Painter supplied by pyqtgraph.

        Returns:
            tuple: The axisSpec, tickSpecs and textSpecs from the base class.
        """
        self._html_rendered_width = None
        try:
            tick_font = self.style.get('tickFont') or p.font()
            length = max(1.0, float(self.geometry().height()))
            levels = self.tickValues(self.range[0], self.range[1], length) \
                if self.orientation in ('left', 'right') else []
            max_w = 0.0
            for _spacing, vals in levels:
                for s in self.tickStrings(vals, self.autoSIPrefixScale * self.scale, _spacing):
                    if isinstance(s, str) and '<' in s:
                        doc = QTextDocument()
                        doc.setDocumentMargin(0)
                        doc.setDefaultFont(tick_font)
                        doc.setHtml(s)
                        doc.setTextWidth(-1)
                        w = doc.idealWidth()
                        max_w = max(max_w, w)
            if max_w > 0:
                self._html_rendered_width = max_w
        except Exception:
            _itk_log.exception("Handled exception in generateDrawSpecs")
            self._html_rendered_width = None
        return super().generateDrawSpecs(p)

    def _updateMaxTextSize(self, x):
        """Reserve axis space from the rendered HTML width when available.

        Args:
            x (int): Plain-text width measured by the base class.
        """
        if (self.orientation in ('left', 'right')
                and getattr(self, '_html_rendered_width', None)):
            x = int(self._html_rendered_width) + 4
        super()._updateMaxTextSize(x)

    def drawPicture(self, p, axisSpec, tickSpecs, textSpecs):
        p.setRenderHint(p.RenderHint.Antialiasing, False)
        p.setRenderHint(p.RenderHint.TextAntialiasing, True)

        # ── Axis line ───────────────────────────────────────────────
        pen, p1, p2 = axisSpec
        p.setPen(pen)
        p.drawLine(p1, p2)

        # ── Tick marks ──────────────────────────────────────────────
        for pen, p1, p2 in tickSpecs:
            p.setPen(pen)
            p.drawLine(p1, p2)

        # ── Tick labels ─────────────────────────────────────────────
        if self.style.get('tickFont') is not None:
            p.setFont(self.style['tickFont'])
        p.setPen(self.textPen())
        text_color = p.pen().color().name()

        for rect, flags, text in textSpecs:
            text = str(text)
            if not text.strip():
                continue
            if '<' in text:
                doc = QTextDocument()
                doc.setDocumentMargin(0)
                doc.setDefaultFont(p.font())
                doc.setDefaultStyleSheet(f'* {{ color: {text_color}; }}')
                doc.setHtml(f'<center>{text}</center>')
                doc.setTextWidth(rect.width())
                p.save()
                p.translate(rect.left(), rect.top())
                doc_h = doc.size().height()
                if doc_h < rect.height():
                    p.translate(0.0, (rect.height() - doc_h) / 2.0)
                doc.drawContents(p)
                p.restore()
            else:
                p.drawText(rect, flags, text)


LABEL_MODES = ['Symbol', 'Mass + Symbol', 'Atomic Notation']


class Renderer(enum.Enum):
    """Target rendering engine for element label formatting.

    MATHTEXT  — matplotlib axes, titles, colorbars.
                Atomic Notation uses mathtext: $^{107}\\mathrm{Ag}$
                Normal digits raised by the math engine — same font throughout.

    HTML      — pyqtgraph axes, legends, tick labels.
                Atomic Notation uses Qt HTML: <sup>107</sup>Ag
                Normal digits raised by Qt — same font throughout.
    """
    MATHTEXT = 'mathtext'
    HTML     = 'html'


def parse_element_label(label: str) -> tuple[str, str | None]:
    """Parse element/isotope text into (symbol_like, mass_or_none).

    Handles prefix notation (107Ag), suffix notation (Ag107), and bare
    symbols (Ag). Returns (symbol, mass_string) or (symbol, None).
    """
    text = str(label or '').strip()
    if not text:
        return '', None

    lead = re.match(r'^\s*(\d+)\s*([A-Za-z][A-Za-z]?)\s*([+\-]\d*)?\s*$', text)
    if lead:
        return lead.group(2), lead.group(1)

    trail = re.match(r'^\s*([A-Za-z][A-Za-z]?)\s*(?:[-\s]?\s*(\d+))?\s*([+\-]\d*)?\s*$', text)
    if trail:
        sym = trail.group(1)
        mass = trail.group(2)
        charge = trail.group(3) or ''
        return f"{sym}{charge}", mass

    alpha = re.match(r'^\s*([A-Za-z][A-Za-z]?)\s*$', text)
    if alpha:
        return alpha.group(1), None
    return text, None


def format_element_label(key: str, mode: str,
                         renderer: Renderer = Renderer.HTML,
                         config: dict | None = None) -> str:
    """Format an element key for display according to label mode and renderer.

    'Symbol'          → bare symbol, stripping any leading mass number
                        e.g. '107Ag' → 'Ag',  '107Ag, 197Au' → 'Ag, Au'
    'Mass + Symbol'   → keep as-is (full isotope notation)
                        e.g. '107Ag',          '107Ag, 197Au'
    'Atomic Notation' → superscript mass before symbol, formatted for the
                        target renderer so mass and symbol stay in the same
                        font — no Unicode superscript code points involved:

                        Renderer.MATHTEXT  →  $^{107}\\mathrm{Ag}$  (or \\mathbf / \\mathit)
                        Renderer.HTML      →  <sup>107</sup>Ag

    Args:
        key (str): Element key string, e.g. '107Ag' or '107Ag, 197Au'.
        mode (str): One of LABEL_MODES.
        renderer (Renderer): Target rendering engine (default: HTML).
        config (dict | None): Font config dict. When provided and renderer is
            MATHTEXT, configures the mathtext font immediately and respects
            bold/italic settings via \\mathbf / \\mathit commands.
    Returns:
        str: Formatted label ready to pass to the target renderer.
    """
    if mode == 'Mass + Symbol':
        return key

    if renderer == Renderer.MATHTEXT and mode == 'Atomic Notation' and config:
        fc = get_font_config(config)
        _configure_mathtext_font(fc['family'])
        bold   = fc.get('bold', False)
        italic = fc.get('italic', False)
        if bold:
            _math_cmd = r'\mathbf'
        elif italic:
            _math_cmd = r'\mathit'
        else:
            _math_cmd = r'\mathrm'
    else:
        _math_cmd = r'\mathrm'

    def _fmt_token(tok: str) -> str:
        original = tok.strip()
        if not original:
            return original
        symbol, mass = parse_element_label(original)
        if mode == 'Atomic Notation' and mass:
            if renderer == Renderer.MATHTEXT:
                return f"$^{{{mass}}}{_math_cmd}{{{symbol}}}$"
            return f"<sup>{mass}</sup>{symbol}"
        return symbol or original

    return ', '.join(_fmt_token(tok) for tok in str(key).split(','))


def format_combination_label(label: str, mode: str,
                             renderer: Renderer = Renderer.HTML,
                             config: dict | None = None) -> str:
    """Format combo labels while preserving separators like ',' and '+'."""
    text = str(label)
    parts = [p for p in re.split(r'(\s*,\s*|\s*\+\s*)', text) if p != '']
    out = []
    for p in parts:
        if re.fullmatch(r'\s*,\s*|\s*\+\s*', p):
            out.append(p)
        else:
            out.append(format_element_label(p, mode, renderer, config))
    return ''.join(out)


def format_label_text_tokens(text: str, mode: str,
                             renderer: Renderer = Renderer.HTML,
                             config: dict | None = None) -> str:
    """Format isotope-like tokens inside a free-form label string."""
    s = str(text or '')
    token_re = re.compile(
        r'(?<![A-Za-z0-9])(?:\d+[A-Za-z]{1,2}|[A-Za-z]{1,2}(?:[-\s]?\d+))(?![A-Za-z0-9])'
    )
    return token_re.sub(lambda m: format_element_label(m.group(0), mode, renderer, config), s)


DEFAULT_FONT_FAMILY = "Times New Roman"
DEFAULT_FONT_SIZE = 18
DEFAULT_FONT_COLOR = "#000000"


FONT_FAMILIES = [
    "Times New Roman", "Arial", "Helvetica", "Calibri", "Verdana",
    "Tahoma", "Georgia", "Trebuchet MS", "Comic Sans MS", "Impact",
    "Lucida Console", "Courier New", "Palatino", "Garamond", "Book Antiqua"
]

DEFAULT_SAMPLE_COLORS = [
    '#3B82F6', '#10B981', '#F59E0B', '#EF4444', '#8B5CF6',
    '#06B6D4', '#F97316', '#84CC16', '#EC4899', '#6366F1'
]

DATA_TYPE_OPTIONS = [
    'Counts',
    'Element Mass (fg)',
    'Particle Mass (fg)',
    'Element Moles (fmol)',
    'Particle Moles (fmol)'
]

DATA_KEY_MAPPING = {
    'Counts': 'elements',
    'Element Mass (fg)': 'element_mass_fg',
    'Particle Mass (fg)': 'particle_mass_fg',
    'Element Moles (fmol)': 'element_moles_fmol',
    'Particle Moles (fmol)': 'particle_moles_fmol',
    'Element Mass %': 'element_mass_fg',
    'Particle Mass %': 'particle_mass_fg',
    'Element Mole %': 'element_moles_fmol',
    'Particle Mole %': 'particle_moles_fmol'
}

TERNARY_DATA_TYPE_OPTIONS = [
    'Counts (%)',
    'Element Mass (%)',
    'Particle Mass (%)',
    'Element Moles (%)',
    'Particle Moles (%)',
]

TERNARY_DATA_KEY_MAPPING = {
    'Counts (%)': 'elements',
    'Element Mass (%)': 'element_mass_fg',
    'Particle Mass (%)': 'particle_mass_fg',
    'Element Moles (%)': 'element_moles_fmol',
    'Particle Moles (%)': 'particle_moles_fmol',
}

VIRIDIS_POSITIONS = np.array([0.0, 0.25, 0.5, 0.75, 1.0])
VIRIDIS_COLORS = np.array([
    [68, 1, 84, 255],
    [59, 82, 139, 255],
    [33, 145, 140, 255],
    [94, 201, 98, 255],
    [253, 231, 37, 255]
], dtype=np.ubyte)


# ─────────────────────────────────────────────
# Font helpers
# ─────────────────────────────────────────────

def get_font_config(config: dict | None) -> dict:
    """Extract normalized font configuration from config or defaults.

    Args:
        config (dict | None): Optional configuration dictionary. When ``None``,
            the shared default font settings are used.

    Returns:
        dict: Normalized font settings with ``family``, ``size``, ``bold``,
        ``italic``, and ``color`` keys.
    """
    config = config or {}
    return {
        'family': config.get('font_family', DEFAULT_FONT_FAMILY),
        'size': config.get('font_size', DEFAULT_FONT_SIZE),
        'bold': config.get('font_bold', False),
        'italic': config.get('font_italic', False),
        'color': config.get('font_color', DEFAULT_FONT_COLOR),
    }


def make_qfont(config: dict | None) -> QFont:
    """Build a ``QFont`` from config values or shared defaults.

    Args:
        config (dict | None): Optional configuration dictionary. When ``None``,
            the shared default font settings are used.

    Returns:
        QFont: Font built from explicit config values or defaults.
    """
    fc = get_font_config(config)
    font = QFont(fc['family'], fc['size'])
    font.setBold(fc['bold'])
    font.setItalic(fc['italic'])
    return font


def _resolve_text_style_fields(config: dict | None = None, *, family=None,
                               size=None, bold=None, italic=None,
                               color=None) -> dict:
    """Resolve explicit text-style fields from config values and overrides.

    Args:
        config (dict | None): Optional config dictionary using the standard
            ``font_*`` keys.
        family (str | None): Optional font family override.
        size (int | float | None): Optional font-size override in points.
        bold (bool | None): Optional bold-state override.
        italic (bool | None): Optional italic-state override.
        color (str | None): Optional text-color override.

    Returns:
        dict: Normalized explicit text-style fields.
    """
    fc = get_font_config(config)
    return {
        'family': family if family is not None else fc['family'],
        'size': int(size if size is not None else fc['size']),
        'bold': bool(fc['bold'] if bold is None else bold),
        'italic': bool(fc['italic'] if italic is None else italic),
        'color': color if color is not None else fc['color'],
    }


def build_labelitem_style_kwargs(config: dict | None = None, *, family=None,
                                 size=None, bold=None, italic=None,
                                 color=None) -> dict:
    """Build explicit ``LabelItem.setText`` style kwargs for PyQtGraph.

    Args:
        config (dict | None): Optional config dictionary using standard
            ``font_*`` keys.
        family (str | None): Optional font family override.
        size (int | float | None): Optional font-size override in points.
        bold (bool | None): Optional bold-state override.
        italic (bool | None): Optional italic-state override.
        color (str | None): Optional text-color override.

    Returns:
        dict: Keyword arguments accepted by ``pyqtgraph.LabelItem.setText``.
    """
    fields = _resolve_text_style_fields(
        config, family=family, size=size, bold=bold, italic=italic,
        color=color)
    kwargs = {
        'size': f'{fields["size"]}pt',
        'color': fields['color'],
        'bold': fields['bold'],
        'italic': fields['italic'],
    }
    if fields['family']:
        kwargs['family'] = fields['family']
    return kwargs


def build_axis_label_style_kwargs(config: dict | None = None, *, family=None,
                                  size=None, bold=None, italic=None,
                                  color=None) -> dict:
    """Build explicit ``AxisItem.setLabel`` style kwargs for PyQtGraph.

    Args:
        config (dict | None): Optional config dictionary using standard
            ``font_*`` keys.
        family (str | None): Optional font family override.
        size (int | float | None): Optional font-size override in points.
        bold (bool | None): Optional bold-state override.
        italic (bool | None): Optional italic-state override.
        color (str | None): Optional text-color override.

    Returns:
        dict: Keyword arguments accepted by ``pyqtgraph.AxisItem.setLabel``.
    """
    fields = _resolve_text_style_fields(
        config, family=family, size=size, bold=bold, italic=italic,
        color=color)
    family_css = str(fields['family']).replace('"', '\\"')
    return {
        'color': fields['color'],
        'font-size': f'{fields["size"]}pt',
        'font-family': f'"{family_css}"',
        'font-weight': 'bold' if fields['bold'] else 'normal',
        'font-style': 'italic' if fields['italic'] else 'normal',
    }


def apply_plot_title_style(plot_item, title_text: str,
                           config: dict | None = None, *, family=None,
                           size=None, bold=None, italic=None,
                           color=None) -> None:
    """Apply explicit title styling to a ``pg.PlotItem`` title label.

    Args:
        plot_item (Any): Target ``pg.PlotItem``.
        title_text (str): Title text to render. Empty text clears the title.
        config (dict | None): Optional config dictionary using standard
            ``font_*`` keys.
        family (str | None): Optional font family override.
        size (int | float | None): Optional font-size override in points.
        bold (bool | None): Optional bold-state override.
        italic (bool | None): Optional italic-state override.
        color (str | None): Optional text-color override.
    """
    clean_title = (title_text or '').strip()
    if not clean_title:
        plot_item.setTitle('')
        return
    kwargs = build_labelitem_style_kwargs(
        config, family=family, size=size, bold=bold, italic=italic,
        color=color)
    try:
        plot_item.setTitle(clean_title, **kwargs)
    except TypeError:
        _itk_log.exception("Handled exception in apply_plot_title_style")
        fallback_kwargs = dict(kwargs)
        fallback_kwargs.pop('family', None)
        plot_item.setTitle(clean_title, **fallback_kwargs)


def apply_axis_label_style(plot_item, axis_name: str, text: str,
                           units: str | None = None,
                           config: dict | None = None, *, family=None,
                           size=None, bold=None, italic=None,
                           color=None) -> None:
    """Apply explicit styling to one PyQtGraph axis label.

    Args:
        plot_item (Any): Target ``pg.PlotItem``.
        axis_name (str): Axis identifier such as ``'bottom'`` or ``'left'``.
        text (str): Axis label text.
        units (str | None): Optional axis label units.
        config (dict | None): Optional config dictionary using standard
            ``font_*`` keys.
        family (str | None): Optional font family override.
        size (int | float | None): Optional font-size override in points.
        bold (bool | None): Optional bold-state override.
        italic (bool | None): Optional italic-state override.
        color (str | None): Optional text-color override.
    """
    kwargs = build_axis_label_style_kwargs(
        config, family=family, size=size, bold=bold, italic=italic,
        color=color)
    text = app_units.relabel(text)
    units = app_units.relabel(units)
    if units:
        plot_item.setLabel(axis_name, text, units=units, **kwargs)
    else:
        plot_item.setLabel(axis_name, text, **kwargs)


def apply_legend_label_style(legend, config: dict | None = None, *,
                             family=None, size=None, bold=None,
                             italic=None, color=None) -> None:
    """Apply explicit styling to every label inside a PyQtGraph legend.

    Args:
        legend (Any): Target ``pg.LegendItem`` or ``None``.
        config (dict | None): Optional config dictionary using standard
            ``font_*`` keys.
        family (str | None): Optional font family override.
        size (int | float | None): Optional font-size override in points.
        bold (bool | None): Optional bold-state override.
        italic (bool | None): Optional italic-state override.
        color (str | None): Optional text-color override.
    """
    if legend is None:
        return
    kwargs = build_labelitem_style_kwargs(
        config, family=family, size=size, bold=bold, italic=italic,
        color=color)
    legend.setLabelTextSize(kwargs['size'])
    legend.setLabelTextColor(QColor(kwargs['color']))
    for _sample, label in getattr(legend, 'items', []):
        if not hasattr(label, 'setText'):
            continue
        try:
            label.setText(label.text, **kwargs)
        except TypeError:
            _itk_log.exception("Handled exception in apply_legend_label_style")
            fallback_kwargs = dict(kwargs)
            fallback_kwargs.pop('family', None)
            label.setText(label.text, **fallback_kwargs)
    try:
        legend.update()
    except Exception:
        _itk_log.exception("Handled exception in apply_legend_label_style")


def apply_plot_item_text_styling(
        plot_item, *, family: str, title_size: int, axis_size: int,
        legend_size: int, bold: bool, italic: bool, color: str,
        title_text: str | None = None, axis_labels: dict | None = None) -> None:
    """Apply explicit text styling to title, axes, ticks, and legend.

    Args:
        plot_item (Any): Target ``pg.PlotItem``.
        family (str): Font family for all text groups.
        title_size (int): Title font size in points.
        axis_size (int): Axis-label and tick-label font size in points.
        legend_size (int): Legend-label font size in points.
        bold (bool): Global bold state.
        italic (bool): Global italic state.
        color (str): Global text color.
        title_text (str | None): Optional explicit title text. When ``None``,
            the current live title text is preserved.
        axis_labels (dict | None): Optional mapping keyed by axis name with
            ``text`` and ``units`` values. When omitted, current live axis
            label text/units are preserved.
    """
    if title_text is None:
        title_label = getattr(plot_item, 'titleLabel', None)
        title_text = (
            title_label.text.strip()
            if title_label and getattr(title_label, 'text', '')
            else ''
        )
    apply_plot_title_style(
        plot_item, title_text, family=family, size=title_size, bold=bold,
        italic=italic, color=color)

    if axis_labels is None:
        axis_labels = {}
        for axis_name in ('bottom', 'left'):
            axis = plot_item.getAxis(axis_name)
            axis_labels[axis_name] = {
                'text': getattr(axis, 'labelText', '') or '',
                'units': getattr(axis, 'labelUnits', None) or None,
            }

    tick_font = QFont(family, axis_size)
    tick_font.setBold(bold)
    tick_font.setItalic(italic)
    text_color = QColor(color)
    for axis_name in ('bottom', 'left'):
        spec = axis_labels.get(axis_name, {})
        apply_axis_label_style(
            plot_item, axis_name, spec.get('text', ''),
            units=spec.get('units'), family=family, size=axis_size,
            bold=bold, italic=italic, color=color)
        axis = plot_item.getAxis(axis_name)
        axis.setStyle(tickFont=tick_font, tickTextOffset=10, tickLength=10)
        axis.setTextPen(text_color)
        axis.setPen(pg.mkPen(text_color, width=1))
        axis.update()

    apply_legend_label_style(
        getattr(plot_item, 'legend', None), family=family, size=legend_size,
        bold=bold, italic=italic, color=color)
    if getattr(plot_item, '_itk_hide_bottom_axis', False):
        try:
            plot_item.hideAxis('bottom')
        except Exception:
            pass
    try:
        plot_item.update()
    except Exception:
        _itk_log.exception("Handled exception in apply_plot_item_text_styling")


def apply_font_to_pyqtgraph(plot_item, config: dict):
    """Apply config-driven text styling to a PyQtGraph plot item.

    Args:
        plot_item (Any): Target ``pg.PlotItem``.
        config (dict): Font-style configuration containing the standard
            ``font_*`` keys consumed by ``get_font_config``.

    Preserved behavior:
        Tick labels continue to use the existing ``QFont`` path while title,
        axis-label, and legend styling now flow through the explicit shared
        helper path.
    """
    try:
        fc = get_font_config(config)
        apply_plot_item_text_styling(
            plot_item,
            family=fc['family'],
            title_size=fc['size'],
            axis_size=fc['size'],
            legend_size=fc['size'],
            bold=fc['bold'],
            italic=fc['italic'],
            color=fc['color'],
        )
        for side in ('bottom', 'left'):
            plot_item.getAxis(side).setStyle(tickLength=tick_length(config))
    except Exception as e:
        _itk_log.exception("Handled exception in apply_font_to_pyqtgraph")
        _itk_log.error(f"Error applying pyqtgraph font settings: {e}")


def copy_figure_to_clipboard(widget):
    """Copy the full rendered figure to the system clipboard as an image.

    Args:
        widget: QWidget-based plot container (e.g. a GraphicsLayoutWidget).
            The widget is grabbed exactly as displayed, including every
            subplot, stacked broken-axis panel, legend, and title, so the
            pasted image matches the on-screen figure.
    """
    from PySide6.QtWidgets import QApplication
    QApplication.clipboard().setPixmap(widget.grab())


def set_axis_labels(plot_item, x_label: str, y_label: str, config: dict):
    """Set axis labels with proper font formatting on a PyQtGraph PlotItem.
    Args:
        plot_item (Any): The plot item.
        x_label (str): The x label.
        y_label (str): The y label.
        config (dict): Configuration dictionary.
    """
    apply_axis_label_style(plot_item, 'bottom', x_label, config=config)
    apply_axis_label_style(plot_item, 'left', y_label, config=config)


def _configure_mathtext_font(family: str) -> None:
    """Sync matplotlib's mathtext roman font to the user's selected font.

    When Atomic Notation is active, labels use mathtext ($^{107}\\mathrm{Ag}$).
    By default matplotlib renders mathtext in Computer Modern regardless of the
    axes font. This syncs the mathtext roman slot to the selected font so the
    superscript and symbol render in the same typeface as the rest of the plot.

    Falls back silently if the font is not supported by the mathtext engine.

    Args:
        family (str): Font family name (e.g. 'Arial', 'Times New Roman').
    """
    import matplotlib as mpl
    try:
        mpl.rcParams['mathtext.fontset'] = 'custom'
        mpl.rcParams['mathtext.rm'] = family
        mpl.rcParams['mathtext.it'] = f'{family}:italic'
        mpl.rcParams['mathtext.bf'] = f'{family}:bold'
    except Exception:
        _itk_log.exception("Handled exception in _configure_mathtext_font")


def apply_font_to_matplotlib(ax, config: dict):
    """
    Apply font settings to a Matplotlib Axes (ticks, title, colorbar).

    Args:
        ax: matplotlib Axes
        config: dict with font keys
    """
    try:
        fc = get_font_config(config)
        weight = 'bold' if fc['bold'] else 'normal'
        style = 'italic' if fc['italic'] else 'normal'

        if config.get('label_mode') == 'Atomic Notation':
            _configure_mathtext_font(fc['family'])

        ax.tick_params(axis='both', which='major', labelsize=fc['size'], colors=fc['color'])
        for label in ax.get_xticklabels() + ax.get_yticklabels():
            label.set_fontfamily(fc['family'])
            label.set_fontweight(weight)
            label.set_fontstyle(style)
            label.set_color(fc['color'])

        for get, put in ((ax.get_xlabel, ax.set_xlabel), (ax.get_ylabel, ax.set_ylabel)):
            label = get()
            shown = app_units.relabel(label)
            if shown != label:
                put(shown)

        if ax.get_title():
            ax.set_title(ax.get_title(),
                         fontfamily=fc['family'], fontsize=fc['size'] + 2,
                         fontweight=weight, fontstyle=style, color=fc['color'])

        if hasattr(ax, 'collections'):
            for coll in ax.collections:
                cbar = getattr(coll, 'colorbar', None)
                if cbar is not None:
                    _apply_font_to_colorbar(cbar, fc)
    except Exception as e:
        _itk_log.exception("Handled exception in apply_font_to_matplotlib")
        _itk_log.error(f"Error applying matplotlib font settings: {e}")


def make_font_properties(config: dict):
    """Create matplotlib FontProperties from a config dict.

    Useful for mpltern ternary axes and other matplotlib text that needs
    explicit FontProperties objects (not just keyword args).

    Args:
        config: dict with 'font_family', 'font_size', 'font_bold', 'font_italic'
    """
    import matplotlib.font_manager as fm
    fc = get_font_config(config)
    return fm.FontProperties(
        family=fc['family'],
        size=fc['size'],
        weight='bold' if fc['bold'] else 'normal',
        style='italic' if fc['italic'] else 'normal',
    )


def apply_font_to_ternary(ax, config: dict):
    """
    Apply font settings to a mpltern ternary Axes.

    Handles the three ternary axes (taxis, laxis, raxis), title, and legend.

    Args:
        ax: matplotlib ternary Axes (mpltern projection)
        config: dict with font keys
    """
    try:
        fp = make_font_properties(config)
        fc = get_font_config(config)

        # When colored_axes is active each mpltern axis keeps its own color.
        # taxis → element_c color, laxis → element_a color, raxis → element_b color.
        colored = config.get('colored_axes', False)
        axis_tick_colors = {
            'taxis': config.get('axis_c_color', fc['color']) if colored else fc['color'],
            'laxis': config.get('axis_a_color', fc['color']) if colored else fc['color'],
            'raxis': config.get('axis_b_color', fc['color']) if colored else fc['color'],
        }
        for axis_name in ('taxis', 'laxis', 'raxis'):
            axis = getattr(ax, axis_name, None)
            if axis is None:
                continue
            tick_color = axis_tick_colors[axis_name]
            for lbl in axis.get_ticklabels():
                lbl.set_fontproperties(fp)
                lbl.set_color(tick_color)

        legend = ax.get_legend()
        if legend is not None:
            for txt in legend.get_texts():
                txt.set_fontproperties(fp)
                txt.set_color(fc['color'])
            legend.get_frame().set_facecolor('white')
            legend.get_frame().set_alpha(0.9)
            legend.get_frame().set_edgecolor('gray')

        title = ax.get_title()
        if title:
            ax.set_title(title, fontproperties=fp, color=fc['color'])
    except Exception as e:
        _itk_log.exception("Handled exception in apply_font_to_ternary")
        _itk_log.error(f"Error applying ternary font settings: {e}")


def _apply_font_to_colorbar(cbar, fc: dict):
    """Apply font config dict to a matplotlib colorbar."""
    weight = 'bold' if fc['bold'] else 'normal'
    style = 'italic' if fc['italic'] else 'normal'
    cbar.ax.tick_params(labelsize=fc['size'], colors=fc['color'])
    for label in cbar.ax.get_yticklabels():
        label.set_fontfamily(fc['family'])
        label.set_fontweight(weight)
        label.set_fontstyle(style)
        label.set_color(fc['color'])
    if cbar.ax.get_ylabel():
        cbar.set_label(app_units.relabel(cbar.ax.get_ylabel()),
                       fontfamily=fc['family'], fontsize=fc['size'],
                       fontweight=weight, fontstyle=style, color=fc['color'])


def apply_font_to_colorbar_standalone(cbar, config: dict, label_text: str = ""):
    """Apply font settings to a standalone matplotlib colorbar with an explicit label.
    Args:
        cbar (Any): The cbar.
        config (dict): Configuration dictionary.
        label_text (str): The label text.
    """
    fc = get_font_config(config)
    weight = 'bold' if fc['bold'] else 'normal'
    style = 'italic' if fc['italic'] else 'normal'

    cbar.ax.tick_params(labelsize=fc['size'], colors=fc['color'])
    for label in cbar.ax.get_yticklabels():
        label.set_fontfamily(fc['family'])
        label.set_fontweight(weight)
        label.set_fontstyle(style)
        label.set_color(fc['color'])
    if label_text:
        cbar.set_label(app_units.relabel(label_text), fontfamily=fc['family'], fontsize=fc['size'],
                       fontweight=weight, fontstyle=style, color=fc['color'])


# ─────────────────────────────────────────────
# Data filtering
# ─────────────────────────────────────────────

def concat_frames(frames, **kwargs) -> pd.DataFrame:
    """``pd.concat`` for frames that carry DataFrames in their ``attrs``.

    pandas compares the inputs' ``attrs`` with ``==`` while concatenating, and
    comparing two DataFrames with different labels (for example each sample's
    ``attrs['counts']``) raises ``ValueError``. The attrs are set aside for the
    merge and restored on the inputs afterwards; the result carries none, so
    the caller attaches whatever it needs.

    Args:
        frames (list[pd.DataFrame]): Frames to concatenate.
        **kwargs: Passed through to ``pd.concat``.

    Returns:
        pd.DataFrame: The concatenated frame, with empty ``attrs``.
    """
    frames = list(frames)
    saved = [f.attrs for f in frames]
    try:
        for f in frames:
            f.attrs = {}
        return pd.concat(frames, **kwargs)
    finally:
        for f, attrs in zip(frames, saved):
            f.attrs = attrs


def apply_saturation_filter(element_data: pd.DataFrame, config: dict) -> pd.DataFrame:
    """Remove particles where *any* element exceeds the saturation threshold.

    The threshold is in counts. When the table holds another quantity
    (mass, moles, size), the particles' counts must ride along in
    ``element_data.attrs['counts']``, row for row, and are checked instead.

    Args:
        element_data: DataFrame (rows = particles, cols = elements)
        config: dict with 'filter_saturated' and 'saturation_threshold'
    """
    if not config.get('filter_saturated', True):
        return element_data

    threshold = config.get('saturation_threshold', 10000)
    counts = element_data.attrs.get('counts')
    if counts is not None and len(counts) == len(element_data):
        numeric_df = counts.select_dtypes(include='number')
        mask = (numeric_df < threshold).all(axis=1).to_numpy()
    else:
        numeric_df = element_data.select_dtypes(include='number')
        mask = (numeric_df < threshold).all(axis=1)
    filtered = element_data[mask]
    _itk_log.debug(f"Saturation filter: {len(element_data)} → {len(filtered)} particles (threshold={threshold})")
    return filtered


def apply_zero_filter(x: np.ndarray, y: np.ndarray,
                      color: np.ndarray = None) -> tuple:
    """
    Remove entries where x or y ≤ 0.

    Returns:
        (x, y, color) filtered arrays.  color may be None.
    Args:
        x (np.ndarray): Input array or value.
        y (np.ndarray): Input array or value.
        color (np.ndarray): Colour value.
    """
    mask = (x > 0) & (y > 0)
    c = color[mask] if color is not None else None
    return x[mask], y[mask], c


def apply_log_transform(values: np.ndarray, others: list = None):
    """
    Apply log10 to *values*, removing non-positive entries.

    Args:
        values: array to log-transform.
        others: list of companion arrays to filter in parallel (or None).

    Returns:
        (log_values, filtered_others) — filtered_others is a list or None.
    """
    mask = values > 0
    log_vals = np.log10(values[mask])
    if others is not None:
        return log_vals, [o[mask] for o in others]
    return log_vals, None


# ─────────────────────────────────────────────
# Equation evaluation
# ─────────────────────────────────────────────

def evaluate_equation(equation: str, element_data: dict) -> float:
    """Safely evaluate a mathematical equation with element name substitution.

    Supported functions: log (log10), ln, sqrt, abs, min, max, pow.

    Args:
        equation: expression string, e.g. "Fe/Ti"
        element_data: {element_name: float_value, …}

    Raises:
        ValueError on invalid expression.
    """
    expr = equation
    for name, value in element_data.items():
        pattern = r'\b' + re.escape(name) + r'\b'
        expr = re.sub(pattern, str(value), expr)

    expr = (expr
            .replace('log(', 'math.log10(')
            .replace('ln(', 'math.log(')
            .replace('sqrt(', 'math.sqrt(')
            )

    safe_dict = {"__builtins__": {}, "math": math,
                 "abs": abs, "min": min, "max": max, "pow": pow}
    try:
        result = eval(expr, safe_dict)
        if math.isnan(result) or math.isinf(result):
            raise ValueError("Result is NaN or infinite")
        return result
    except ZeroDivisionError:
        _itk_log.exception("Handled exception in evaluate_equation")
        return float('nan')
    except Exception as e:
        raise ValueError(f"Invalid expression: {e}")


def evaluate_equation_array(equation: str, df: pd.DataFrame) -> np.ndarray:
    """
    Evaluate an equation row-by-row over a DataFrame.

    Returns:
        numpy array of results (NaN for failed rows).
    Args:
        equation (str): The equation.
        df (pd.DataFrame): Pandas DataFrame.
    """
    results = np.full(len(df), np.nan)
    for idx, (_, row) in enumerate(df.iterrows()):
        try:
            results[idx] = evaluate_equation(equation, row.to_dict())
        except Exception:
            _itk_log.exception("Handled exception in evaluate_equation_array")
    return results


# ─────────────────────────────────────────────
# Color helpers
# ─────────────────────────────────────────────

def get_sample_color(sample_name: str, index: int, config: dict) -> str:
    """Return hex color for a sample, falling back to default palette.
    Args:
        sample_name (str): The sample name.
        index (int): Row or item index.
        config (dict): Configuration dictionary.
    """
    colors = config.get('sample_colors', {})
    if sample_name in colors:
        return colors[sample_name]
    return DEFAULT_SAMPLE_COLORS[index % len(DEFAULT_SAMPLE_COLORS)]


def seed_suggested_element_colors(config: dict, input_data: dict | None) -> None:
    """Seed default bar/legend colors from an upstream node's suggestions.

    Upstream nodes (e.g. the Particle Classifier) may attach a
    ``label_colors`` dict (``{label: hex}``) to their output for labels they
    synthesized, so a downstream viz node's first render honors the color the
    user already chose upstream instead of an arbitrary palette index.

    A label's entry in ``config['element_colors']`` is only ever touched here
    while it remains "seeded, not manual" (tracked via
    ``config['_seeded_element_colors']``), so it can track later upstream
    color changes (e.g. the user recolors a classifier group). The instant a
    user manually recolors that same label in *this* node (see
    ``_on_element_color_changed``), the label is removed from that tracking
    set and this function leaves it alone forever after — matching every
    other element's existing color precedence.

    Args:
        config (dict): The viz node's own config dict, mutated in place.
        input_data (dict | None): The node's current upstream data snapshot.
    """
    suggested = (input_data or {}).get('label_colors') or {}
    if not suggested:
        return
    # Copy-then-rebind rather than mutating in place. ``setdefault`` would
    # hand back whatever dict is already on the config -- and if that config
    # was built with a shallow ``dict(DEFAULT_CONFIG)``, that IS the
    # class-level default dict, so writing into it would leak these colors
    # into every other node of that class (and persist them). Node __init__s
    # now use deep_copy_config, but this stays defensive so the leak cannot
    # silently return if one regresses.
    colors = dict(config.get('element_colors') or {})
    seeded = set(config.get('_seeded_element_colors') or ())
    for label, hex_color in suggested.items():
        if label not in colors or label in seeded:
            colors[label] = hex_color
            seeded.add(label)
    config['element_colors'] = colors
    config['_seeded_element_colors'] = seeded


def get_display_name(original_name: str, config: dict) -> str:
    """Return custom display name or original.
    Args:
        original_name (str): The original name.
        config (dict): Configuration dictionary.
    """
    return config.get('sample_name_mappings', {}).get(original_name, original_name)


def declutter_pie_labels(ax, annotations, pad=0.03):
    """Keep pie labels apart so none overlaps another, measured as drawn.

    Each label keeps its side of the pie; on each side, labels are pushed
    down one after another until their drawn boxes no longer touch, which
    is what small slices bunched together need, and moved out beside the
    pie so they never sit on a slice. When the labels of one side are taller
    together than the plot, their font is made smaller until they fit. The
    labels are placed again whenever the figure is resized, since their
    size on screen does not change with it.

    Args:
        ax: The pie's axes.
        annotations: The labels' annotations; labels the user placed by hand
            should be left out.
        pad: Smallest gap kept between two labels, in pie radii.
    """
    anns = [a for a in annotations if a is not None]
    if not anns:
        return
    for a in anns:
        a._itk_home = tuple(a.xyann)
        a._itk_size = a.get_fontsize()
    ax._itk_pie_lims = (ax.get_xlim(), ax.get_ylim())
    ax._itk_pie_labels = anns
    ax._itk_pie_pad = pad
    _place_pie_labels(ax)
    fig = ax.figure
    if getattr(fig, '_itk_pie_resize', None) is None:
        try:
            fig._itk_pie_resize = fig.canvas.mpl_connect('resize_event', lambda _e, f=fig: _replace_pie_labels(f))
        except Exception:
            fig._itk_pie_resize = None


def _spread_centres(targets, heights):
    """Centres closest to *targets* (top to bottom) with no two boxes overlapping.

    Boxes that would touch are joined into one block, stacked in order and
    centred on the mean of their targets, so each label moves as little as
    it can from its own slice.
    """
    blocks = []
    for k, (t, h) in enumerate(zip(targets, heights)):
        blocks.append({'items': [k], 'offsets': [0.0], 'height': h, 'aim': [t + h / 2.0]})
        while len(blocks) > 1:
            upper, lower = blocks[-2], blocks[-1]
            upper_bottom = _block_top(upper) - upper['height']
            if _block_top(lower) <= upper_bottom + 1e-12:
                break
            shift = upper['height']
            upper['items'] += lower['items']
            upper['offsets'] += [o + shift for o in lower['offsets']]
            upper['aim'] += lower['aim']
            upper['height'] += lower['height']
            blocks.pop()
    out = [0.0] * len(targets)
    for b in blocks:
        top = _block_top(b)
        for k, o in zip(b['items'], b['offsets']):
            out[k] = top - o - heights[k] / 2.0
    return out


def _block_top(block):
    """Top of a block of stacked boxes placed so their centres sit nearest their aims."""
    return float(np.mean([a + o for a, o in zip(block['aim'], block['offsets'])]))


def _replace_pie_labels(fig):
    """Place the labels of every pie of *fig* again, after a resize."""
    for ax in fig.axes:
        if getattr(ax, '_itk_pie_labels', None):
            _place_pie_labels(ax)


def _place_pie_labels(ax):
    """One placement of the labels set up by :func:`declutter_pie_labels`."""
    anns = ax._itk_pie_labels
    try:
        renderer = ax.figure.canvas.get_renderer()
    except Exception:
        return
    xlim, ylim = ax._itk_pie_lims
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    for a in anns:
        a.xyann = a._itk_home
        a.set_fontsize(a._itk_size)
    room = ax.get_window_extent(renderer).height * 0.92
    for side in (1, -1):
        group = [a for a in anns if (a.xyann[0] >= 0) == (side > 0)]
        tall = sum(a.get_window_extent(renderer).height for a in group) * 1.15
        if group and room > 0 and tall > room:
            for a in group:
                a.set_fontsize(max(5.0, a.get_fontsize() * room / tall))
    for _ in range(6):
        inv = ax.transData.inverted()
        items = []
        for a in anns:
            bb = a.get_window_extent(renderer)
            (_x0, y0), (_x1, y1) = inv.transform([(bb.x0, bb.y0), (bb.x1, bb.y1)])
            x, y = a.xyann
            items.append([a, float(x), float(y), abs(float(y1) - float(y0))])
        pad = max(ax._itk_pie_pad, 0.25 * float(np.median([i[3] for i in items])))
        moved = False
        for side in (1, -1):
            group = sorted((i for i in items if (i[1] >= 0) == (side > 0)),
                           key=lambda i: -i[0]._itk_home[1])
            targets = [i[0]._itk_home[1] for i in group]
            placed = _spread_centres(targets, [i[3] + pad for i in group])
            for i, y in zip(group, placed):
                if abs(i[2] - y) > 1e-9:
                    moved = True
                i[2] = y
        for a, x, y, h in items:
            reach = max(abs(y) - h / 2.0, 0.0)
            clear = float(np.sqrt(max(1.12 ** 2 - reach ** 2, 0.0)))
            a.xyann = (float(np.sign(x) or 1.0) * max(abs(x), clear), y)
        lo, hi = ax.get_ylim()
        new = (min(lo, min(i[2] - i[3] / 2.0 for i in items) - pad),
               max(hi, max(i[2] + i[3] / 2.0 for i in items) + pad))
        ax.set_ylim(*new)
        if not moved and np.allclose(new, (lo, hi)):
            break


def make_viridis_colormap():
    """Create a viridis-like PyQtGraph ColorMap."""
    return pg.ColorMap(VIRIDIS_POSITIONS, VIRIDIS_COLORS)


# ─────────────────────────────────────────────
# Particles-per-mL concentration helpers (shared by all result modules)
# ─────────────────────────────────────────────

def conc_meta_available(input_data) -> bool:
    """
    Report whether any sample in the input carries a usable transport rate.

    Args:
        input_data (dict): Node input data dictionary.

    Returns:
        bool: True when at least one concentration metadata entry reports
            te_available, otherwise False.
    """
    meta = (input_data or {}).get('concentration_meta', {})
    if not isinstance(meta, dict):
        return False
    return any(bool(m and m.get('te_available')) for m in meta.values())


def per_ml_factor(input_data, sample_name) -> float:
    """
    Return the multiplier that converts a particle count to particles per mL.

    The factor is the sample dilution factor divided by its analyzed volume,
    both taken from the concentration metadata attached by the source node.
    When the requested sample name is not found but the metadata contains a
    single entry, that entry is used; this covers single-sample plots whose
    particles are not tagged with a matching source sample name.

    Args:
        input_data (dict): Node input data dictionary.
        sample_name (str): Output sample name to look up.

    Returns:
        float: dilution_factor divided by volume_ml, or 0.0 when unavailable.
    """
    meta = (input_data or {}).get('concentration_meta', {})
    if not isinstance(meta, dict) or not meta:
        return 0.0
    entry = meta.get(sample_name)
    if not entry and len(meta) == 1:
        entry = next(iter(meta.values()))
    if not entry:
        return 0.0
    volume = entry.get('volume_ml', 0.0)
    if not volume or volume <= 0:
        return 0.0
    return entry.get('dilution_factor', 1.0) / volume


def dilution_unavailable_for(input_data, sample_name) -> bool:
    """
    Whether a sample's particles/mL was explicitly disabled due to a
    dilution-factor mismatch during a merge (see
    tools.particle_filter.resolve_dilution_conflict) -- distinct from simply
    having no calibration entered at all. Callers that render particles/mL
    as literal text should check this before formatting a number, so a
    corrupted sample reads as an explicit "N/A" rather than a misleadingly
    plausible-looking value. Internal scaling arithmetic (bar heights, pie
    values, etc.) is NOT gated on this -- per_ml_factor keeps returning 0.0
    for this case, same as the pre-existing "no calibration" convention, by
    deliberate design (see july22.md issue #7).

    Args:
        input_data (dict): Node input data dictionary.
        sample_name (str): Output sample name to look up.

    Returns:
        bool: True when this sample's particles/mL was explicitly disabled.
    """
    meta = (input_data or {}).get('concentration_meta', {})
    if not isinstance(meta, dict) or not meta:
        return False
    entry = meta.get(sample_name)
    if not entry and len(meta) == 1:
        entry = next(iter(meta.values()))
    if not entry:
        return False
    return (bool(entry.get('dilution_mismatch'))
            and entry.get('dilution_choice') == 'unavailable')


def single_sample_name(input_data):
    """
    Return the sample name for single-sample input data.

    Args:
        input_data (dict): Node input data dictionary.

    Returns:
        str: Sample name, or None when not single-sample input.
    """
    if input_data and input_data.get('type') == 'sample_data':
        return input_data.get('sample_name')
    return None


def count_to_per_ml(count, input_data, sample_name) -> float:
    """
    Convert a particle count to particles per mL for a given sample.

    Args:
        count (float): Particle count to convert.
        input_data (dict): Node input data dictionary.
        sample_name (str): Output sample name to look up.

    Returns:
        float: Concentration in particles per mL, or 0.0 when unavailable.
    """
    return count * per_ml_factor(input_data, sample_name)


def per_ml_active(cfg, input_data) -> bool:
    """
    Report whether the particles-per-mL unit should be used for drawing.

    Args:
        cfg (dict): Plot configuration.
        input_data (dict): Node input data dictionary.

    Returns:
        bool: True when the unit is selected and a transport rate is available.
    """
    return cfg.get('y_axis_unit', 'count') == 'per_ml' and conc_meta_available(input_data)


def format_per_ml(value, renderer: Renderer = Renderer.HTML,
                  config: dict | None = None, unavailable: bool = False) -> str:
    """
    Format a particles-per-mL value as a mantissa times ten-to-a-power.

    The exponent is raised by the target rendering engine using the same
    font-aware mechanism as Atomic Notation element labels, so the label
    renders in the user's selected font (and bold/italic) rather than the
    engine default:

        Renderer.MATHTEXT  →  $\\mathrm{5.00\\times10^{6}}$  (matplotlib)
                              with mathtext font synced to config
        Renderer.HTML      →  font-styled span with 5.00×10<sup>6</sup>  (Qt)

    Args:
        value (float): Concentration value.
        renderer (Renderer): Target rendering engine (default: HTML).
        config (dict | None): Font config dict. When provided, the label is
            rendered in the configured family/weight/style; for MATHTEXT this
            also syncs the mathtext font immediately.
        unavailable (bool): When True, ``value`` is ignored and an explicit
            "N/A" label is returned instead -- pass the result of
            ``dilution_unavailable_for`` for the sample this label
            represents.

    Returns:
        str: Formatted label ready to pass to the target renderer.
    """
    if unavailable:
        if renderer == Renderer.MATHTEXT:
            return r'$\mathrm{N/A}$'
        return "N/A (dilution mismatch)"
    try:
        v = float(value)
    except (TypeError, ValueError):
        _itk_log.exception("Handled exception in format_per_ml")
        return "0"
    if v == 0:
        return "0"
    exponent = int(np.floor(np.log10(abs(v))))
    mantissa = v / (10 ** exponent)
    if abs(mantissa) >= 9.995:
        mantissa /= 10.0
        exponent += 1

    fc = get_font_config(config) if config else None

    if renderer == Renderer.MATHTEXT:
        if fc:
            _configure_mathtext_font(fc['family'])
            if fc.get('bold'):
                cmd = r'\mathbf'
            elif fc.get('italic'):
                cmd = r'\mathit'
            else:
                cmd = r'\mathrm'
        else:
            cmd = r'\mathrm'
        return f"${cmd}{{{mantissa:.2f}\\times10^{{{exponent}}}}}$"

    body = f"{mantissa:.2f}×10<sup>{exponent}</sup>"
    if fc:
        styles = [f"font-family:'{fc['family']}'"]
        if fc.get('bold'):
            styles.append("font-weight:bold")
        if fc.get('italic'):
            styles.append("font-style:italic")
        return f"<span style=\"{';'.join(styles)};\">{body}</span>"
    return body


def apply_sci_y_axis(plot_item, config: dict | None = None):
    """Render the left axis tick labels of a pyqtgraph plot as ten-to-a-power.

    The existing left axis is reused, never swapped, to avoid breaking the
    plot layout. When that axis is an HtmlAxisItem the exponent is raised with
    Qt HTML (``10<sup>6</sup>``) in the configured font; otherwise a Unicode
    superscript is used so the default axis still renders a power of ten.

    Args:
        plot_item (Any): Target pyqtgraph PlotItem.
        config (dict | None): Font config dict applied to the tick labels.
    """
    fc = get_font_config(config) if config else None

    try:
        axis = plot_item.getAxis('left')
    except Exception:
        _itk_log.exception("Handled exception in apply_sci_y_axis")
        return

    is_html = isinstance(axis, HtmlAxisItem)

    def _decompose(v):
        exponent = int(np.floor(np.log10(abs(v))))
        mantissa = v / (10 ** exponent)
        if abs(mantissa) >= 9.995:
            mantissa /= 10.0
            exponent += 1
        return mantissa, exponent

    def _tick_strings_html(values, scale, spacing):
        out = []
        for v in values:
            if v == 0:
                out.append("0")
                continue
            mantissa, exponent = _decompose(v)
            if abs(mantissa - 1.0) < 0.05:
                out.append(f"10<sup>{exponent}</sup>")
            else:
                out.append(f"{mantissa:.1f}×10<sup>{exponent}</sup>")
        return out

    def _tick_strings_unicode(values, scale, spacing):
        sup = str.maketrans("0123456789-", "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079\u207b")
        out = []
        for v in values:
            if v == 0:
                out.append("0")
                continue
            mantissa, exponent = _decompose(v)
            exp_str = str(int(exponent)).translate(sup)
            if abs(mantissa - 1.0) < 0.05:
                out.append(f"10{exp_str}")
            else:
                out.append(f"{mantissa:.1f}\u00d710{exp_str}")
        return out

    try:
        axis.enableAutoSIPrefix(False)

        tick_font = None
        if is_html:
            fc_use = fc or get_font_config(None)
            tick_font = QFont(fc_use['family'], int(fc_use['size']))
            tick_font.setBold(bool(fc_use.get('bold')))
            tick_font.setItalic(bool(fc_use.get('italic')))
            axis.setStyle(tickFont=tick_font)
        axis.tickStrings = _tick_strings_unicode

        try:
            measure_font = tick_font or axis.style.get('tickFont')
            if measure_font is None:
                measure_font = QFont()
            fm = QFontMetricsF(measure_font)
            r0, r1 = axis.range
            length = max(1.0, float(axis.geometry().height() or 1.0))
            levels = axis.tickValues(r0, r1, length)
            scale = axis.autoSIPrefixScale * axis.scale
            max_w = 0.0
            for spacing, vals in levels:
                for s in axis.tickStrings(vals, scale, spacing):
                    if isinstance(s, str) and s:
                        max_w = max(max_w, fm.horizontalAdvance(s))
            if max_w > 0:
                offset = axis.style['tickTextOffset'][0]
                tick_len = max(0, axis.style['tickLength'])
                reserved = int(max_w) + offset + tick_len + 6
                if axis.label is not None and axis.label.isVisible():
                    reserved += int(axis.label.boundingRect().height() * 0.8)
                axis.setWidth(reserved)
        except Exception:
            _itk_log.exception("Handled exception in apply_sci_y_axis")
    except Exception:
        _itk_log.exception("Handled exception in apply_sci_y_axis")


def per_ml_unit_label(per_ml: bool, base: str = "Particle Count") -> str:
    """
    Return the appropriate y-axis label for the active unit.

    Args:
        per_ml (bool): Whether particles-per-mL is active.
        base (str): Label used when counts are shown.

    Returns:
        str: Axis label text.
    """
    return "Particles/mL" if per_ml else base


# ─────────────────────────────────────────────
# Particle-by-element matrix extraction
# ─────────────────────────────────────────────

def build_element_matrix(particles: list, data_key: str,
                         raw: bool = False,
                         dedupe: bool = False) -> pd.DataFrame | None:
    """Build a particles × elements DataFrame from a list of particle dicts.

    This is the shared choke point for every node that needs a
    particles×composition table (scatter/correlation, isotopic ratio,
    composition wheel), which is why classifier awareness lives here rather
    than being re-implemented per node.

    Args:
        particles: list of particle dicts
        data_key: key inside each particle dict ('elements', 'element_mass_fg', etc.)
        raw: read each particle's REAL isotope composition instead of the
            Particle Classifier's collapsed ``{bucket_label: value}`` entry.
            Without this a classifier stream yields a single-column matrix
            (one bucket per particle), which is why every multi-key chart
            degenerates on classifier input. No effect on non-classifier
            data -- see ``results.classifier_view.composition``.
        dedupe: drop double-counted copies first. The classifier's
            ``double_count`` overlap mode emits one source particle once per
            matching definition, and each copy carries the same real
            composition -- so any statistic computed off this matrix
            (Pearson r, clustering) would silently double-weight it. Pair
            this with ``raw=True`` for anything statistical; leave it off
            when per-bucket multiplicity is the point.

    Returns:
        A DataFrame, or None when there is nothing to build.
    """
    if not particles:
        return None

    from results.classifier_view import composition, dedupe_particles

    if dedupe:
        particles = dedupe_particles(particles)

    def _comp(p):
        return composition(p, data_key) if raw else (p.get(data_key) or {})

    all_elements = set()
    for p in particles:
        all_elements.update(_comp(p).keys())
    if not all_elements:
        return None
    all_elements = sort_isotopes_by_mass(all_elements)

    rows = []
    for p in particles:
        d = _comp(p)
        row = []
        for elem in all_elements:
            v = d.get(elem, 0)
            if data_key == 'elements':
                row.append(max(0, v))
            else:
                row.append(v if (v > 0 and not np.isnan(v)) else 0)
        rows.append(row)

    return pd.DataFrame(rows, columns=pd.Index(list(all_elements)))


# ─────────────────────────────────────────────
# Automated correlation detection
# ─────────────────────────────────────────────

def compute_correlation_matrix(df: pd.DataFrame, min_nonzero: int = 10) -> pd.DataFrame:
    """
    Compute pairwise Pearson correlation for all element columns.

    Only considers pairs where both columns have ≥ min_nonzero positive values.

    Args:
        df: particles × elements DataFrame
        min_nonzero: minimum number of jointly non-zero observations

    Returns:
        Correlation matrix as DataFrame (NaN where insufficient data).
    """
    cols = list(df.columns)
    n = len(cols)
    corr = pd.DataFrame(np.nan, index=cols, columns=cols)

    for i in range(n):
        corr.iloc[i, i] = 1.0
        for j in range(i + 1, n):
            x = df[cols[i]].values
            y = df[cols[j]].values
            mask = (x > 0) & (y > 0)
            if mask.sum() >= min_nonzero:
                r = np.corrcoef(x[mask], y[mask])[0, 1]
                corr.iloc[i, j] = r
                corr.iloc[j, i] = r

    return corr


def find_top_correlations(df: pd.DataFrame, n_top: int = 10,
                          min_nonzero: int = 10) -> list[dict]:
    """
    Find the top-N strongest correlations (by |r|) among all element pairs.

    Args:
        df: particles × elements DataFrame
        n_top: number of top correlations to return
        min_nonzero: minimum jointly non-zero observations

    Returns:
        List of dicts: [{'x': elem1, 'y': elem2, 'r': corr_value, 'n': count}, …]
        sorted by descending |r|.
    """
    corr = compute_correlation_matrix(df, min_nonzero)
    cols = list(corr.columns)
    pairs = []

    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            r = corr.iloc[i, j]
            if not np.isnan(r):
                x = df[cols[i]].values
                y = df[cols[j]].values
                count = int(((x > 0) & (y > 0)).sum())
                pairs.append({'x': cols[i], 'y': cols[j], 'r': r, 'n': count})

    pairs.sort(key=lambda p: abs(p['r']), reverse=True)
    return pairs[:n_top]


# ─────────────────────────────────────────────
# Custom color bar (PyQtGraph scatter plots)
# ─────────────────────────────────────────────

class CustomColorBar:
    """
    Visual color bar for scatter plots using plot primitives.

    Creates colored rectangles + value labels on the right side of a PlotItem.
    """

    def __init__(self, plot_item, colormap, vmin: float, vmax: float,
                 config: dict, element_name: str = ""):
        self.plot_item = plot_item
        self.colormap = colormap
        self.vmin = vmin
        self.vmax = vmax
        self.config = config
        self.element_name = element_name
        self.items: list = []

    def create(self) -> list:
        """Draw the color bar and return list of added plot items."""
        try:
            fc = get_font_config(self.config)
            data_type = self.config.get('data_type_display', 'Counts')

            n_seg = 20
            vr = self.plot_item.getViewBox().viewRange()
            xr, yr = vr[0], vr[1]

            bx = xr[1] + 0.05 * (xr[1] - xr[0])
            bw = 0.03 * (xr[1] - xr[0])
            bh = 0.7 * (yr[1] - yr[0])
            by = yr[0] + 0.15 * (yr[1] - yr[0])
            sh = bh / n_seg

            for i, val in enumerate(np.linspace(0, 1, n_seg)):
                rgba = self.colormap.map(val, mode='byte')
                color = QColor(int(rgba[0]), int(rgba[1]), int(rgba[2]), 255)
                yp = by + i * sh
                rx = [bx, bx + bw, bx + bw, bx, bx]
                ry = [yp, yp, yp + sh, yp + sh, yp]
                item = pg.PlotDataItem(x=rx, y=ry, fillLevel=yp,
                                       fillBrush=pg.mkBrush(color),
                                       pen=pg.mkPen(color))
                self.plot_item.addItem(item)
                self.items.append(item)

            for i in range(5):
                frac = i / 4
                val = self.vmin + frac * (self.vmax - self.vmin)
                yp = by + frac * bh
                ti = pg.TextItem(f"{val:.2f}", color=fc['color'], anchor=(0, 0.5))
                ti.setPos(bx + bw + 0.01 * (xr[1] - xr[0]), yp)
                self.plot_item.addItem(ti)
                self.items.append(ti)

            if self.element_name:
                title = f"{self.element_name} ({data_type})"
                ti = pg.TextItem(title, color=fc['color'], anchor=(0.5, 0))
                ti.setPos(bx + bw / 2, by + bh + 0.05 * (yr[1] - yr[0]))
                self.plot_item.addItem(ti)
                self.items.append(ti)

            return self.items
        except Exception as e:
            _itk_log.exception("Handled exception in create")
            _itk_log.error(f"Error creating color bar: {e}")
            return []

    def remove(self):
        """Remove all color bar items from the plot."""
        for item in self.items:
            try:
                self.plot_item.removeItem(item)
            except Exception:
                _itk_log.exception("Handled exception in remove")
        self.items.clear()


# ─────────────────────────────────────────────
# PyQtGraph scatter helpers
# ─────────────────────────────────────────────

def create_single_color_scatter(plot_item, x, y, config, color='#3B82F6'):
    """Add a uniform-color scatter to plot_item. Returns the ScatterPlotItem."""
    size = config.get('marker_size', 6) ** 2
    alpha = int(config.get('marker_alpha', 0.7) * 255)
    c = QColor(color)
    scatter = pg.ScatterPlotItem(
        x=x, y=y, size=size,
        pen=pg.mkPen(color='black', width=0.5),
        brush=pg.mkBrush(c.red(), c.green(), c.blue(), alpha)
    )
    plot_item.addItem(scatter)
    return scatter


def create_color_mapped_scatter(plot_item, x, y, color_values, config,
                                base_color='#3B82F6', element_name="",
                                active_color_bars=None):
    """Add a color-mapped scatter to plot_item.

    Returns the ScatterPlotItem.
    If active_color_bars (list) is provided, appends the new CustomColorBar to it.
    """
    try:
        valid = ~np.isnan(color_values)
        if not np.any(valid):
            return create_single_color_scatter(plot_item, x, y, config, base_color)

        cmin, cmax = np.nanmin(color_values), np.nanmax(color_values)
        if cmax == cmin:
            return create_single_color_scatter(plot_item, x, y, config, base_color)

        norm = (color_values - cmin) / (cmax - cmin)
        cmap = make_viridis_colormap()

        size = config.get('marker_size', 6) ** 2
        alpha = int(config.get('marker_alpha', 0.7) * 255)

        spots = []
        for i in range(len(x)):
            if np.isnan(color_values[i]):
                c = QColor(base_color)
                brush = (c.red(), c.green(), c.blue(), alpha)
            else:
                rgba = cmap.map(norm[i], mode='byte')
                brush = (int(rgba[0]), int(rgba[1]), int(rgba[2]), alpha)
            spots.append({
                'pos': (x[i], y[i]),
                'size': size,
                'pen': pg.mkPen(color='black', width=0.5),
                'brush': pg.mkBrush(*brush)
            })

        scatter = pg.ScatterPlotItem()
        scatter.addPoints(spots)
        plot_item.addItem(scatter)

        if element_name and active_color_bars is not None:
            cb = CustomColorBar(plot_item, cmap, cmin, cmax, config, element_name)
            cb.create()
            active_color_bars.append(cb)

        return scatter
    except Exception as e:
        _itk_log.exception("Handled exception in create_color_mapped_scatter")
        _itk_log.error(f"Error creating color-mapped scatter: {e}")
        return create_single_color_scatter(plot_item, x, y, config, base_color)


def add_trend_line(plot_item, x, y, color):
    """Add a dashed linear regression line."""
    try:
        if len(x) > 1:
            z = np.polyfit(x, y, 1)
            p = np.poly1d(z)
            xt = np.linspace(x.min(), x.max(), 100)
            plot_item.addItem(pg.PlotDataItem(
                x=xt, y=p(xt),
                pen=pg.mkPen(color=color, style=Qt.DashLine, width=2)))
    except Exception as e:
        _itk_log.exception("Handled exception in add_trend_line")
        _itk_log.error(f"Error adding trend line: {e}")


def add_correlation_text(plot_item, x, y, config):
    """Add Pearson r text in the top-left corner of the plot."""
    try:
        if len(x) > 1:
            r = np.corrcoef(x, y)[0, 1]
            fc = get_font_config(config)
            ti = pg.TextItem(f'r = {r:.3f}', anchor=(0, 1), color=fc['color'])
            plot_item.addItem(ti)
            vr = plot_item.getViewBox().state['viewRange']
            ti.setPos(vr[0][0] + 0.05 * (vr[0][1] - vr[0][0]),
                      vr[1][0] + 0.95 * (vr[1][1] - vr[1][0]))
    except Exception as e:
        _itk_log.exception("Handled exception in add_correlation_text")
        _itk_log.error(f"Error adding correlation text: {e}")


# ─────────────────────────────────────────────
# Export / download helpers
# ─────────────────────────────────────────────

# ─────────────────────────────────────────────
# Download Configuration Dialog
# ─────────────────────────────────────────────

class DownloadConfigDialog(QDialog):
    """
    Unified download configuration dialog for all plot types.

    Supports PNG (with scale or custom pixel size), SVG, PDF, and CSV output.
    Used by both PyQtGraph and Matplotlib export helpers.

    CSV export requires the caller to attach data via set_csv_data() before
    calling exec(). The dialog hides irrelevant resolution/appearance
    controls when CSV is selected.
    """

    FORMATS_PYQTGRAPH  = ['PNG', 'SVG', 'PDF', 'CSV']
    FORMATS_MATPLOTLIB = ['PNG', 'SVG', 'PDF', 'CSV']

    def __init__(self, default_filename: str = 'figure',
                 formats: list[str] | None = None,
                 parent=None):
        super().__init__(parent)
        self.setWindowTitle("Export Figure")
        self.setMinimumWidth(380)
        self._filename_base = default_filename
        self._formats = formats or self.FORMATS_PYQTGRAPH
        self._csv_data = None
        self._csv_columns = None
        self._build_ui()

    # ── Public API for CSV data ──────────────────────────────

    def set_csv_data(self, data, columns: dict | None = None):
        """
        Attach data so the dialog can export CSV directly.

        Args:
            data: one of:
                - pd.DataFrame  (particles × elements, or x/y columns)
                - dict           {sample_name: pd.DataFrame}
                - list[dict]     particle dicts (will be flattened)
                - dict with 'x'/'y' keys  → simple two-column frame
            columns: optional rename mapping, e.g. {'x': 'Fe (counts)', 'y': 'Ti (counts)'}
        """
        self._csv_data = data
        self._csv_columns = columns

    # ── UI Construction ──────────────────────────────────────

    def _build_ui(self):
        layout = QVBoxLayout(self)

        # ── File ──────────────────────────────────────────────
        file_group = QGroupBox("File")
        fl = QFormLayout(file_group)

        self.filename_edit = QLineEdit(self._filename_base)
        fl.addRow("Filename (no ext):", self.filename_edit)

        self.fmt_combo = QComboBox()
        self.fmt_combo.addItems(self._formats)
        self.fmt_combo.currentTextChanged.connect(self._on_format_change)
        fl.addRow("Format:", self.fmt_combo)

        layout.addWidget(file_group)

        # ── Resolution / Size ─────────────────────────────────
        self._res_group = QGroupBox("Resolution / Size")
        fl2 = QFormLayout(self._res_group)

        self.use_custom_size = QCheckBox("Use custom pixel dimensions")
        self.use_custom_size.setChecked(False)
        self.use_custom_size.stateChanged.connect(self._on_size_toggle)
        fl2.addRow(self.use_custom_size)

        self._scale_row_label = QLabel("Scale factor:")
        self.scale_spin = QSpinBox()
        self.scale_spin.setRange(1, 8)
        self.scale_spin.setValue(2)
        self.scale_spin.setSuffix("×")
        self.scale_spin.setToolTip(
            "Multiplies the on-screen pixel size.\n"
            "2× → double resolution (good for publications).\n"
            "Only applies to PNG.")
        fl2.addRow(self._scale_row_label, self.scale_spin)

        self._dpi_row_label = QLabel("DPI (PNG/PDF):")
        self.dpi_spin = QSpinBox()
        self.dpi_spin.setRange(72, 1200)
        self.dpi_spin.setValue(300)
        self.dpi_spin.setSuffix(" dpi")
        fl2.addRow(self._dpi_row_label, self.dpi_spin)
        self._dpi_row_label.setVisible(False)
        self.dpi_spin.setVisible(False)

        self._w_label = QLabel("Width:")
        self.width_spin = QSpinBox()
        self.width_spin.setRange(400, 8000)
        self.width_spin.setValue(1920)
        self.width_spin.setSuffix(" px")
        fl2.addRow(self._w_label, self.width_spin)

        self._h_label = QLabel("Height:")
        self.height_spin = QSpinBox()
        self.height_spin.setRange(300, 6000)
        self.height_spin.setValue(1200)
        self.height_spin.setSuffix(" px")
        fl2.addRow(self._h_label, self.height_spin)

        layout.addWidget(self._res_group)

        # ── Appearance ────────────────────────────────────────
        self._app_group = QGroupBox("Appearance")
        fl3 = QFormLayout(self._app_group)

        self.bg_combo = QComboBox()
        self.bg_combo.addItems(['White', 'Transparent', 'Black'])
        fl3.addRow("Background:", self.bg_combo)

        layout.addWidget(self._app_group)

        self._csv_group = QGroupBox("CSV Options")
        fl4 = QFormLayout(self._csv_group)

        self.csv_separator_combo = QComboBox()
        self.csv_separator_combo.addItems(['Comma (,)', 'Semicolon (;)', 'Tab'])
        fl4.addRow("Separator:", self.csv_separator_combo)

        self.csv_include_index = QCheckBox("Include row index")
        self.csv_include_index.setChecked(False)
        fl4.addRow(self.csv_include_index)

        self.csv_decimal_spin = QSpinBox()
        self.csv_decimal_spin.setRange(1, 12)
        self.csv_decimal_spin.setValue(6)
        self.csv_decimal_spin.setSuffix(" digits")
        fl4.addRow("Decimal precision:", self.csv_decimal_spin)

        layout.addWidget(self._csv_group)
        self._csv_group.setVisible(False)

        # ── Buttons ───────────────────────────────────────────
        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

        self._on_format_change(self.fmt_combo.currentText())
        self._on_size_toggle()

    # ── Slot helpers ─────────────────────────────────────────

    def _on_format_change(self, fmt: str):
        is_png = (fmt == 'PNG')
        is_csv = (fmt == 'CSV')

        self._res_group.setVisible(not is_csv)
        self._app_group.setVisible(not is_csv)
        self._csv_group.setVisible(is_csv)

        if not is_csv:
            self.use_custom_size.setEnabled(is_png)
            self.scale_spin.setEnabled(is_png and not self.use_custom_size.isChecked())
            self._scale_row_label.setEnabled(is_png and not self.use_custom_size.isChecked())
            self.width_spin.setEnabled(is_png and self.use_custom_size.isChecked())
            self.height_spin.setEnabled(is_png and self.use_custom_size.isChecked())
            self._w_label.setEnabled(is_png and self.use_custom_size.isChecked())
            self._h_label.setEnabled(is_png and self.use_custom_size.isChecked())
            self.bg_combo.setEnabled(fmt != 'SVG')

    def _on_size_toggle(self):
        custom = self.use_custom_size.isChecked()
        is_png = self.fmt_combo.currentText() == 'PNG'
        self.scale_spin.setEnabled(not custom and is_png)
        self._scale_row_label.setEnabled(not custom and is_png)
        self.width_spin.setEnabled(custom and is_png)
        self.height_spin.setEnabled(custom and is_png)
        self._w_label.setEnabled(custom and is_png)
        self._h_label.setEnabled(custom and is_png)

    def show_dpi_control(self, visible: bool = True):
        """Call from Matplotlib callers to expose the DPI spinner.
        Args:
            visible (bool): Whether the item is visible.
        """
        self._dpi_row_label.setVisible(visible)
        self.dpi_spin.setVisible(visible)

    # ── Result ────────────────────────────────────────────────

    def _get_csv_separator(self) -> str:
        text = self.csv_separator_combo.currentText()
        if 'Semicolon' in text:
            return ';'
        elif 'Tab' in text:
            return '\t'
        return ','

    def collect(self) -> dict:
        return {
            'filename':         self.filename_edit.text().strip() or 'figure',
            'format':           self.fmt_combo.currentText(),
            'scale':            self.scale_spin.value(),
            'dpi':              self.dpi_spin.value(),
            'use_custom_size':  self.use_custom_size.isChecked(),
            'width':            self.width_spin.value(),
            'height':           self.height_spin.value(),
            'background':       self.bg_combo.currentText(),
            'csv_separator':    self._get_csv_separator(),
            'csv_include_index': self.csv_include_index.isChecked(),
            'csv_precision':    self.csv_decimal_spin.value(),
        }


# ─────────────────────────────────────────────
# CSV Data Export
# ─────────────────────────────────────────────

def _prepare_csv_dataframe(data, columns: dict | None = None) -> pd.DataFrame:
    """Normalise various data shapes into a single DataFrame for CSV export.

    Accepted input types:
        - pd.DataFrame       → returned as-is (with optional column rename)
        - dict of DataFrames → concatenated with a 'Sample' column
        - list[dict]         → flattened particle dicts
        - dict with arrays   → simple column frame (e.g. {'x': [...], 'y': [...]})
    """
    if isinstance(data, pd.DataFrame):
        df = data.copy()

    elif isinstance(data, dict) and all(isinstance(v, pd.DataFrame) for v in data.values()):
        frames = []
        for name, frame in data.items():
            f = frame.copy()
            f.insert(0, 'Sample', name)
            frames.append(f)
        df = concat_frames(frames, ignore_index=True)

    elif isinstance(data, list) and len(data) > 0 and isinstance(data[0], dict):
        rows = []
        for p in data:
            row = {}
            for key, val in p.items():
                if isinstance(val, dict):
                    for k2, v2 in val.items():
                        col = f"{k2}" if key == 'elements' else f"{k2} ({app_units.relabel(key)})"
                        row[col] = v2
                else:
                    row[key] = val
            rows.append(row)
        df = pd.DataFrame(rows).fillna(0)

    elif isinstance(data, dict):
        df = pd.DataFrame(data)

    else:
        raise ValueError(f"Unsupported data type for CSV export: {type(data)}")

    if columns:
        df = df.rename(columns=columns)

    return df


def export_csv(data, parent, default_name: str = 'data',
               columns: dict | None = None,
               separator: str = ',',
               include_index: bool = False,
               precision: int = 6):
    """
    Export data to CSV with a file-save dialog.

    Args:
        data:          DataFrame, dict of DataFrames, list of particle dicts, etc.
        parent:        QWidget parent for dialogs
        default_name:  suggested filename (no extension)
        columns:       optional column rename mapping
        separator:     CSV delimiter
        include_index: whether to write the DataFrame index
        precision:     float decimal places
    """
    ext = 'tsv' if separator == '\t' else 'csv'
    path, _ = QFileDialog.getSaveFileName(
        parent, "Export Data",
        f"{default_name}.{ext}",
        "CSV Files (*.csv *.tsv);;All Files (*)"
    )
    if not path:
        return
    if not path.lower().endswith(('.csv', '.tsv')):
        path += f'.{ext}'

    try:
        df = _prepare_csv_dataframe(data, columns)
        df.to_csv(path, sep=separator, index=include_index,
                  float_format=f'%.{precision}f')
        QMessageBox.information(
            parent, "Saved",
            f"Exported {len(df)} rows × {len(df.columns)} columns to:\n{path}"
        )
    except Exception as e:
        QMessageBox.critical(parent, "Export Error", f"CSV export failed:\n{e}")
        import traceback; traceback.print_exc()


def export_plot_data_csv(x_data, y_data, parent,
                         x_label: str = 'X', y_label: str = 'Y',
                         color_data=None, color_label: str = '',
                         sample_labels=None,
                         default_name: str = 'plot_data',
                         separator: str = ',',
                         include_index: bool = False,
                         precision: int = 6):
    """
    Export scatter / correlation plot arrays to CSV.

    Handles single-sample and multi-sample data.

    Args:
        x_data:        np.ndarray  OR  list[np.ndarray]
        y_data:        np.ndarray  OR  list[np.ndarray]
        color_data:    optional np.ndarray or list[np.ndarray]
        sample_labels: list of sample name strings
    """
    if isinstance(x_data, np.ndarray):
        x_data = [x_data]
        y_data = [y_data]
        color_data = [color_data] if color_data is not None else None
        sample_labels = sample_labels or ['']

    rows = []
    for i, (x, y) in enumerate(zip(x_data, y_data)):
        sample = sample_labels[i] if sample_labels else ''
        for j in range(len(x)):
            row = {}
            if sample:
                row['Sample'] = sample
            row[x_label] = x[j]
            row[y_label] = y[j]
            if color_data is not None and i < len(color_data) and color_data[i] is not None:
                row[color_label or 'Color'] = color_data[i][j]
            rows.append(row)

    df = pd.DataFrame(rows)
    export_csv(df, parent, default_name,
               separator=separator, include_index=include_index,
               precision=precision)


def export_element_matrix_csv(df: pd.DataFrame, parent,
                              default_name: str = 'particle_data',
                              separator: str = ',',
                              include_index: bool = False,
                              precision: int = 6):
    """Export a particles × elements DataFrame directly to CSV.
    Args:
        df (pd.DataFrame): Pandas DataFrame.
        parent (Any): Parent widget or object.
        default_name (str): The default name.
        separator (str): The separator.
        include_index (bool): The include index.
        precision (int): The precision.
    """
    export_csv(df, parent, default_name,
               separator=separator, include_index=include_index,
               precision=precision)


# ─────────────────────────────────────────────
# Unified PyQtGraph export (PNG / SVG / PDF / CSV)
# ─────────────────────────────────────────────

def download_pyqtgraph_figure(plot_widget, parent,
                               default_name: str = 'figure',
                               csv_data=None,
                               csv_columns: dict | None = None,
                               export_item=None):
    """
    Export a PyQtGraph graphics target to PNG, SVG, PDF, or CSV.

    By default, the full widget scene is exported. When ``export_item`` is
    supplied, export targets that specific subplot/item while reusing the same
    export dialog and output options.

    Args:
        plot_widget:  pg.GraphicsLayoutWidget
        parent:       QWidget parent for dialogs
        default_name: suggested filename stem (no extension)
        csv_data:     data to export when CSV is chosen (DataFrame, dict, etc.)
        csv_columns:  optional column rename mapping for CSV
        export_item:  optional ``QGraphicsItem`` (e.g., ``pg.PlotItem``) to
                      export instead of the full scene.
    """
    import pyqtgraph.exporters as exp

    dlg = DownloadConfigDialog(default_name, parent=parent)
    if csv_data is not None:
        dlg.set_csv_data(csv_data, csv_columns)
    result = dlg.exec()
    release_window(dlg)
    if result != QDialog.Accepted:
        return

    cfg = dlg.collect()
    fmt = cfg['format']

    # ── CSV branch ────────────────────────────────────────────
    if fmt == 'CSV':
        if csv_data is None and dlg._csv_data is None:
            QMessageBox.warning(parent, "No Data",
                                "No data available for CSV export.\n"
                                "Choose an image format instead.")
            return
        data = csv_data if csv_data is not None else dlg._csv_data
        export_csv(data, parent, cfg['filename'],
                   columns=csv_columns or dlg._csv_columns,
                   separator=cfg['csv_separator'],
                   include_index=cfg['csv_include_index'],
                   precision=cfg['csv_precision'])
        return

    # ── Image / vector branch ─────────────────────────────────
    ext_map = {'PNG': 'png', 'SVG': 'svg', 'PDF': 'pdf'}
    ext = ext_map[fmt]

    path, _ = QFileDialog.getSaveFileName(
        parent, "Save Figure",
        f"{cfg['filename']}.{ext}",
        f"{fmt} Files (*.{ext});;All Files (*)"
    )
    if not path:
        return
    if not path.lower().endswith(f'.{ext}'):
        path += f'.{ext}'

    try:
        scene = plot_widget.scene()
        target = export_item if export_item is not None else scene
        source_rect = None
        if export_item is not None:
            try:
                from PySide6.QtCore import QRectF
                rect = export_item.sceneBoundingRect()
                if rect is not None and rect.isValid():
                    pad_x = max(8.0, rect.width() * 0.03)
                    pad_y = max(8.0, rect.height() * 0.03)
                    source_rect = QRectF(
                        rect.left() - pad_x,
                        rect.top() - pad_y,
                        rect.width() + 2 * pad_x,
                        rect.height() + 2 * pad_y,
                    )
            except Exception:
                _itk_log.exception("Handled exception in download_pyqtgraph_figure")
                source_rect = None

        if fmt == 'SVG':
            exporter = exp.SVGExporter(target)
            if source_rect is not None:
                try:
                    params = exporter.parameters()
                    if 'sourceRect' in params:
                        params['sourceRect'] = source_rect
                except Exception:
                    _itk_log.exception("Handled exception in download_pyqtgraph_figure")
            exporter.export(path)

        elif fmt == 'PNG':
            exporter = exp.ImageExporter(target)
            if source_rect is not None:
                try:
                    params = exporter.parameters()
                    if 'sourceRect' in params:
                        params['sourceRect'] = source_rect
                except Exception:
                    _itk_log.exception("Handled exception in download_pyqtgraph_figure")

            bg = cfg['background']
            if bg == 'Transparent':
                exporter.parameters()['background'] = pg.mkColor(0, 0, 0, 0)
            elif bg == 'Black':
                exporter.parameters()['background'] = pg.mkColor('k')
            else:
                exporter.parameters()['background'] = pg.mkColor('w')

            if cfg['use_custom_size']:
                exporter.parameters()['width']  = cfg['width']
                exporter.parameters()['height'] = cfg['height']
            else:
                if source_rect is not None:
                    exporter.parameters()['width'] = int(source_rect.width() * cfg['scale'])
                    exporter.parameters()['height'] = int(source_rect.height() * cfg['scale'])
                else:
                    exporter.parameters()['width']  = int(plot_widget.width()  * cfg['scale'])
                    exporter.parameters()['height'] = int(plot_widget.height() * cfg['scale'])

            exporter.export(path)

        elif fmt == 'PDF':
            from PySide6.QtPrintSupport import QPrinter
            from PySide6.QtGui import QPainter, QPixmap
            import tempfile, os

            exporter = exp.ImageExporter(target)
            if source_rect is not None:
                try:
                    params = exporter.parameters()
                    if 'sourceRect' in params:
                        params['sourceRect'] = source_rect
                except Exception:
                    _itk_log.exception("Handled exception in download_pyqtgraph_figure")
            exporter.parameters()['background'] = pg.mkColor('w')
            if source_rect is not None:
                exporter.parameters()['width'] = int(source_rect.width() * 3)
                exporter.parameters()['height'] = int(source_rect.height() * 3)
            else:
                exporter.parameters()['width']  = int(plot_widget.width()  * 3)
                exporter.parameters()['height'] = int(plot_widget.height() * 3)

            with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp:
                tmp_path = tmp.name
            exporter.export(tmp_path)

            printer = QPrinter(QPrinter.HighResolution)
            printer.setOutputFormat(QPrinter.PdfFormat)
            printer.setOutputFileName(path)
            printer.setPageOrientation(QPrinter.Landscape)

            pixmap  = QPixmap(tmp_path)
            painter = QPainter(printer)
            rect    = painter.viewport()
            size    = pixmap.size()
            size.scale(rect.size(), Qt.KeepAspectRatio)
            painter.setViewport(rect.x(), rect.y(), size.width(), size.height())
            painter.setWindow(pixmap.rect())
            painter.drawPixmap(0, 0, pixmap)
            painter.end()
            os.unlink(tmp_path)

        QMessageBox.information(parent, "Saved", f"Figure saved to:\n{path}")

    except Exception as e:
        QMessageBox.critical(parent, "Export Error", f"Failed to export figure:\n{e}")
        import traceback; traceback.print_exc()


# ─────────────────────────────────────────────
# Unified Matplotlib export (PNG / SVG / PDF / CSV)
# ─────────────────────────────────────────────

def download_matplotlib_figure(figure, parent,
                                default_name: str = 'figure',
                                csv_data=None,
                                csv_columns: dict | None = None):
    """
    Export a Matplotlib Figure to PNG, SVG, PDF, or CSV.

    Args:
        figure:       matplotlib.figure.Figure
        parent:       QWidget parent for dialogs
        default_name: suggested filename stem (no extension)
        csv_data:     data to export when CSV is chosen
        csv_columns:  optional column rename mapping for CSV
    """
    dlg = DownloadConfigDialog(
        default_name,
        formats=['PNG', 'SVG', 'PDF', 'CSV'],
        parent=parent
    )
    dlg.show_dpi_control(True)
    if csv_data is not None:
        dlg.set_csv_data(csv_data, csv_columns)
    result = dlg.exec()
    release_window(dlg)
    if result != QDialog.Accepted:
        return

    cfg = dlg.collect()
    fmt = cfg['format']

    # ── CSV branch ────────────────────────────────────────────
    if fmt == 'CSV':
        if csv_data is None and dlg._csv_data is None:
            QMessageBox.warning(parent, "No Data",
                                "No data available for CSV export.\n"
                                "Choose an image format instead.")
            return
        data = csv_data if csv_data is not None else dlg._csv_data
        export_csv(data, parent, cfg['filename'],
                   columns=csv_columns or dlg._csv_columns,
                   separator=cfg['csv_separator'],
                   include_index=cfg['csv_include_index'],
                   precision=cfg['csv_precision'])
        return

    # ── Image / vector branch ─────────────────────────────────
    ext_map = {'PNG': 'png', 'SVG': 'svg', 'PDF': 'pdf'}
    ext = ext_map[fmt]

    path, _ = QFileDialog.getSaveFileName(
        parent, "Save Figure",
        f"{cfg['filename']}.{ext}",
        f"{fmt} Files (*.{ext});;All Files (*)"
    )
    if not path:
        return
    if not path.lower().endswith(f'.{ext}'):
        path += f'.{ext}'

    try:
        bg = cfg['background']
        facecolor = 'none' if bg == 'Transparent' else ('black' if bg == 'Black' else 'white')

        figure.savefig(
            path,
            dpi=cfg['dpi'],
            bbox_inches='tight',
            facecolor=facecolor,
            edgecolor='none',
        )
        QMessageBox.information(parent, "Saved", f"Figure saved to:\n{path}")

    except Exception as e:
        QMessageBox.critical(parent, "Export Error", f"Failed to export figure:\n{e}")
        import traceback; traceback.print_exc()
# ─────────────────────────────────────────────
# Generic right-click settings dialog builder
# ─────────────────────────────────────────────

class FontSettingsGroup:
    """
    Reusable font-settings QGroupBox builder.

    Call .build() to get the QGroupBox, then .collect() to read current values.
    """

    def __init__(self, config: dict):
        self._config = config
        self.family_combo = None
        self.size_spin = None
        self.bold_cb = None
        self.italic_cb = None
        self.color_btn = None
        self._color = QColor(config.get('font_color', DEFAULT_FONT_COLOR))

    def build(self, on_change=None) -> QGroupBox:
        group = QGroupBox("Font Settings")
        layout = QFormLayout(group)

        self.family_combo = QComboBox()
        self.family_combo.addItems(FONT_FAMILIES)
        self.family_combo.setCurrentText(self._config.get('font_family', DEFAULT_FONT_FAMILY))
        if on_change:
            self.family_combo.currentTextChanged.connect(on_change)
        layout.addRow("Font Family:", self.family_combo)

        self.size_spin = QSpinBox()
        self.size_spin.setRange(6, 72)
        self.size_spin.setValue(self._config.get('font_size', DEFAULT_FONT_SIZE))
        if on_change:
            self.size_spin.valueChanged.connect(on_change)
        layout.addRow("Font Size:", self.size_spin)

        style_row = QHBoxLayout()
        self.bold_cb = QCheckBox("Bold")
        self.bold_cb.setChecked(self._config.get('font_bold', False))
        self.italic_cb = QCheckBox("Italic")
        self.italic_cb.setChecked(self._config.get('font_italic', False))
        if on_change:
            self.bold_cb.stateChanged.connect(on_change)
            self.italic_cb.stateChanged.connect(on_change)
        style_row.addWidget(self.bold_cb)
        style_row.addWidget(self.italic_cb)
        style_row.addStretch()
        layout.addRow("Style:", style_row)

        self.color_btn = QPushButton()
        self.color_btn.setStyleSheet(
            f"QPushButton {{ background-color: {self._color.name()}; "
            f"border: 1px solid #888; border-radius: 2px; min-height: 25px; }}")
        self.color_btn.clicked.connect(self._pick_color)
        if on_change:
            self.color_btn.clicked.connect(on_change)
        layout.addRow("Color:", self.color_btn)

        return group

    def _pick_color(self):
        new_hex = pick_color_hex(
            self._color.name() if self._color.isValid() else DEFAULT_FONT_COLOR,
            owner=self.color_btn,
            title="Select font colour",
        )
        if new_hex is not None:
            self._color = QColor(new_hex)
            self.color_btn.setStyleSheet(
                f"QPushButton {{ background-color: {new_hex}; "
                f"border: 1px solid #888; border-radius: 2px; min-height: 25px; }}")

    def collect(self) -> dict:
        return {
            'font_family': self.family_combo.currentText(),
            'font_size': self.size_spin.value(),
            'font_bold': self.bold_cb.isChecked(),
            'font_italic': self.italic_cb.isChecked(),
            'font_color': self._color.name(),
        }


class ClassifierViewGroup:
    """Reusable "how should classifier groups be shown" QGroupBox builder.

    Same contract as :class:`FontSettingsGroup` -- ``__init__(config)``,
    ``build()``, ``collect()`` -- so it drops into any settings dialog the
    same way, and its collected key merges straight into ``node.config``
    (which is what actually gets persisted; a new node *attribute* would be
    silently dropped by the save layer's attribute allow-list).

    The group hides itself entirely when the upstream isn't a classifier
    stream, so nodes can embed it unconditionally without showing a control
    that has nothing to act on.

    Args:
        config (dict): The viz node's config.
        input_data (dict | None): The node's current upstream data.
        arity (str): The node's arity class -- one of
            ``classifier_view.ARITY_PER_KEY`` / ``ARITY_KEY_SET`` /
            ``ARITY_MULTI_KEY``. Determines which roles are offered.
        disabled_roles (dict | None): ``{role: reason}`` for roles that are
            valid for this arity in general but not usable right now for a
            node-specific reason (e.g. a role's rendering isn't wired up for
            this node yet, or needs a stream shape this node's current
            upstream doesn't have). Disabled entries stay visible -- with the
            reason appended to the label and as a tooltip -- rather than
            disappearing, so the user can see *why* an option is missing
            instead of wondering where it went.
    """

    def __init__(self, config: dict, input_data: dict | None, arity: str,
                 disabled_roles: dict | None = None):
        self._config = config
        self._input_data = input_data
        self._arity = arity
        self._disabled_roles = disabled_roles or {}
        self.role_combo = None
        self.scope_combo = None
        self._applicable = False

    def build(self, on_change=None):
        from results import classifier_view as cv
        group = QGroupBox("Classifier Groups")
        layout = QVBoxLayout(group)

        self._applicable = cv.is_classifier_stream(self._input_data)
        if not self._applicable:
            na = QLabel("N/A — no Particle Classifier connected upstream.")
            na.setWordWrap(True)
            na.setStyleSheet("color:#94A3B8; font-style:italic;")
            layout.addWidget(na)
            return group

        self.role_combo = QComboBox()
        for role in cv.available_roles(self._arity):
            reason = self._disabled_roles.get(role)
            label = cv.ROLE_LABELS.get(role, role)
            if reason:
                label = f"{label} (disabled for this node: {reason})"
            self.role_combo.addItem(label, role)
            if reason:
                item_idx = self.role_combo.count() - 1
                model_item = self.role_combo.model().item(item_idx)
                if model_item is not None:
                    model_item.setEnabled(False)
                self.role_combo.setItemData(
                    item_idx, f"Disabled for this node: {reason}", Qt.ToolTipRole)

        current = cv.effective_role(self._config, self._input_data, self._arity)
        if current in self._disabled_roles:
            # A stored role that's disabled for this instance (e.g. saved
            # while single-sample, now multi-sample) -- fall back rather
            # than leaving a disabled item selected.
            current = cv.default_role(self._arity)
        idx = self.role_combo.findData(current)
        if idx >= 0:
            self.role_combo.setCurrentIndex(idx)
        layout.addWidget(self.role_combo)

        # Aggregation scope (BY DEFINITION vs TOTAL PARTICLE) -- a second,
        # orthogonal axis that only means anything under GROUPS/SERIES (see
        # classifier_view.SCOPE_* docs): every other role either shows real
        # isotopes directly or has no single bucket value to scope at all.
        # Kept visible-but-disabled rather than hidden when not applicable,
        # matching disabled_roles' own convention above, so the control
        # doesn't appear to vanish for no reason as the role changes.
        self.scope_combo = QComboBox()
        for scope in (cv.SCOPE_DEFINITION, cv.SCOPE_TOTAL_PARTICLE):
            self.scope_combo.addItem(cv.SCOPE_LABELS.get(scope, scope), scope)
        current_scope = cv.effective_scope(self._config, self._input_data)
        scope_idx = self.scope_combo.findData(current_scope)
        if scope_idx >= 0:
            self.scope_combo.setCurrentIndex(scope_idx)

        def _sync_scope_enabled():
            is_groups = self.role_combo.currentData() == cv.ROLE_SERIES
            self.scope_combo.setEnabled(is_groups)
            self.scope_combo.setToolTip(
                "" if is_groups else
                "Only applies under GROUPS -- every other role already "
                "shows real isotopes directly, with no single bucket "
                "value for this choice to change.")
        self.role_combo.currentIndexChanged.connect(_sync_scope_enabled)
        _sync_scope_enabled()

        if on_change:
            self.role_combo.currentIndexChanged.connect(on_change)
            self.scope_combo.currentIndexChanged.connect(on_change)
        layout.addWidget(QLabel("Group value comes from:"))
        layout.addWidget(self.scope_combo)

        registry = cv.bucket_registry(self._input_data)
        if registry:
            summary = QLabel("\n".join(
                f"• {cv.bucket_caption(self._input_data, lbl)}"
                for lbl in registry))
            summary.setWordWrap(True)
            summary.setStyleSheet("color:#94A3B8; font-size:11px;")
            layout.addWidget(summary)

        if not cv.has_multiple_buckets(self._input_data):
            note = QLabel(
                "Only one group is defined — panels/colors by group will "
                "not differentiate anything.")
            note.setWordWrap(True)
            note.setStyleSheet("color:#B45309; font-size:11px;")
            layout.addWidget(note)

        return group

    def collect(self) -> dict:
        """Return the config delta, or ``{}`` when the group didn't apply.

        Returning empty rather than a default keeps a node's stored role
        intact while it is temporarily wired to a non-classifier upstream.
        """
        from results import classifier_view as cv
        if not self._applicable or self.role_combo is None:
            return {}
        out = {cv.ROLE_CONFIG_KEY: self.role_combo.currentData()}
        if self.scope_combo is not None:
            out[cv.SCOPE_CONFIG_KEY] = self.scope_combo.currentData()
        return out


class LegendGroup:
    """
    Reusable legend settings QGroupBox builder.

    Call .build() to get the QGroupBox, then .collect() to read current values.
    """

    _POSITIONS = [
        'best', 'upper right', 'upper left', 'lower left', 'lower right',
        'center left', 'center right', 'lower center', 'upper center', 'center',
    ]

    def __init__(self, config: dict):
        self._config = config
        self.show_cb = None
        self.pos_combo = None
        self.outside_cb = None

    def build(self) -> QGroupBox:
        group = QGroupBox("Legend")
        layout = QFormLayout(group)

        self.show_cb = QCheckBox("Show Legend")
        self.show_cb.setChecked(self._config.get('legend_show', False))
        layout.addRow("", self.show_cb)

        self.pos_combo = QComboBox()
        self.pos_combo.addItems(self._POSITIONS)
        cur = self._config.get('legend_position', 'best')
        if cur in self._POSITIONS:
            self.pos_combo.setCurrentText(cur)
        layout.addRow("Position:", self.pos_combo)

        self.outside_cb = QCheckBox("Place Outside Axes")
        self.outside_cb.setChecked(self._config.get('legend_outside', False))
        layout.addRow("", self.outside_cb)

        return group

    def collect(self) -> dict:
        return {
            'legend_show':     self.show_cb.isChecked(),
            'legend_position': self.pos_combo.currentText(),
            'legend_outside':  self.outside_cb.isChecked(),
        }


class ExportSettingsGroup:
    """
    Reusable export settings QGroupBox builder (background colour, format, DPI, figure size).

    Call .build() to get the QGroupBox, then .collect() to read current values.
    """

    _FORMATS = ['SVG', 'PDF', 'PNG', 'EPS']
    _BACKGROUNDS = ['White', 'Transparent', 'Black']

    def __init__(self, config: dict):
        self._config = config
        self._bg_btn = None
        self._bg_color = config.get('bg_color', '#FFFFFF')
        self.fmt_combo = None
        self.dpi_spin = None
        self.custom_size_cb = None
        self.width_spin = None
        self.height_spin = None

    def build(self) -> QGroupBox:
        from PySide6.QtWidgets import QDoubleSpinBox as _QDbl
        group = QGroupBox("Export & Appearance")
        layout = QFormLayout(group)

        self._bg_btn = QPushButton()
        self._bg_btn.setFixedHeight(24)
        self._bg_btn.setStyleSheet(
            f'QPushButton {{ background-color:{self._bg_color}; '
            f'border:1px solid #666; border-radius:2px; }}')
        self._bg_btn.clicked.connect(self._pick_bg)
        layout.addRow("Background:", self._bg_btn)

        self.fmt_combo = QComboBox()
        self.fmt_combo.addItems(self._FORMATS)
        cur = self._config.get('export_format', 'svg').upper()
        self.fmt_combo.setCurrentText(cur if cur in self._FORMATS else 'SVG')
        layout.addRow("Format:", self.fmt_combo)

        self.dpi_spin = QSpinBox()
        self.dpi_spin.setRange(72, 1200)
        self.dpi_spin.setSuffix(" dpi")
        self.dpi_spin.setValue(self._config.get('export_dpi', 300))
        layout.addRow("DPI:", self.dpi_spin)

        self.custom_size_cb = QCheckBox("Custom Figure Size")
        self.custom_size_cb.setChecked(self._config.get('use_custom_figsize', False))
        layout.addRow("", self.custom_size_cb)

        size_row = QHBoxLayout()
        self.width_spin = _QDbl()
        self.width_spin.setRange(2.0, 40.0)
        self.width_spin.setSingleStep(0.5)
        self.width_spin.setDecimals(1)
        self.width_spin.setSuffix(" in")
        self.width_spin.setValue(self._config.get('figsize_w', 12.0))
        self.height_spin = _QDbl()
        self.height_spin.setRange(2.0, 30.0)
        self.height_spin.setSingleStep(0.5)
        self.height_spin.setDecimals(1)
        self.height_spin.setSuffix(" in")
        self.height_spin.setValue(self._config.get('figsize_h', 8.0))
        size_row.addWidget(QLabel("W:"))
        size_row.addWidget(self.width_spin)
        size_row.addWidget(QLabel("H:"))
        size_row.addWidget(self.height_spin)
        w = QWidget(); w.setLayout(size_row)
        layout.addRow("Figure Size:", w)

        return group

    def _pick_bg(self):
        new_hex = pick_color_hex(
            self._bg_color if self._bg_color else '#FFFFFF',
            owner=self._bg_btn,
            title="Select background colour",
        )
        if new_hex is not None:
            self._bg_color = new_hex
            self._bg_btn.setStyleSheet(
                f'QPushButton {{ background-color:{self._bg_color}; '
                f'border:1px solid #666; border-radius:2px; }}')

    def collect(self) -> dict:
        return {
            'bg_color':           self._bg_color,
            'export_format':      self.fmt_combo.currentText().lower(),
            'export_dpi':         self.dpi_spin.value(),
            'use_custom_figsize': self.custom_size_cb.isChecked(),
            'figsize_w':          self.width_spin.value(),
            'figsize_h':          self.height_spin.value(),
        }


def build_axis_labels(config: dict, mode: str = 'simple') -> tuple[str, str]:
    """
    Build x/y axis label strings from config.

    Returns:
        (x_label, y_label)
    Args:
        config (dict): Configuration dictionary.
        mode (str): Operating mode string.
    """
    dt = config.get('data_type_display', 'Counts')
    log_x = config.get('log_x', False)
    log_y = config.get('log_y', False)

    if mode == 'simple' or config.get('mode') == 'Simple Element Correlation':
        xn = config.get('x_element', 'X')
        yn = config.get('y_element', 'Y')
    else:
        xn = config.get('x_label', config.get('x_equation', 'X'))
        yn = config.get('y_label', config.get('y_equation', 'Y'))

    xl = f"log₁₀({xn}) ({dt})" if log_x else f"{xn} ({dt})"
    yl = f"log₁₀({yn}) ({dt})" if log_y else f"{yn} ({dt})"
    return xl, yl


import pyqtgraph as pg
from PySide6.QtCore import Qt as _Qt
from PySide6.QtGui import QColor as _QColor

SHADE_TYPES = [
    'None',
    'Mean +/- 1 SD',
    'Mean +/- 2 SD',
    'Median +/- IQR  (Q1-Q3)',
    'P5 - P95',
    'P1 - P99',
]

_QT_LINE = {
    'solid': _Qt.SolidLine,
    'dash':  _Qt.DashLine,
    'dot':   _Qt.DotLine,
}


def filter_outliers_percentile(values: np.ndarray, pct: float = 99.0) -> np.ndarray:
    """Remove values outside [100-pct, pct] percentile range.

    Args:
        values: 1-D array of numeric values.
        pct:    Upper keep-percentile (e.g. 99 keeps the central 98%).

    Returns:
        Filtered array (may be shorter than input).
    """
    if len(values) < 4:
        return values
    lo, hi = np.percentile(values, [100.0 - pct, pct])
    return values[(values >= lo) & (values <= hi)]


def apply_outlier_filter(values: np.ndarray, cfg: dict) -> np.ndarray:
    """Apply percentile outlier filter when cfg['filter_outliers'] is True.
    Args:
        values (np.ndarray): Array or sequence of values.
        cfg (dict): The cfg.
    """
    if not cfg.get('filter_outliers', False):
        return values
    pct = float(cfg.get('outlier_percentile', 99.0))
    return filter_outliers_percentile(values, pct)


def _apply_box(plot_item, cfg: dict):
    """Show or hide the top + right axes (figure box frame).

    Broken (cut) Y-axis panels flagged with ``_itk_hide_top_axis`` never
    show the top border, which would otherwise draw a solid line straight
    across the cut seam between stacked panels.
    """
    for side in ('bottom', 'left'):
        tidy_log_ticks(plot_item.getAxis(side))
    frame_axis_color(plot_item, cfg)
    show = cfg.get('show_box', True)
    show_top = show and not getattr(plot_item, '_itk_hide_top_axis', False)
    plot_item.showAxis('top', show_top)
    plot_item.showAxis('right', show)
    if show_top:
        plot_item.getAxis('top').setStyle(showValues=False)
        mirror_axis(plot_item, 'top', 'bottom')
    if show:
        plot_item.getAxis('right').setStyle(showValues=False)
        mirror_axis(plot_item, 'right', 'left')


def frame_axis_color(plot_item, cfg: dict | None = None) -> None:
    """Draw all four axes of a figure, ticks included, in the text colour.

    Without this the bottom and left axes take the font colour (black by
    default) while the top and right sides of the box keep the theme's
    slate foreground, so the frame has two colours.
    """
    color = QColor(get_font_config(cfg).get('color') or '#000000')
    for side in ('bottom', 'left', 'top', 'right'):
        try:
            axis = plot_item.getAxis(side)
        except Exception:
            continue
        axis.setPen(pg.mkPen(color, width=1))
        axis.setTextPen(color)
        if side in ('bottom', 'left'):
            axis.setStyle(tickLength=tick_length(cfg))
        axis.picture = None
        axis.update()


def tick_length(cfg: dict | None) -> int:
    """Tick length for the figure's axes: outside by default, inside with ``ticks_inside``.

    PyQtGraph points positive lengths toward the tick labels (outside the
    plot) and negative ones away from them (into the plot).
    """
    return -10 if (cfg or {}).get('ticks_inside', False) else 10


def tidy_log_ticks(axis) -> None:
    """Label only readable ticks when *axis* is in log mode.

    Decades are labelled (``10²``), plus 2 and 5 when less than two decades
    are visible; the other minor ticks keep their marks without a label, so
    labels no longer run into each other. Linear axes are not affected.
    """
    if getattr(axis, '_itk_tidy_log', False):
        return

    def tick_strings(values, scale, spacing, axis=axis):
        labels = pg.AxisItem.logTickStrings(axis, values, scale, spacing)
        span = abs(float(axis.range[1]) - float(axis.range[0]))
        keep = (1,) if span > 2.0 else (1, 2, 5)
        out = []
        for v, text in zip(values, labels):
            mant = 10.0 ** (float(v) - np.floor(float(v) + 1e-9))
            near = int(round(mant))
            out.append(text if near in keep and abs(mant - near) < 1e-3 else '')
        return out

    axis.logTickStrings = tick_strings
    axis._itk_tidy_log = True


def mirror_axis(plot_item, mirror: str, source: str) -> None:
    """Make a frame axis carry the same ticks as the axis opposite it.

    The top and right axes of the figure box are separate axes. On their
    own they place linear ticks, so they ignore a log axis, custom tick
    labels or the scientific y axis of the source side. Here the mirror
    takes its tick positions, log mode, tick spacing and tick length from
    the source axis every time it is drawn, so the box always matches the
    bottom and left axes. Labels stay hidden.

    Args:
        plot_item: Target ``pg.PlotItem``.
        mirror: ``'top'`` or ``'right'``.
        source: ``'bottom'`` or ``'left'``.
    """
    try:
        m = plot_item.getAxis(mirror)
        src = plot_item.getAxis(source)
    except Exception:
        return
    m._itk_mirror_source = src
    if getattr(m, '_itk_mirrored', False):
        m.picture = None
        m.update()
        return
    original = m.generateDrawSpecs

    def generate(p, m=m, original=original):
        src = m._itk_mirror_source
        m.logMode = getattr(src, 'logMode', False)
        m._tickLevels = getattr(src, '_tickLevels', None)
        m._tickSpacing = getattr(src, '_tickSpacing', None)
        m._tickPen = getattr(src, '_tickPen', None)
        if getattr(src, '_pen', None) is not None:
            m._pen = src._pen
        for key in ('tickLength', 'tickAlpha'):
            if key in src.style:
                m.style[key] = src.style[key]
        return original(p)

    m.tickValues = lambda minVal, maxVal, size, m=m: m._itk_mirror_source.tickValues(
        minVal, maxVal, size)
    m.generateDrawSpecs = generate
    m._itk_mirrored = True
    if not getattr(src, '_itk_mirror_hooked', False):
        src_update = src.update

        def update_both(*args, src=src, src_update=src_update):
            for other in getattr(src, '_itk_mirrors', ()):
                other.picture = None
                other.update()
            return src_update(*args)

        src._itk_mirrors = []
        src.update = update_both
        src._itk_mirror_hooked = True
    if m not in src._itk_mirrors:
        src._itk_mirrors.append(m)

    def refresh(*_args, m=m):
        m.picture = None
        m.update()

    try:
        plot_item.getViewBox().sigRangeChanged.connect(refresh)
    except Exception:
        pass
    refresh()


def _add_shaded_region_hist(plot_item, values: np.ndarray, cfg: dict):
    """Vertical shaded statistical band for histogram-type plots.

    ``values`` must be in plot-space already (log10 if log_x is on).
    Applies to every subplot since it is called per-panel.
    Args:
        plot_item (Any): The plot item.
        values (np.ndarray): Array or sequence of values.
        cfg (dict): The cfg.
    """
    shade_type = cfg.get('shade_type', 'None')
    if shade_type == 'None' or len(values) < 3:
        return
    log_x = cfg.get('log_x', True)
    color = cfg.get('shade_color', '#534AB7')
    alpha = int(cfg.get('shade_alpha', 0.18) * 255)
    real_vals = (10 ** values) if log_x else values

    def _to_plot(v):
        v = float(v)
        return float(np.log10(max(v, 1e-12))) if log_x else v

    lo = hi = None
    if shade_type == 'Mean +/- 1 SD':
        mu, sd = float(np.mean(real_vals)), float(np.std(real_vals))
        lo, hi = _to_plot(max(mu - sd, 1e-12 if log_x else mu - sd)), _to_plot(mu + sd)
    elif shade_type == 'Mean +/- 2 SD':
        mu, sd = float(np.mean(real_vals)), float(np.std(real_vals))
        lo, hi = _to_plot(max(mu - 2*sd, 1e-12 if log_x else mu - 2*sd)), _to_plot(mu + 2*sd)
    elif shade_type == 'Median +/- IQR  (Q1-Q3)':
        q1, q3 = np.percentile(real_vals, [25, 75])
        lo, hi = _to_plot(q1), _to_plot(q3)
    elif shade_type == 'P5 - P95':
        p5, p95 = np.percentile(real_vals, [5, 95])
        lo, hi = _to_plot(p5), _to_plot(p95)
    elif shade_type == 'P1 - P99':
        p1, p99 = np.percentile(real_vals, [1, 99])
        lo, hi = _to_plot(p1), _to_plot(p99)

    if lo is None or not np.isfinite(lo) or not np.isfinite(hi):
        return
    qc = _QColor(color); qc.setAlpha(alpha)
    band = pg.LinearRegionItem(
        values=(min(lo, hi), max(lo, hi)),
        orientation='vertical',
        brush=pg.mkBrush(qc),
        pen=pg.mkPen(color, width=0.8, style=_Qt.DashLine),
        movable=False,
    )
    band.setZValue(-10)
    plot_item.addItem(band)


def _add_hband(plot_item, lo: float, hi: float,
               color: str = '#534AB7', alpha: float = 0.18,
               label: str = ''):
    """Horizontal shaded band for scatter / box plots (Y-axis range).
    Args:
        plot_item (Any): The plot item.
        lo (float): The lo.
        hi (float): The hi.
        color (str): Colour value.
        alpha (float): The alpha.
        label (str): Label text.
    """
    qc = _QColor(color); qc.setAlpha(int(alpha * 255))
    band = pg.LinearRegionItem(
        values=(min(lo, hi), max(lo, hi)),
        orientation='horizontal',
        brush=pg.mkBrush(qc),
        pen=pg.mkPen(color, width=0.8, style=_Qt.DashLine),
        movable=False,
    )
    band.setZValue(-10)
    plot_item.addItem(band)


def _add_stat_lines_hist(plot_item, values: np.ndarray, cfg: dict):
    """Vertical stat lines (median / mean / mode) for histogram plots.

    ``values`` must already be in plot-space.
    Colors, styles, widths all read from cfg.
    Args:
        plot_item (Any): The plot item.
        values (np.ndarray): Array or sequence of values.
        cfg (dict): The cfg.
    """
    if len(values) == 0:
        return
    log_x = cfg.get('log_x', True)

    if cfg.get('show_median_line', False):
        med = float(np.median(values))
        med_real = 10**med if log_x else med
        color = cfg.get('median_line_color', '#0F6E56')
        style = _QT_LINE.get(cfg.get('median_line_style', 'dash'), _Qt.DashLine)
        width = int(cfg.get('median_line_width', 2))
        plot_item.addItem(pg.InfiniteLine(
            pos=med, angle=90,
            pen=pg.mkPen(color=color, style=style, width=width),
            label=f'median: {med_real:.3g}',
            labelOpts={'color': color, 'movable': False, 'position': 0.92,
                       'anchors': [(0, 1), (0, 1)]},
        ))

    if cfg.get('show_mean_line', False):
        real_vals = (10**values) if log_x else values
        mu = float(np.mean(real_vals))
        mu_plot = float(np.log10(max(mu, 1e-12))) if log_x else mu
        color = cfg.get('mean_line_color', '#B45309')
        style = _QT_LINE.get(cfg.get('mean_line_style', 'solid'), _Qt.SolidLine)
        width = int(cfg.get('mean_line_width', 2))
        plot_item.addItem(pg.InfiniteLine(
            pos=mu_plot, angle=90,
            pen=pg.mkPen(color=color, style=style, width=width),
            label=f'mean: {mu:.3g}',
            labelOpts={'color': color, 'movable': False, 'position': 0.80,
                       'anchors': [(0, 1), (0, 1)]},
        ))

    if cfg.get('show_mode_marker', False) and len(values) > 3:
        try:
            bins = max(10, int(cfg.get('bins', 50)))
            counts, edges = np.histogram(values, bins=bins)
            peak_idx = int(np.argmax(counts))
            peak_x = float((edges[peak_idx] + edges[peak_idx + 1]) / 2)
            peak_real = 10**peak_x if log_x else peak_x
            color = cfg.get('mode_line_color', '#7C3AED')
            style = _QT_LINE.get(cfg.get('mode_line_style', 'dot'), _Qt.DotLine)
            width = int(cfg.get('mode_line_width', 2))
            plot_item.addItem(pg.InfiniteLine(
                pos=peak_x, angle=90,
                pen=pg.mkPen(color=color, style=style, width=width),
                label=f'mode: {peak_real:.3g}',
                labelOpts={'color': color, 'movable': False, 'position': 0.68,
                           'anchors': [(0, 1), (0, 1)]},
            ))
        except Exception as e:
            _itk_log.exception("Handled exception in _add_stat_lines_hist")
            _itk_log.error(f'[mode marker] {e}')


def _add_det_limit_v(plot_item, cfg: dict):
    """Vertical detection limit line (for histogram / molar ratio plots)."""
    if not cfg.get('show_det_limit', False):
        return
    val = float(app_units.setting_for(cfg.get('det_limit_value', 1.0),
                                      cfg.get('data_type_display', 'Counts')))
    log_x = cfg.get('log_x', False)
    pos = float(np.log10(max(val, 1e-12))) if log_x else val
    color = cfg.get('det_limit_color', '#DC2626')
    style = _QT_LINE.get(cfg.get('det_limit_style', 'dash'), _Qt.DashLine)
    width = int(cfg.get('det_limit_width', 2))
    label = cfg.get('det_limit_label', '').strip() or f'DL: {val:g}'
    plot_item.addItem(pg.InfiniteLine(
        pos=pos, angle=90,
        pen=pg.mkPen(color=color, style=style, width=width),
        label=label,
        labelOpts={'color': color, 'movable': False, 'position': 0.45,
                   'anchors': [(0, 1), (0, 1)]},
    ))


def _add_det_limit_h(plot_item, cfg: dict):
    """Horizontal detection limit line (for box plot / scatter plots)."""
    if not cfg.get('show_det_limit', False):
        return
    val = float(app_units.setting_for(cfg.get('det_limit_value', 1.0),
                                      cfg.get('data_type_display', 'Counts')))
    color = cfg.get('det_limit_color', '#DC2626')
    style = _QT_LINE.get(cfg.get('det_limit_style', 'dash'), _Qt.DashLine)
    width = int(cfg.get('det_limit_width', 2))
    label = cfg.get('det_limit_label', '').strip() or f'DL: {val:g}'
    plot_item.addItem(pg.InfiniteLine(
        pos=val, angle=0,
        pen=pg.mkPen(color=color, style=style, width=width),
        label=label,
        labelOpts={'color': color, 'movable': False, 'position': 0.98,
                   'anchors': [(1, 1), (1, 1)]},
    ))


def _add_ref_line_vertical(plot_item, cfg: dict,
                           num_label: str = 'X', den_label: str = 'Y'):
    """Customisable vertical reference line (e.g. ratio = 1).

    Reads: show_ref_line, ref_line_value, ref_line_label,
           ref_line_color, ref_line_style, ref_line_width, log_x.
    """
    if not cfg.get('show_ref_line', False):
        return
    val = float(cfg.get('ref_line_value', 1.0))
    if val <= 0:
        return
    log_x = cfg.get('log_x', True)
    pos = float(np.log10(val)) if log_x else val
    color = cfg.get('ref_line_color', '#A32D2D')
    style = _QT_LINE.get(cfg.get('ref_line_style', 'dash'), _Qt.DashLine)
    width = int(cfg.get('ref_line_width', 2))
    custom_lbl = cfg.get('ref_line_label', '').strip()
    label = custom_lbl if custom_lbl else f'{num_label}:{den_label} = {val:g}'
    line = pg.InfiniteLine(
        pos=pos, angle=90,
        pen=pg.mkPen(color=color, style=style, width=width),
        label=label,
        labelOpts={'color': color, 'movable': False, 'position': 0.55,
                   'anchors': [(0, 1), (0, 1)]},
    )
    line.setZValue(5)
    plot_item.addItem(line)


def build_quick_toggles_menu(parent_menu, cfg: dict,
                              display_toggles: list,
                              stat_toggles: list | None = None,
                              shade_types: list | None = None):
    """Build the uniform Quick Toggles submenu.

    Args:
        parent_menu:     The QMenu to add the Quick Toggles submenu to.
        cfg:             Current node config dict.
        display_toggles: list of (cfg_key, label, default) for top section.
        stat_toggles:    list of (cfg_key, label) for stat lines section.
        shade_types:     list of shade type strings; if given, adds shade submenu.

    Returns:
        The QMenu for Quick Toggles (so caller can connect signals).
    """
    tm = parent_menu.addMenu('Quick Toggles')

    def _add(menu, label, key, default=False):
        a = menu.addAction(label)
        a.setCheckable(True)
        a.setChecked(cfg.get(key, default))
        return a

    for key, label, *rest in display_toggles:
        default = rest[0] if rest else False
        _add(tm, label, key, default)

    if stat_toggles:
        tm.addSeparator()
        sep = tm.addAction('-- Stat Lines --')
        sep.setEnabled(False)
        for key, label in stat_toggles:
            _add(tm, label, key)

    if shade_types:
        tm.addSeparator()
        sep2 = tm.addAction('-- Shaded Region --')
        sep2.setEnabled(False)
        shm = tm.addMenu('Shade Type')
        for st in shade_types:
            a = shm.addAction(st)
            a.setCheckable(True)
            a.setChecked(cfg.get('shade_type', 'None') == st)

    return tm

def equalize_panels(plot_widget, min_size: int = 80, fit_y: bool = False) -> None:
    """Give every plot panel of a grid the same data-area width and height.

    A ``GraphicsLayoutWidget`` shares its space out from each panel's own
    preferred size, and the first panel of a row carries the Y-axis tick
    values while the others hide them, so panels drawn side by side come out
    with different data areas. This sets equal stretch on every row and
    column that holds a plot, the same preferred and minimum size on every
    plot, and the widest left-axis width and tallest bottom-axis height on
    all of them, so the data areas match. It runs now and again once the
    event loop has drawn the tick labels, when their final widths are known.
    Colour bars and other items in the layout are left as they are.

    Panels whose Y axes are linked share whichever range was set last, which
    is the last panel's own data, so the others can be cut off. With *fit_y*,
    linked panels are given one range covering the data of all of them.

    Args:
        plot_widget: The ``pg.GraphicsLayoutWidget`` holding the panels.
        min_size: Smallest width and height, in pixels, a panel may shrink to.
        fit_y: Fit the linked Y range to every linked panel; pass the node's
            automatic Y range setting so a range typed by the user is kept.
    """
    from PySide6.QtCore import QTimer

    def apply():
        try:
            ci = plot_widget.ci
            layout = ci.layout
        except RuntimeError:
            return
        plots = [(item, cells) for item, cells in ci.items.items() if isinstance(item, pg.PlotItem)]
        if len(plots) < 2:
            return
        rows = sorted({r for _item, cells in plots for r, _c in cells})
        cols = sorted({c for _item, cells in plots for _r, c in cells})
        for c in cols:
            layout.setColumnStretchFactor(c, 1)
        for r in rows:
            layout.setRowStretchFactor(r, 1)
        left = [item.getAxis('left') for item, _cells in plots if item.getAxis('left').isVisible()]
        bottom = [item.getAxis('bottom') for item, _cells in plots
                  if item.getAxis('bottom').isVisible()]
        if left:
            width = max(axis.width() for axis in left)
            for axis in left:
                axis.setWidth(width)
        if bottom:
            height = max(axis.height() for axis in bottom)
            for axis in bottom:
                axis.setHeight(height)
        for item, _cells in plots:
            item.setPreferredWidth(min_size)
            item.setMinimumWidth(min_size)
            item.setPreferredHeight(min_size)
            item.setMinimumHeight(min_size)
        layout.invalidate()
        if fit_y:
            _fit_linked_y([item for item, _cells in plots])

    apply()
    QTimer.singleShot(0, apply)


def _fit_linked_y(plots) -> None:
    """Give Y-linked panels one range that covers the data of every one of them."""
    views = [p.getViewBox() for p in plots]
    linked = [v for v in views
              if v.linkedView(pg.ViewBox.YAxis) is not None
              or any(o.linkedView(pg.ViewBox.YAxis) is v for o in views)]
    if len(linked) < 2:
        return
    lows, highs = [], []
    for v in linked:
        bounds = v.childrenBounds()[1]
        if bounds is None:
            continue
        lo, hi = bounds
        if np.isfinite(lo) and np.isfinite(hi):
            lows.append(lo)
            highs.append(hi)
    if not lows:
        return
    lo, hi = min(lows), max(highs)
    if hi <= lo:
        return
    for v in linked:
        v.setYRange(lo, hi, padding=0.05)
