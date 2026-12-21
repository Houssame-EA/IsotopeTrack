from PySide6.QtWidgets import (
    QDialog, QMenu, QVBoxLayout, QHBoxLayout, QWidget,
    QPushButton, QGraphicsView, QGraphicsScene,
    QGraphicsItem, QGraphicsObject, QLabel, QCheckBox,
    QFrame, QScrollArea, QSplitter, QGraphicsWidget,
    QGraphicsEllipseItem, QApplication, QDialogButtonBox, QLineEdit, QToolTip,
    QSizePolicy, QMessageBox
)
from PySide6.QtCore import (
    Qt, Signal, QPointF, QRectF, QMimeData, QPoint, QObject, QEvent, QRect,
    QTimer, QSize, QThread,
    QPropertyAnimation, QParallelAnimationGroup, QSequentialAnimationGroup,
    QPauseAnimation, QEasingCurve, QVariantAnimation,
)
from PySide6.QtGui import (
    QPainter, QPen, QBrush, QColor, QDrag, QPixmap, QPainterPath, QCursor,
    QLinearGradient, QFont, QPainterPathStroker, QFontMetrics,
    QShortcut, QKeySequence, QIcon, QTransform, QCursor, QWheelEvent
)
import gc
import math
import weakref
import numpy as np
from collections import Counter, deque
from contextlib import contextmanager
from pathlib import Path

from core.model import particles_revision
from results.results_pie_charts import (
    PieChartDisplayDialog, PieChartPlotNode,
    ElementCompositionDisplayDialog, ElementCompositionPlotNode,
)
from results.insights.panel import (      
    integrate_insights_panel,
    make_insights_toggle_button,
)

from results.results_heatmap import HeatmapDisplayDialog, HeatmapPlotNode
from results.results_bar_charts import (
    ElementBarChartDisplayDialog, ElementBarChartPlotNode,
    HistogramPlotNode, HistogramDisplayDialog,
)
from results.results_correlation import CorrelationPlotDisplayDialog, CorrelationPlotNode
from results.results_isotope import IsotopicRatioDisplayDialog, IsotopicRatioPlotNode
from results.cluster.dialog import ClusteringDisplayDialog, ClusteringPlotNode
from results.results_triangle import TriangleDisplayDialog, TrianglePlotNode
from results.ai.node import AIAssistantNode
from results.results_box_plot import BoxPlotDisplayDialog, BoxPlotNode
from results.results_molar_ratio import MolarRatioDisplayDialog, MolarRatioPlotNode
from results.results_single_multiple import (
    SingleMultipleElementDisplayDialog, SingleMultipleElementPlotNode,
)
from results.results_matrix import (
    CorrelationMatrixDisplayDialog, CorrelationMatrixNode,
)
from results.results_concentration import (
    ConcentrationDisplayDialog, ConcentrationComparisonNode,
)
from results.results_network import (
    NetworkDisplayDialog, NetworkDiagramNode)
from results.figure_builder import FigureBuilderDialog, FigureBuilderNode
from results.results_periodic import IsotopeChipSelector
from tools.particle_filter import (
    ParticleFilterNode, build_particle_filter_node_item)
from tools.particle_classifier_node import (
    ParticleClassifierNode, build_particle_classifier_node_item,
    is_allowed_upstream, is_allowed_downstream, EXCLUDED_DOWNSTREAM_TYPES,
    WIP_EXCLUDED_DOWNSTREAM_TYPES, maybe_show_classifier_onboarding)

import qtawesome as qta

from tools.theme import theme as _app_theme
from tools import window_glass
from widget import canvas_layout as _layout
from utils.unit import units
from results.shared_plot_utils import release_window
import logging
from collections.abc import Mapping
_itk_log = logging.getLogger("IsotopeTrack.widget.canvas_widgets")

# ── user-action logging ──────────────────────────────────────────────────────
def _ual():
    """Return the UserActionLogger, or None if logging isn't ready."""
    try:
        from tools.logging_utils import logging_manager
        return logging_manager.get_user_action_logger()
    except Exception:
        _itk_log.exception("Handled exception in _ual")
        return None

def _node_available_samples(parent_window, wf):
    """Samples a sample node can choose from: its batch input's, else the main window's.

    Args:
        parent_window: The main window.
        wf: The sample node.

    Returns:
        set | None: Sample names, or None when they cannot be told.
    """
    if getattr(wf, 'batch_samples', None):
        return set(wf.batch_samples)
    if getattr(wf, 'batch_particle_data', None) is not None:
        return None
    mapping = getattr(parent_window, 'sample_to_folder_map', None)
    if mapping is None:
        return None
    return set(mapping.keys())


def _collect_main_windows():
    """
    Return every visible MainWindow in this process.

    Uses ``QApplication.topLevelWidgets`` so that windows opened via the
    Windows taskbar (which bypass the ``app.main_windows`` list) are also
    included.  Identifies MainWindow instances by the presence of
    ``window_number`` to avoid a circular import with mainwindow.py.

    Args:
        None

    Returns:
        list: Visible top-level widgets that are MainWindow instances,
            sorted by ``window_number``.
    """
    windows = [
        w for w in QApplication.topLevelWidgets()
        if hasattr(w, 'window_number') and w.isVisible()
    ]
    windows.sort(key=lambda w: getattr(w, 'window_number', 0))
    return windows


def _sample_concentration_meta(window, sample_name):
    """
    Build the per sample concentration metadata for a source window.

    Args:
        window (Any): The owning main window exposing the concentration helpers.
        sample_name (str): Sample identifier within that window.

    Returns:
        dict: Mapping with volume_ml, dilution_factor and te_available keys.
    """
    if window is None or not hasattr(window, 'effective_volume_ml'):
        return {'volume_ml': 0.0, 'dilution_factor': 1.0, 'te_available': False}
    try:
        return {
            'volume_ml': window.effective_volume_ml(sample_name),
            'dilution_factor': window.get_sample_dilution(sample_name),
            'te_available': window.has_transport_rate(),
        }
    except Exception:
        _itk_log.exception("Handled exception in _sample_concentration_meta")
        return {'volume_ml': 0.0, 'dilution_factor': 1.0, 'te_available': False}


def _combine_concentration_meta(metas, dilution_resolution=None):
    """
    Combine per member concentration metadata into a single entry.

    Volumes add together, transport availability requires every member to
    provide it. The dilution factor is taken from the first member UNLESS
    ``dilution_resolution`` is given (see
    ``tools.particle_filter.resolve_dilution_conflict``), in which case that
    already-made decision is used instead -- this function never itself
    detects a mismatch or prompts; that must already have happened once at
    Accept/OK time, with the result passed in here on every recompute. If
    the resolution no longer matches an actual conflict among the CURRENT
    members (e.g. the user fixed a dilution factor elsewhere since), it's
    treated as stale and ignored in favor of normal first-member behavior.

    Args:
        metas (list): List of per member metadata dicts.
        dilution_resolution (dict | None): A resolution dict from
            resolve_dilution_conflict, or None when no mismatch resolution
            applies.

    Returns:
        dict: Combined metadata with volume_ml, dilution_factor and
            te_available (plus dilution_mismatch/_choice/_source_label/
            _conflict_values when a resolution actually applies).
    """
    from tools.particle_filter import dilution_factors_conflict
    metas = [m for m in metas if m]
    if not metas:
        return {'volume_ml': 0.0, 'dilution_factor': 1.0, 'te_available': False}
    if dilution_resolution is not None:
        members = [(str(i), m) for i, m in enumerate(metas)]
        if not dilution_factors_conflict(members):
            dilution_resolution = None
    dilution_factor = (dilution_resolution['dilution_factor']
                       if dilution_resolution is not None
                       else metas[0].get('dilution_factor', 1.0))
    result = {
        'volume_ml': sum(m.get('volume_ml', 0.0) for m in metas),
        'dilution_factor': dilution_factor,
        'te_available': all(m.get('te_available', False) for m in metas),
    }
    if dilution_resolution is not None:
        result['dilution_mismatch'] = True
        result['dilution_choice'] = dilution_resolution['choice']
        result['dilution_source_label'] = dilution_resolution['source_label']
        result['dilution_conflict_values'] = \
            dilution_resolution['conflict_values']
    return result


class DS:

    BG_PRIMARY    = "#0F172A"
    BG_SECONDARY  = "#1E293B"
    BG_SURFACE    = "#1E293B"
    BG_ELEVATED   = "#334155"
    BG_INPUT      = "#0F172A"

    TEXT_PRIMARY   = "#F1F5F9"
    TEXT_SECONDARY = "#94A3B8"
    TEXT_MUTED     = "#64748B"
    TEXT_ON_ACCENT = "#FFFFFF"

    ACCENT         = "#3B82F6"
    ACCENT_HOVER   = "#60A5FA"
    ACCENT_ACTIVE  = "#2563EB"
    ACCENT_LIGHT   = "#1E3A5F"

    SUCCESS  = "#22C55E"
    SUCCESS_BG = "#052E16"
    WARNING  = "#F59E0B"
    WARNING_BG = "#422006"
    ERROR    = "#EF4444"
    ERROR_BG = "#450A0A"

    PURPLE   = "#A855F7"
    PINK     = "#EC4899"
    TEAL     = "#14B8A6"
    ORANGE   = "#F97316"
    INDIGO   = "#6366F1"
    CYAN     = "#06B6D4"

    BORDER         = "#334155"
    BORDER_SUBTLE  = "#1E293B"
    BORDER_FOCUS   = "#3B82F6"

    HDR_DATA     = ("#6366F1", "#4F46E5")
    HDR_VIZ      = ("#8B5CF6", "#7C3AED")
    HDR_AI       = ("#EC4899", "#DB2777")
    HDR_BATCH    = ("#14B8A6", "#0D9488")

    ICON_DIAMETER   = 75         
    NODE_W          = 130
    NODE_H          = 105
    NODE_RADIUS     = 12
    NODE_HEADER_H   = 36
    ANCHOR_R        = 8
    PORT_R          = 5
    PORT_NEAR_R     = 30
    PORT_NEAR_SCALE = 1.9
    GRID_SIZE       = 24
    GRID_DOT_ALPHA  = 35

    FONT_FAMILY   = "Segoe UI"
    FONT_TITLE    = 12
    FONT_BODY     = 11
    FONT_SMALL    = 10
    FONT_TINY     = 9

    SHADOW_BLUR   = 20
    SHADOW_OFFSET = 4
    SHADOW_COLOR  = QColor(0, 0, 0, 90)

    ANIM_FAST = 120
    ANIM_NORMAL = 200
    ANIM_SLOW = 350

    @staticmethod
    def font(size=None, bold=False):
        f = QFont(DS.FONT_FAMILY, size or DS.FONT_BODY)
        if bold:
            f.setWeight(QFont.Weight.DemiBold)
        return f

    @staticmethod
    def pen(color, width=1.0):
        return QPen(QColor(color), width)

    @staticmethod
    def brush(color):
        return QBrush(QColor(color))

class WorkflowLink(QObject):
    state_changed = Signal(int)

    def __init__(self, source_node, source_channel, sink_node, sink_channel):
        super().__init__()
        self.source_node = source_node
        self.source_channel = source_channel
        self.sink_node = sink_node
        self.sink_channel = sink_channel
        self.enabled = True

    def get_data(self):
        if hasattr(self.source_node, 'get_output_data'):
            return self.source_node.get_output_data()
        return None


class WorkflowNode(QObject):
    position_changed = Signal(QPointF)
    configuration_changed = Signal()

    def __init__(self, title, node_type):
        super().__init__()
        self.title = title
        self.node_type = node_type
        self.position = QPointF(0, 0)
        self._has_input = False
        self._has_output = False
        self.input_channels = []
        self.output_channels = []
        # Legacy per-node opt-out for the "applying this may change
        # downstream plots" reminder. The live opt-out is application-wide
        # (tools/render_settings.py); this is still honoured if set, and
        # kept so older callers and saved state stay valid.
        self.suppress_stale_warning = False
        # Declares whether more than one link may target this node's input
        # at once. Most node types read a single overwritable input_data
        # slot (a second incoming link would just silently lose), so this
        # defaults False; only node types that actually walk the scene
        # graph for every incoming link (e.g. ParticleFilterNode, which
        # sets this True) should opt in. Read via getattr(node,
        # 'supports_multi_input', False) — see Manage Connections /
        # scene.add_link.
        self.supports_multi_input = False

    def set_position(self, pos):
        if self.position != pos:
            self.position = pos
            self.position_changed.emit(pos)

    def configure(self, parent_window):
        """
        Args:
            parent_window (Any): The parent window.
        """


def _warn_before_apply_changes(parent, node):
    """Remind the user that applying this node's configuration now may
    change whatever it feeds downstream, before actually committing it.

    Shared across every sample-selector-family node (Single Sample,
    Multi-Sample, Batch Windows) and any future node type — call this from
    a node's ``configure()`` right after its dialog returns
    ``QDialog.Accepted`` and before writing the new selection back onto the
    node. Mirrors the Particle Filter node's own reminder
    (``tools/particle_filter.py``'s ``ParticleFilterDialog._try_accept``)
    including its "don't show this again" opt-out — kept as a single
    shared implementation here rather than copy-pasted per node type so a
    future node only needs one call to get the same behavior.

    The opt-out is application-wide and permanent, stored outside both
    implementations in :mod:`tools.render_settings`: ticking "Don't show
    this again" on any one node silences the reminder for every node of
    every type, including the Particle Filter's own copy of it, and the
    choice survives a restart. ``node.suppress_stale_warning`` is still
    read first as a per-node override for anything that sets it directly.

    Args:
        parent (QWidget): Parent for the message box (typically the
            just-accepted configuration dialog, or the canvas window).
        node (WorkflowNode): The node about to have its configuration
            committed; read for a per-node ``suppress_stale_warning``
            override.

    Returns:
        bool: True if the caller should proceed and commit the new
            configuration; False if the user chose "Go back" (the caller
            should leave the node's prior configuration untouched).
    """
    from tools.render_settings import (stale_warning_suppressed,
                                       set_stale_warning_suppressed)
    if getattr(node, 'suppress_stale_warning', False):
        return True
    if stale_warning_suppressed():
        return True
    from PySide6.QtWidgets import QMessageBox, QCheckBox
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Warning)
    box.setWindowTitle("Downstream plots may change")
    box.setText(
        "This node feeds other sample selectors, filters, and plot/results "
        "nodes downstream. Applying now will pass through today's "
        "settings, so any open plot window fed by this node will update "
        "to match.\n\nIf you want to keep a plot's current view, save it "
        "first, then come back and apply this change.")
    dont_show = QCheckBox("Don't show this again (any node)")
    box.setCheckBox(dont_show)
    proceed = box.addButton("Proceed anyway", QMessageBox.AcceptRole)
    box.addButton("Go back", QMessageBox.RejectRole)
    box.setDefaultButton(proceed)
    box.exec()
    release_window(box)
    if dont_show.isChecked():
        set_stale_warning_suppressed(True)
    return box.clickedButton() is proceed


class AnchorPointSignals(QObject):
    position_changed = Signal(QPointF)


class AnchorPoint(QGraphicsEllipseItem):

    def __init__(self, parent, channel_name, is_input=True):
        super().__init__(parent)
        self.channel_name = channel_name
        self.is_input = is_input
        self.radius = DS.ANCHOR_R

        self.signals = AnchorPointSignals()
        self.position_changed = self.signals.position_changed

        r = self.radius
        self.setRect(QRectF(-r, -r, r * 2, r * 2))

        self._state = 'none'
        self.setPen(QPen(Qt.NoPen))
        self.setBrush(Qt.NoBrush)

        self.setAcceptHoverEvents(True)
        self.setFlag(QGraphicsItem.ItemSendsScenePositionChanges, True)
        self.setZValue(10)
        self.setCursor(QCursor(Qt.CrossCursor))

    def _apply_style(self, hover=False):
        self._state = 'hover' if hover else 'none'
        self.update()

    def set_near(self, on):
        """Grow the port while the pointer is close to it, so it is easy to grab.

        Ignored while a connection is being dragged, when the drop-target
        states take over.

        Args:
            on (bool): Whether the pointer is within ``DS.PORT_NEAR_R``.
        """
        if self._state in ('candidate', 'snap'):
            return
        self._state = 'near' if on else 'none'
        self.setScale(DS.PORT_NEAR_SCALE if on else 1.0)
        self.update()

    def paint(self, painter, option, widget=None):
        """Draw the port as a small grey dot: hollow for an input, filled for an output.

        Having the pointer close by, or being a valid drop target while a
        connection is dragged, draws it in the accent colour; the port the
        wire will snap to is filled with it.
        """
        p = _app_theme.palette
        ring = QColor(DS.ACCENT) if self._state != 'none' else QColor(p.text_muted)
        if self._state == 'snap' or not self.is_input:
            fill = ring
        else:
            fill = QColor(p.bg_primary)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(ring, 2.0 if self._state != 'none' else 1.5))
        painter.setBrush(fill)
        painter.drawEllipse(QPointF(0, 0), DS.PORT_R, DS.PORT_R)

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemScenePositionHasChanged:
            self.position_changed.emit(value)
        return super().itemChange(change, value)
    
    def shape(self):
        """Creates an invisible, larger hitbox for easier clicking and dragging.

        The hitbox keeps the same size on screen when the port grows, so a
        grown port does not reach further over its node.
        """
        path = QPainterPath()
        hitbox_radius = (self.radius + 12) / max(self.scale(), 1.0)
        path.addEllipse(QRectF(-hitbox_radius, -hitbox_radius, hitbox_radius * 2, hitbox_radius * 2))
        return path

    def hoverEnterEvent(self, event):
        label = "Input (Connect here)" if self.is_input else "Output (Drag to connect to multiple nodes)"
        QToolTip.showText(event.screenPos(), label)
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):
        super().hoverLeaveEvent(event)

    def set_drag_target(self, state):
        """Highlight this input port while a connection is being dragged.

        state: 'none', 'candidate' (a valid drop target), or 'snap' (the wire
        is about to connect here).
        """
        self._state = state if state in ('candidate', 'snap') else 'none'
        self.setScale({'snap': DS.PORT_NEAR_SCALE, 'candidate': 1.4}.get(self._state, 1.0))
        self.update()

class NodeItem(QGraphicsWidget):

    def __init__(self, workflow_node, parent=None):
        super().__init__(parent)
        self.workflow_node = workflow_node
        self.setFlag(QGraphicsItem.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.ItemSendsGeometryChanges, True)

        self.width = DS.NODE_W
        self.height = DS.NODE_H
        self.icon_d = DS.ICON_DIAMETER
        self.setAcceptHoverEvents(True)

        self.is_hovered = False
        self.anchors = {}
        self._icon_cache = {}
        self._create_anchors()

        if hasattr(workflow_node, 'position_changed'):
            workflow_node.position_changed.connect(self.setPos)

        self._attention_anim = None
        self._attention_phase = None

    def needs_attention(self):
        """Whether the node should pulse to ask the user to open it.

        Returns:
            bool: False here; sample nodes override it.
        """
        return False

    def acknowledge_attention(self):
        """Note that the user opened the node, so what it reported is now seen."""

    def refresh_attention(self):
        """Start or stop the pulsing ring to match :meth:`needs_attention`."""
        try:
            on = bool(self.needs_attention())
        except Exception:
            _itk_log.exception("Could not check whether a node needs attention")
            on = False
        if on and self._attention_anim is None:
            anim = QVariantAnimation(self)
            anim.setStartValue(0.0)
            anim.setEndValue(1.0)
            anim.setDuration(1400)
            anim.setLoopCount(-1)
            anim.valueChanged.connect(self._on_attention_step)
            self._attention_anim = anim
            anim.start()
        elif not on and self._attention_anim is not None:
            self._attention_anim.stop()
            self._attention_anim.deleteLater()
            self._attention_anim = None
            self._attention_phase = None
            self.update()

    def _on_attention_step(self, value):
        self._attention_phase = float(value)
        self.update()

    def paint_attention(self, painter, cx, cy, r):
        """Draw the amber ring that grows and fades around the node's circle.

        Args:
            painter (QPainter): Active painter.
            cx (float): Circle centre x.
            cy (float): Circle centre y.
            r (float): Circle radius.
        """
        v = self._attention_phase
        if v is None:
            return
        color = QColor(243, 156, 18, int(230 * math.sin(math.pi * v)))
        painter.setPen(QPen(color, 3.0))
        painter.setBrush(Qt.NoBrush)
        rr = r + 3 + 12 * v
        painter.drawEllipse(QPointF(cx, cy), rr, rr)

    def paint_icon_node(self, painter, grad_colors, icon_name, label_text,
                        badge_text="", badge_color=None):
        """Paint a circular icon node with its label.

        The circle is one flat, slightly muted fill of the node's colour with a
        white icon. Hovering draws a faint ring and selecting a solid one, both
        in the theme's text colour; there is no shadow, shine or glow.

        When ``badge_text`` is given it is drawn as a small rounded pill on the
        upper-right of the circle (used to show how many figures a viz node has
        open).
        """
        painter.setRenderHint(QPainter.Antialiasing)

        d = self.icon_d
        cx = self.width / 2
        cy = d / 2 + 4
        r = d / 2

        self.paint_attention(painter, cx, cy, r)

        fill = QColor(grad_colors[1])
        fill.setHsl(fill.hslHue(), int(fill.hslSaturation() * 0.55), fill.lightness())
        self.link_colour = QColor(fill)
        ring = QColor(_app_theme.palette.text_primary)
        if self.isSelected():
            painter.setPen(QPen(ring, 2.0))
        elif self.is_hovered:
            ring.setAlpha(140)
            painter.setPen(QPen(ring, 1.5))
        else:
            painter.setPen(Qt.NoPen)
        painter.setBrush(fill)
        painter.drawEllipse(QPointF(cx, cy), r, r)

        icon_size = int(d * 0.48)
        cache_key = f"{icon_name}_{icon_size}"
        if cache_key not in self._icon_cache:
            try:
                ico = qta.icon(icon_name, color='white')
                px = ico.pixmap(QSize(icon_size, icon_size))
                self._icon_cache[cache_key] = px
            except Exception:
                _itk_log.exception("Handled exception in paint_icon_node")
                self._icon_cache[cache_key] = None

        px = self._icon_cache.get(cache_key)
        if px and not px.isNull():
            ix = cx - icon_size / 2
            iy = cy - icon_size / 2
            painter.setOpacity(0.95)
            painter.drawPixmap(int(ix), int(iy), px)
            painter.setOpacity(1.0)

        label_y = cy + r + 8
        label_color = _app_theme.palette.text_primary
        painter.setPen(QPen(QColor(label_color)))
        painter.setFont(DS.font(DS.FONT_SMALL, bold=False))
        label_rect = QRectF(0, label_y, self.width, 20)
        painter.drawText(label_rect, Qt.AlignHCenter | Qt.AlignTop, label_text)

        if badge_text:
            bc = QColor(badge_color) if badge_color else QColor(DS.TEXT_MUTED)
            t = str(badge_text)
            f = QFont(DS.FONT_FAMILY)
            f.setPixelSize(11)
            f.setBold(True)
            tw = QFontMetrics(f).horizontalAdvance(t)
            bh = 18
            bw = max(bh, tw + 11)
            bx = cx + r * 0.62
            by = cy - r * 0.62
            rect = QRectF(bx - bw / 2, by - bh / 2, bw, bh)
            painter.setPen(QPen(QColor(_app_theme.palette.bg_primary), 2))
            painter.setBrush(bc)
            painter.drawRoundedRect(rect, bh / 2, bh / 2)
            painter.setPen(QColor("#FFFFFF"))
            painter.setFont(f)
            painter.drawText(rect, Qt.AlignCenter, t)

    def paint_number_badge(self, painter, number):
        """Draw the node's Insights number in a small disc on the upper left of its circle.

        Insights lists its findings by this number, so the user can tell
        which node a result comes from.
        """
        if not number:
            return
        d = self.icon_d
        cx, cy, r = self.width / 2, d / 2 + 4, d / 2
        t = str(number)
        f = QFont(DS.FONT_FAMILY)
        f.setPixelSize(11)
        f.setBold(True)
        size = max(18, QFontMetrics(f).horizontalAdvance(t) + 10)
        rect = QRectF(cx - r * 0.62 - size / 2, cy - r * 0.62 - 9, size, 18)
        painter.setPen(QPen(QColor(_app_theme.palette.bg_primary), 2))
        painter.setBrush(QColor(_app_theme.palette.text_muted))
        painter.drawRoundedRect(rect, 9, 9)
        painter.setPen(QColor("#FFFFFF"))
        painter.setFont(f)
        painter.drawText(rect, Qt.AlignCenter, t)

    def paint(self, painter, option, widget=None):
        self.paint_icon_node(
            painter, DS.HDR_DATA, "fa6s.cube",
            self.workflow_node.title,
        )

    # ── anchors ─────────────────────────────────────────────────────────────
    def _create_anchors(self):
        cy = self.icon_d / 2 + 4
        if hasattr(self.workflow_node, '_has_input') and self.workflow_node._has_input:
            a = AnchorPoint(self, "input", is_input=True)
            a.setPos(self.width / 2 - self.icon_d / 2 - 4, cy)
            self.anchors["input"] = a
        if hasattr(self.workflow_node, '_has_output') and self.workflow_node._has_output:
            a = AnchorPoint(self, "output", is_input=False)
            a.setPos(self.width / 2 + self.icon_d / 2 + 4, cy)
            self.anchors["output"] = a

    def get_anchor(self, channel_name):
        return self.anchors.get(channel_name)

    def boundingRect(self):
        m = 20
        return QRectF(-m, -m, self.width + 2 * m, self.height + 2 * m)

    def shape(self):
        p = QPainterPath()
        cx = self.width / 2
        cy = self.icon_d / 2 + 4
        r = self.icon_d / 2 + 6
        p.addEllipse(QPointF(cx, cy), r, r)
        p.addRect(QRectF(0, cy + self.icon_d / 2, self.width, 24))
        return p

    # ── interaction ─────────────────────────────────────────────────────────
    def hoverEnterEvent(self, event):
        self.is_hovered = True
        self.update()
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):
        self.is_hovered = False
        self.update()
        super().hoverLeaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            if not (event.modifiers() & Qt.ControlModifier):
                if self.scene() and not self.isSelected():
                    self.scene().clearSelection()
            self.setSelected(True)
        elif event.button() == Qt.RightButton:
            self.show_context_menu(event.screenPos())
        super().mousePressEvent(event)

    def show_context_menu(self, global_pos):
        menu = QMenu()
        menu.setStyleSheet(self._ctx_menu_style())
        dup = menu.addAction(qta.icon('fa6s.copy', color=DS.ACCENT), "  Duplicate")
        dup.triggered.connect(self.duplicate_node)
        conn = menu.addAction(qta.icon('fa6s.link', color=DS.ACCENT), "  Manage Connections")
        conn.triggered.connect(self.manage_connections)
        if (self.workflow_node.node_type == "temp_pass_through"
                and self._temp_wired_both_ends()):
            rr = menu.addAction(
                qta.icon('fa6s.arrows-left-right', color=DS.ACCENT),
                "  Remove and Reconnect")
            rr.setToolTip(
                "Deletes this Temp Node and directly reconnects whatever "
                "fed it to everything it fed — only shown when it's wired "
                "on both ends.")
            rr.triggered.connect(self.remove_and_reconnect)
        menu.addSeparator()
        dele = menu.addAction(qta.icon('fa6s.trash-can', color=DS.ERROR), "  Delete")
        dele.triggered.connect(self.delete_node)
        menu.exec(global_pos)

    def _temp_wired_both_ends(self):
        scene = self.scene()
        if not scene:
            return False
        wn = self.workflow_node
        has_up = any(lk.sink_node is wn for lk in scene.workflow_links)
        has_down = any(lk.source_node is wn for lk in scene.workflow_links)
        return has_up and has_down

    def remove_and_reconnect(self):
        if self.scene():
            self.scene().remove_and_reconnect_temp(self)

    def manage_connections(self):
        scene = self.scene()
        if not scene:
            return
        views = scene.views()
        dlg = ManageConnectionsDialog(scene, self.workflow_node,
                                      views[0] if views else None)
        dlg.exec()
        release_window(dlg)

    @staticmethod
    def _ctx_menu_style():
        p = _app_theme.palette
        return f"""
        QMenu {{
            background: {p.bg_secondary};
            border: 1px solid {p.border};
            border-radius: 8px;
            padding: 4px;
            color: {p.text_primary};
            font-family: '{DS.FONT_FAMILY}';
            font-size: 12px;
        }}
        QMenu::item {{
            padding: 8px 24px 8px 12px;
            border-radius: 6px;
        }}
        QMenu::item:selected {{
            background: {p.accent_soft};
            color: {p.text_primary};
        }}
        QMenu::separator {{
            height: 1px;
            background: {p.border};
            margin: 4px 8px;
        }}
        """

    def duplicate_node(self):
        if self.scene():
            self.scene().duplicate_node(self)

    def delete_node(self):
        if self.scene():
            self.scene().delete_node(self)

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionHasChanged:
            if hasattr(self.workflow_node, 'set_position'):
                self.workflow_node.set_position(value)
        elif change == QGraphicsItem.ItemSelectedHasChanged:
            self.update()
        return super().itemChange(change, value)

    def mouseDoubleClickEvent(self, event):
        self.configure_node()
        super().mouseDoubleClickEvent(event)

    def configure_node(self):
        pass

class LinkCurveItem(QGraphicsWidget):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptedMouseButtons(Qt.NoButton)
        self.setAcceptHoverEvents(True)

        self.__curve_path = QPainterPath()
        self.__pen = QPen(QColor(DS.ACCENT), 2.5)
        self.__pen.setCapStyle(Qt.RoundCap)
        self.hover = False

        self._dot_offset = 0.0
        self._anim_timer = QTimer()
        self._anim_timer.timeout.connect(self._advance_dots)
        self._anim_timer.start(30)

    def _advance_dots(self):
        self._dot_offset += 0.008
        if self._dot_offset > 1.0:
            self._dot_offset -= 1.0
        if not self.__curve_path.isEmpty():
            self.update()

    def set_curve_path(self, path):
        if path != self.__curve_path:
            self.prepareGeometryChange()
            self.__curve_path = path
            self.update()

    def set_pen(self, pen):
        if pen != self.__pen:
            self.__pen = pen
            self.update()

    def boundingRect(self):
        if self.__curve_path.isEmpty():
            return QRectF()
        stroke = QPainterPathStroker()
        stroke.setWidth(max(self.__pen.widthF() + 12, 18))
        return stroke.createStroke(self.__curve_path).boundingRect()

    def paint(self, painter, option, widget=None):
        """Draw the link and three small dots that keep moving along it.

        The dots stop when the app is busy, so they double as a sign that
        the interface is still responding.
        """
        if self.__curve_path.isEmpty():
            return
        painter.setRenderHint(QPainter.Antialiasing)
        parent = self.parentItem()
        pen = parent.current_pen() if isinstance(parent, LinkItem) else QPen(self.__pen)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(self.__curve_path)

        dot = QColor(pen.color())
        dot.setAlpha(255)
        painter.setPen(Qt.NoPen)
        painter.setBrush(dot)
        for i in range(3):
            t = (self._dot_offset + i * 0.33) % 1.0
            painter.drawEllipse(self.__curve_path.pointAtPercent(t), 2.2, 2.2)

    def hoverEnterEvent(self, event):
        self.hover = True
        self.update()
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):
        self.hover = False
        self.update()
        super().hoverLeaveEvent(event)


class LinkItem(QGraphicsWidget):
    activated = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptedMouseButtons(Qt.RightButton | Qt.LeftButton)
        self.setAcceptHoverEvents(True)
        self.setZValue(5)
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.ItemIsFocusable, True)

        self.source_anchor = None
        self.sink_anchor = None
        self.workflow_link = None
        self.is_hovered = False
        self.curve_item = LinkCurveItem(self)
        self.__update_curve()

    def set_source_anchor(self, anchor):
        if self.source_anchor:
            try: self.source_anchor.position_changed.disconnect(self.__update_curve)
            except Exception:
                _itk_log.exception("Handled exception in set_source_anchor")
        self.source_anchor = anchor
        if anchor:
            anchor.position_changed.connect(self.__update_curve)
        self.__update_curve()

    def set_sink_anchor(self, anchor):
        if self.sink_anchor:
            try: self.sink_anchor.position_changed.disconnect(self.__update_curve)
            except Exception:
                _itk_log.exception("Handled exception in set_sink_anchor")
        self.sink_anchor = anchor
        if anchor:
            anchor.position_changed.connect(self.__update_curve)
        self.__update_curve()

    def set_workflow_link(self, link):
        self.workflow_link = link

    def __update_curve(self):
        if not self.source_anchor or not self.sink_anchor:
            return
        try:
            src = self.source_anchor.scenePos()
            snk = self.sink_anchor.scenePos()
            pad = 60
            x0 = min(src.x(), snk.x()) - pad
            y0 = min(src.y(), snk.y()) - pad
            x1 = max(src.x(), snk.x()) + pad
            y1 = max(src.y(), snk.y()) + pad
            self.setPos(x0, y0)
            self.resize(x1 - x0, y1 - y0)

            sl = QPointF(src.x() - x0, src.y() - y0)
            el = QPointF(snk.x() - x0, snk.y() - y0)

            dx = abs(el.x() - sl.x())
            offset = max(dx * 0.5, 50)

            path = QPainterPath()
            path.moveTo(sl)
            path.cubicTo(
                QPointF(sl.x() + offset, sl.y()),
                QPointF(el.x() - offset, el.y()),
                el)

            self.curve_item.set_curve_path(path)

            self.curve_item.set_pen(self.current_pen())
        except Exception as e:
            _itk_log.exception("Handled exception in __update_curve")
            _itk_log.error(f"Link update error: {e}")

    def current_pen(self):
        """Pen for the link in its current state.

        A link takes the muted colour of the node it feeds (a little lighter
        on a dark canvas), faint when idle and solid when hovered; a selected
        link is drawn in the accent
        colour. A link not yet attached to a node (one being dragged) is grey.
        """
        node = self.sink_anchor.parentItem() if self.sink_anchor else None
        colour = getattr(node, 'link_colour', None)
        c = QColor(colour) if colour is not None else QColor(_app_theme.palette.text_muted)
        if colour is not None and _app_theme.is_dark:
            c = c.lighter(135)
        if self.isSelected():
            pen = QPen(QColor(DS.ACCENT), 2.5)
        elif self.is_hovered or self.curve_item.hover:
            pen = QPen(c, 2.4)
        else:
            c.setAlpha(170)
            pen = QPen(c, 1.6)
        pen.setCapStyle(Qt.RoundCap)
        return pen

    def boundingRect(self):
        return self.curve_item.boundingRect()

    def shape(self):
        if self.curve_item and not self.curve_item._LinkCurveItem__curve_path.isEmpty():
            s = QPainterPathStroker()
            s.setWidth(18)
            return s.createStroke(self.curve_item._LinkCurveItem__curve_path)
        return QPainterPath()

    def mousePressEvent(self, event):

        scene = self.scene()
        if scene:
            items_under_cursor = scene.items(event.scenePos())
            if any(isinstance(i, AnchorPoint) for i in items_under_cursor):
                event.ignore()
                return

        if event.button() == Qt.LeftButton:
            self.setSelected(not self.isSelected())
        elif event.button() == Qt.RightButton:
            self._show_ctx(event.screenPos())
        else:
            super().mousePressEvent(event)

    def _show_ctx(self, pos):
        menu = QMenu()
        menu.setStyleSheet(NodeItem._ctx_menu_style())
        d = menu.addAction(qta.icon('fa6s.link-slash', color=DS.ERROR), "  Remove Connection")
        d.triggered.connect(self.delete_connection)
        menu.exec(pos)

    def delete_connection(self):
        if self.scene():
            self.scene().delete_link(self)

    def hoverEnterEvent(self, event):
        self.is_hovered = True
        self.__update_curve()
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):
        self.is_hovered = False
        self.__update_curve()
        super().hoverLeaveEvent(event)

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemSelectedHasChanged:
            self.__update_curve()
        return super().itemChange(change, value)

    def mouseDoubleClickEvent(self, event):
        self.activated.emit()
        super().mouseDoubleClickEvent(event)

def _dialog_base_style():
    """Dialog stylesheet synced to the current app theme. The canvas itself
    (nodes, links, grid) keeps the DS design system — those are intentionally
    always-dark like the canvas in Figma or Final Cut. But pop-up dialogs
    should match whichever theme the user has chosen.
    """
    from tools.theme import theme as _app_theme
    p = _app_theme.palette
    return f"""
    QDialog {{
        background: {p.bg_primary};
        color: {p.text_primary};
        font-family: '{DS.FONT_FAMILY}';
    }}
    QTabWidget::pane {{
        border: 1px solid {p.border};
        border-radius: 6px;
        background: {p.bg_secondary};
    }}
    QTabBar::tab {{
        background: {p.bg_tertiary};
        color: {p.text_secondary};
        padding: 8px 20px;
        border-top-left-radius: 6px;
        border-top-right-radius: 6px;
        margin-right: 2px;
        font-weight: 600;
    }}
    QTabBar::tab:selected {{
        background: {p.bg_secondary};
        color: {p.accent};
        border-bottom: 2px solid {p.accent};
    }}
    QLabel {{ color: {p.text_primary}; }}
    QPushButton {{
        background: {p.bg_tertiary};
        color: {p.text_primary};
        border: 1px solid {p.border};
        border-radius: 6px;
        padding: 8px 16px;
        font-weight: 600;
        font-size: 12px;
    }}
    QPushButton:hover {{
        background: {p.accent_soft};
        border-color: {p.accent};
    }}
    QTableWidget {{
        background: {p.bg_secondary};
        color: {p.text_primary};
        border: 1px solid {p.border};
        border-radius: 6px;
        gridline-color: {p.border_subtle};
        selection-background-color: {p.accent};
        selection-color: {p.text_inverse};
        alternate-background-color: {p.bg_tertiary};
    }}
    QHeaderView::section {{
        background: {p.bg_tertiary};
        color: {p.text_primary};
        padding: 10px;
        border: 1px solid {p.border_subtle};
        font-weight: 600;
    }}
    QCheckBox {{ color: {p.text_primary}; }}
    QCheckBox::indicator {{
        width: 18px; height: 18px;
        border-radius: 4px;
        border: 2px solid {p.border};
        background: {p.bg_secondary};
    }}
    QCheckBox::indicator:checked {{
        background: {p.accent};
        border-color: {p.accent};
    }}
    QLineEdit {{
        background: {p.bg_secondary};
        color: {p.text_primary};
        border: 1px solid {p.border};
        border-radius: 6px;
        padding: 8px 12px;
    }}
    QLineEdit:focus {{ border: 2px solid {p.accent}; }}
    QDialogButtonBox QPushButton {{ min-width: 90px; }}
    QScrollArea#sampleScroll {{ border: 1px solid {p.border}; border-radius: 6px; background: {p.bg_secondary}; }}
    QWidget#sampleList, QWidget#sampleViewport {{ background: {p.bg_secondary}; }}
    QPushButton#sampleStep {{ padding: 0; font-size: 13px; }}
    QPushButton#sampleAction {{ padding: 2px 12px; font-size: 12px; }}
    """


def _canvas_chrome_style(glass=False):
    """Stylesheet for the canvas dialog chrome (header, palette, statusbar).
    The canvas itself (nodes/links/grid) stays always-dark like Figma.

    Args:
        glass (bool): The window has the frosted backdrop: the window is clear,
            the node palette column is a translucent tint and the main column
            stays opaque.
    """
    p = _app_theme.palette
    if glass:
        from tools.theme import glass_rgba
        dialog_bg = "transparent"
        palette_bg = glass_rgba(p, p.bg_secondary)
    else:
        dialog_bg = p.bg_primary
        palette_bg = p.bg_secondary
    return f"""
    QDialog {{
        background: {p.bg_primary};
    }}
    QDialog#canvasResultsDialog {{
        background: {dialog_bg};
    }}
    QWidget#chromeMain {{
        background: {p.bg_primary};
    }}
    QSplitter#canvasSplitter::handle {{
        background: {p.border};
        margin: 0 2px;
    }}
    QSplitter#canvasSplitter::handle:hover {{
        background: {p.accent};
        margin: 0 1px;
    }}
    QFrame#chromeHeader {{
        background: {p.bg_secondary};
        border-bottom: 1px solid {p.border};
    }}
    QFrame#chromePalette {{
        background: {palette_bg};
        border-right: 1px solid {p.border};
    }}
    QFrame#chromeStatus {{
        background: {p.bg_secondary};
        border-top: 1px solid {p.border};
    }}
    QLabel {{
        color: {p.text_primary};
        background: transparent;
    }}
    QPushButton {{
        background: {p.bg_tertiary};
        color: {p.text_primary};
        border: 1px solid {p.border};
        border-radius: 6px;
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton:hover {{
        background: {p.accent_soft};
        border-color: {p.accent};
        color: {p.accent};
    }}
    QLineEdit {{
        background: {p.bg_tertiary};
        color: {p.text_primary};
        border: 1px solid {p.border};
        border-radius: 8px;
        padding: 8px 12px;
        font-size: 12px;
    }}
    QLineEdit:focus {{ border: 2px solid {p.accent}; }}
    QScrollArea {{ border: none; background: transparent; }}
    QScrollBar:vertical {{
        background: {p.bg_secondary}; width: 6px; border-radius: 3px;
    }}
    QScrollBar::handle:vertical {{
        background: {p.border}; border-radius: 3px; min-height: 20px;
    }}
    QScrollBar::handle:vertical:hover {{ background: {p.text_muted}; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QSplitter::handle {{ background: {p.border}; width: 1px; }}
    """


GROUP_TAG_COLORS = ['#0072B2', '#E69F00', '#009E73', '#D55E00', '#CC79A7', '#56B4E9', '#8C6D31', '#999999']


def sample_particle_counts(parent_window, samples, batch_particle_data=None):
    """Particles per sample, for showing next to each name in the selectors.

    Args:
        parent_window: Main window holding ``sample_particle_data``.
        samples (list): Sample names.
        batch_particle_data (list): Particles from a batch node, each with
            ``source_sample``; used instead of the main window when given.

    Returns:
        dict: ``{sample: count}``, or an empty dict when no particle data is
        available yet.
    """
    if batch_particle_data is not None:
        counts = {}
        for p in batch_particle_data:
            s = p.get('source_sample')
            counts[s] = counts.get(s, 0) + 1
        return {s: counts.get(s, 0) for s in samples}
    spd = getattr(parent_window, 'sample_particle_data', None)
    if not isinstance(spd, Mapping) or not spd:
        return {}
    return {s: len(spd.get(s) or []) for s in samples}


def suggest_group_name(names):
    """A group name for several samples: their shared replicate root or common prefix.

    Args:
        names (list): Sample names.

    Returns:
        str: e.g. ``Influent_Day1`` for ``Influent_Day1_1`` .. ``_3``; ``Group``
        when the names share nothing.
    """
    names = [str(n) for n in names if n]
    if not names:
        return ''
    try:
        from results.insights.replicates import replicate_root
        roots = {replicate_root(n) for n in names}
        if len(roots) == 1:
            root = roots.pop()
            if root:
                return root
    except Exception:
        _itk_log.exception("Handled exception in suggest_group_name")
    import os
    prefix = os.path.commonprefix(names).rstrip(' _-.')
    return prefix or 'Group'


def _count_text(n):
    """Short particle count for a sample row."""
    return f"{n:,} particles" if n != 1 else "1 particle"


def _shift_held():
    """Whether Shift is held, for range selection in the sample lists."""
    return bool(QApplication.keyboardModifiers() & Qt.ShiftModifier)


def _checkbox_style(p):
    """Checkbox look shared by both sample lists."""
    return (f"QCheckBox {{ padding:6px 8px; border-radius:5px; color:{p.text_primary};"
            f" background:transparent; }}"
            f"QCheckBox:hover {{ background:{p.bg_hover}; }}"
            f"QCheckBox::indicator {{ width:16px; height:16px; border-radius:3px; }}"
            f"QCheckBox::indicator:unchecked {{ border:2px solid {p.border};"
            f" background:{p.bg_secondary}; }}"
            f"QCheckBox::indicator:checked {{ border:2px solid {p.accent};"
            f" background:{p.accent}; }}")


def _step_button(text, tip):
    """A small arrow button for stepping through samples."""
    b = QPushButton(text)
    b.setObjectName("sampleStep")
    b.setFixedSize(34, 34)
    b.setToolTip(tip)
    return b


class _RowHighlight:
    """Finder-style highlighting of sample rows, shared by both selector dialogs.

    Click highlights a row, Shift-click a range, Cmd/Ctrl-click adds or
    removes one, Cmd/Ctrl+A highlights every shown row and Esc clears. The
    dialog then acts on the highlighted rows from its action bar or the
    right-click menu. A dialog using it provides ``_visible_samples()``,
    ``self._hl_row`` (``{sample: row widget}``) and ``_hl_actions()``.
    """

    def _hl_init(self):
        """Start with nothing highlighted."""
        self._highlighted = []
        self._hl_anchor = None
        self._hl_row = {}
        self._hl_owner = {}

    def _hl_track(self, sample, row_w, *parts):
        """Make clicks on a row (outside its checkbox and fields) highlight it."""
        row_w.setObjectName("sampleRow")
        row_w.setAttribute(Qt.WA_StyledBackground, True)
        row_w.setContextMenuPolicy(Qt.CustomContextMenu)
        row_w.customContextMenuRequested.connect(
            lambda pos, s=sample, w=row_w: self._hl_menu(s, w.mapToGlobal(pos)))
        self._hl_row[sample] = row_w
        for w in (row_w,) + parts:
            self._hl_owner[w] = sample
            w.installEventFilter(self)

    def eventFilter(self, obj, event):
        """Highlight on a left click on a tracked row."""
        sample = self._hl_owner.get(obj) if hasattr(self, '_hl_owner') else None
        if (sample is not None and event.type() == QEvent.MouseButtonPress
                and event.button() == Qt.LeftButton):
            self._hl_click(sample, event.modifiers())
        return super().eventFilter(obj, event)

    def _hl_click(self, sample, modifiers):
        """Apply one click with its modifier keys."""
        shown = self._visible_samples()
        if modifiers & Qt.ShiftModifier and self._hl_anchor in shown and sample in shown:
            a, b = sorted((shown.index(self._hl_anchor), shown.index(sample)))
            self._highlighted = shown[a:b + 1]
        elif modifiers & Qt.ControlModifier:
            if sample in self._highlighted:
                self._highlighted.remove(sample)
            else:
                self._highlighted.append(sample)
            self._hl_anchor = sample
        else:
            self._highlighted = [] if self._highlighted == [sample] else [sample]
            self._hl_anchor = sample
        self._hl_refresh()

    def _hl_set(self, samples):
        """Highlight exactly *samples*."""
        self._highlighted = list(samples)
        self._hl_refresh()

    def _hl_ordered(self):
        """Highlighted samples in list order."""
        return [s for s in self.samples if s in self._highlighted]

    def _hl_refresh(self):
        """Repaint the rows and update the action bar."""
        p = _app_theme.palette
        for s, row_w in self._hl_row.items():
            on = s in self._highlighted
            row_w.setStyleSheet(
                f"#sampleRow {{ border-radius:5px; background:{p.bg_selected if on else 'transparent'};"
                f" border:1px solid {p.accent if on else 'transparent'}; }}"
                f"#sampleRow:hover {{ background:{p.bg_selected if on else p.bg_hover}; }}")
        n = len(self._highlighted)
        self._hl_bar.setVisible(n > 0)
        self._hl_label.setText(f"{n} highlighted")
        self._hl_changed()

    def _hl_changed(self):
        """Hook for dialogs that update other text when the highlight changes."""

    def _hl_build_bar(self):
        """The action bar shown under the list while rows are highlighted."""
        p = _app_theme.palette
        bar = QFrame()
        bar.setObjectName("sampleActions")
        bar.setStyleSheet(
            f"#sampleActions {{ background:{p.accent_soft}; border:1px solid {p.border_strong};"
            f" border-radius:6px; }}")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(8, 4, 6, 4)
        lay.setSpacing(6)
        self._hl_label = QLabel()
        self._hl_label.setStyleSheet(
            f"color:{p.text_primary}; font-weight:600; font-size:12px; background:transparent;")
        lay.addWidget(self._hl_label)
        lay.addStretch()
        for text, slot, tip in self._hl_actions():
            b = QPushButton(text)
            b.setObjectName("sampleAction")
            b.setFixedHeight(28)
            b.setToolTip(tip)
            b.clicked.connect(slot)
            lay.addWidget(b)
        clear = QPushButton("✕")
        clear.setFixedSize(28, 28)
        clear.setObjectName("sampleStep")
        clear.setToolTip("Clear the highlight (Esc)")
        clear.clicked.connect(lambda: self._hl_set([]))
        lay.addWidget(clear)
        self._hl_bar = bar
        bar.setVisible(False)
        return bar

    def _hl_menu(self, sample, global_pos):
        """Right-click menu with the same actions; a click outside the highlight highlights that row."""
        if sample not in self._highlighted:
            self._hl_set([sample])
            self._hl_anchor = sample
        menu = QMenu(self)
        for text, slot, tip in self._hl_actions():
            act = menu.addAction(f"{text} ({len(self._highlighted)})")
            act.setToolTip(tip)
            act.triggered.connect(slot)
        menu.exec(global_pos)

    def keyPressEvent(self, event):
        """Cmd/Ctrl+A highlights every shown row; Esc clears the highlight before closing."""
        if event.matches(QKeySequence.SelectAll) and not self._search.hasFocus():
            self._hl_set(self._visible_samples())
            return
        if event.key() == Qt.Key_Escape and self._highlighted:
            self._hl_set([])
            return
        super().keyPressEvent(event)


def _style_sample_scroll(scroll, container):
    """Let the sample list paint the themed background set in the dialog style."""
    container.setAttribute(Qt.WA_StyledBackground, True)
    scroll.viewport().setObjectName("sampleViewport")
    scroll.viewport().setAttribute(Qt.WA_StyledBackground, True)


class SampleSelectorDialog(_RowHighlight, QDialog):
    """Single-sample configurator: samples on the left, isotope chips on the right.

    Each sample shows its particle count. Shift-click ticks a range. The
    arrow buttons step to the previous or next sample; when the node passes
    ``on_step``, each step is applied at once so the connected plots update
    while the dialog stays open.
    """

    def __init__(self, parent, samples, current_selection=None,
                 current_isotopes=None, current_sum_replicates=False,
                 current_replicate_samples=None, counts=None, on_step=None):
        super().__init__(parent)
        self.setWindowTitle("Single Sample Configuration")
        self.setModal(True)
        self.resize(900, 580)
        self.setMinimumSize(700, 480)
        self.setStyleSheet(_dialog_base_style())
        _app_theme.themeChanged.connect(self._restyle_base)

        self.parent_window = parent
        self.samples = samples
        self.counts = counts or {}
        self.on_step = on_step
        self.current_isotopes = current_isotopes or []
        self.current_replicate_samples = current_replicate_samples or []
        self._last_clicked = None
        self._stepped = None
        self._hl_init()

        self.sample_config = {}
        for s in samples:
            included = False
            if current_sum_replicates and s in self.current_replicate_samples or not current_sum_replicates and s == current_selection:
                included = True
            self.sample_config[s] = included

        self._build()

    def _restyle_base(self):
        """Re-apply the dialog's base stylesheet after a theme switch."""
        self.setStyleSheet(_dialog_base_style())

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        p = _app_theme.palette
        banner = QLabel(
            "Check one sample for individual analysis, or several to sum them. Click rows to highlight "
            "them (Shift for a range, ⌘/Ctrl to add) and act on all of them at once. "
            "◀ ▶ step through the samples one at a time, or through the highlighted ones.")
        banner.setWordWrap(True)
        banner.setStyleSheet(
            f"padding:10px; background:{p.accent_soft}; border:1px solid {p.border_strong};"
            f" border-radius:6px; color:{p.text_primary}; font-size:11px;")
        root.addWidget(banner)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(1)

        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(6)

        lv.addWidget(self._make_section_label("Samples"))

        top_row = QHBoxLayout()
        self._search = QLineEdit()
        self._search.setPlaceholderText("🔍  Search samples…")
        self._search.setClearButtonEnabled(True)
        self._search.textChanged.connect(self._filter_samples)
        top_row.addWidget(self._search, 1)
        self._prev_btn = _step_button("◀", "Previous sample")
        self._prev_btn.clicked.connect(lambda: self._step(-1))
        self._next_btn = _step_button("▶", "Next sample")
        self._next_btn.clicked.connect(lambda: self._step(1))
        top_row.addWidget(self._prev_btn)
        top_row.addWidget(self._next_btn)
        lv.addLayout(top_row)

        self._scroll = QScrollArea()
        self._scroll.setObjectName("sampleScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._sample_container = QWidget()
        self._sample_container.setObjectName("sampleList")
        self._sample_layout = QVBoxLayout(self._sample_container)
        self._sample_layout.setContentsMargins(4, 4, 4, 4)
        self._sample_layout.setSpacing(2)
        self._scroll.setWidget(self._sample_container)
        _style_sample_scroll(self._scroll, self._sample_container)
        lv.addWidget(self._scroll)
        lv.addWidget(self._hl_build_bar())

        btns = QHBoxLayout()
        for txt, slot in [("Select All", self._select_all), ("Clear", self._clear_all)]:
            b = QPushButton(txt)
            b.setFixedHeight(28)
            b.clicked.connect(slot)
            btns.addWidget(b)
        btns.addStretch()
        lv.addLayout(btns)

        splitter.addWidget(left)

        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(8, 0, 0, 0)
        rv.setSpacing(6)
        rv.addWidget(self._make_section_label("Isotopes"))

        self._chip_selector = IsotopeChipSelector()
        rv.addWidget(self._chip_selector)

        splitter.addWidget(right)
        splitter.setSizes([380, 480])
        root.addWidget(splitter, 1)

        self._preview = QLabel()
        self._preview.setWordWrap(True)
        self._preview.setStyleSheet(
            f"padding:10px; background:{p.accent_soft}; border:1px solid {p.border_strong};"
            f" border-radius:6px; color:{p.text_primary}; font-size:12px; font-weight:600;")
        root.addWidget(self._preview)

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        root.addWidget(bb)

        self._checkboxes = {}
        self._rows = {}
        self._build_sample_list(self.samples)
        self._load_isotopes()
        self._update_preview()

    def _make_section_label(self, text):
        lbl = QLabel(text.upper())
        lbl.setStyleSheet(
            f"font-size:10px; font-weight:700; letter-spacing:1px;"
            f" color:{_app_theme.palette.text_muted}; padding-bottom:2px;")
        return lbl

    def _build_sample_list(self, samples):
        while self._sample_layout.count():
            child = self._sample_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        self._checkboxes = {}
        self._rows = {}
        p = _app_theme.palette
        for s in samples:
            row_w = QWidget()
            row = QHBoxLayout(row_w)
            row.setContentsMargins(0, 0, 6, 0)
            row.setSpacing(6)
            cb = QCheckBox()
            cb.setChecked(self.sample_config.get(s, False))
            cb.setStyleSheet(_checkbox_style(p))
            cb.stateChanged.connect(lambda _, s=s: self._on_check(s))
            cb.clicked.connect(lambda checked, s=s: self._on_clicked(s, checked))
            row.addWidget(cb)
            name_lbl = QLabel(s)
            name_lbl.setStyleSheet(f"color:{p.text_primary}; background:transparent;")
            name_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            row.addWidget(name_lbl, 1)
            parts = [name_lbl]
            if s in self.counts:
                cnt = QLabel(_count_text(self.counts[s]))
                cnt.setStyleSheet(f"color:{p.text_muted}; font-size:11px; background:transparent;")
                row.addWidget(cnt)
                parts.append(cnt)
            self._checkboxes[s] = cb
            self._rows[s] = row_w
            self._hl_track(s, row_w, *parts)
            self._sample_layout.addWidget(row_w)
        self._sample_layout.addStretch()
        self._hl_refresh()

    def _load_isotopes(self):
        if not (self.parent_window and hasattr(self.parent_window, 'selected_isotopes')):
            return
        pairs = []
        for el, isos in self.parent_window.selected_isotopes.items():
            for iso in isos:
                pairs.append((el, iso))
        if not pairs:
            return
        from results.results_periodic import CompactPeriodicTableWidget
        _tmp = CompactPeriodicTableWidget()
        elem_data = _tmp.get_elements()
        _tmp.deleteLater()
        self._chip_selector.set_available_isotopes(elem_data, pairs)
        if self.current_isotopes:
            self._chip_selector.set_selected(self.current_isotopes)

    def _visible_samples(self):
        """Samples shown under the current search, in list order."""
        return [s for s in self.samples if not self._rows[s].isHidden()]

    def _on_check(self, sample):
        self.sample_config[sample] = self._checkboxes[sample].isChecked()
        self._update_preview()

    def _on_clicked(self, sample, checked):
        """Tick or untick a range when Shift is held."""
        if _shift_held() and self._last_clicked in self._rows and self._last_clicked != sample:
            shown = self._visible_samples()
            if sample in shown and self._last_clicked in shown:
                a, b = sorted((shown.index(self._last_clicked), shown.index(sample)))
                for s in shown[a:b + 1]:
                    self._checkboxes[s].setChecked(checked)
        self._last_clicked = sample

    def _hl_actions(self):
        """What the action bar and right-click menu can do with the highlighted samples."""
        return [("Include", self._include_highlighted, "Tick the highlighted samples (several are summed)"),
                ("Exclude", self._exclude_highlighted, "Untick the highlighted samples")]

    def _include_highlighted(self):
        """Tick the highlighted samples."""
        for s in self._hl_ordered():
            self._checkboxes[s].setChecked(True)

    def _exclude_highlighted(self):
        """Untick the highlighted samples."""
        for s in self._hl_ordered():
            self._checkboxes[s].setChecked(False)

    def _step(self, delta):
        """Show the previous or next sample on its own, and apply it when the node allows.

        With two or more samples highlighted, the arrows step through those only.
        """
        shown = self._visible_samples()
        lit = [s for s in shown if s in self._highlighted]
        if len(lit) >= 2:
            shown = lit
        if not shown:
            return
        ticked = [s for s in shown if self._checkboxes[s].isChecked()]
        here = self._stepped if self._stepped in shown else (ticked[0] if ticked else None)
        if here is None:
            target = shown[0] if delta > 0 else shown[-1]
        else:
            target = shown[(shown.index(here) + delta) % len(shown)]
        previous = {s: cb.isChecked() for s, cb in self._checkboxes.items()}
        for s, cb in self._checkboxes.items():
            cb.blockSignals(True)
            cb.setChecked(s == target)
            cb.blockSignals(False)
            self.sample_config[s] = (s == target)
        self._stepped = target
        self._last_clicked = target
        self._scroll.ensureWidgetVisible(self._rows[target])
        if self.on_step is not None:
            try:
                applied = self.on_step(self)
            except Exception:
                _itk_log.exception("Handled exception in _step")
                applied = False
            if applied is False:
                for s, cb in self._checkboxes.items():
                    cb.blockSignals(True)
                    cb.setChecked(previous[s])
                    cb.blockSignals(False)
                    self.sample_config[s] = previous[s]
                self._stepped = here
        self._update_preview()

    def _filter_samples(self, text):
        q = text.lower()
        for s, row_w in self._rows.items():
            row_w.setVisible(q in s.lower())

    def _select_all(self):
        for s, cb in self._checkboxes.items():
            if not self._rows[s].isHidden():
                cb.setChecked(True)

    def _clear_all(self):
        for s, cb in self._checkboxes.items():
            if not self._rows[s].isHidden():
                cb.setChecked(False)

    def _update_preview(self):
        p = _app_theme.palette
        inc = [s for s in self.samples if self.sample_config.get(s)]
        total = sum(self.counts.get(s, 0) for s in inc)
        count = f" — {total:,} particles" if self.counts and inc else ""
        if not inc:
            txt = "No samples selected"
        elif len(inc) == 1:
            pos = ""
            if self._stepped == inc[0]:
                shown = self._visible_samples()
                lit = [s for s in shown if s in self._highlighted]
                if len(lit) >= 2 and inc[0] in lit:
                    shown = lit
                if inc[0] in shown:
                    pos = f"  ({shown.index(inc[0]) + 1} of {len(shown)})"
            txt = f"Individual analysis of \"{inc[0]}\"{count}{pos}"
        else:
            txt = f"Summed analysis of {len(inc)} samples: {', '.join(inc)}{count}"
        self._preview.setText(txt)
        self._preview.setStyleSheet(
            f"padding:10px; background:{p.accent_soft}; border:1px solid {p.border_strong};"
            f" border-radius:6px; color:{p.text_primary}; font-size:12px; font-weight:600;")

    def get_selection(self):
        selected = [s for s in self.samples if self.sample_config.get(s)]
        raw_iso = self._chip_selector.get_selected()
        isotopes = []
        for sym, mass in raw_iso:
            key = f"{sym}-{mass:.4f}"
            lbl = self.parent_window.get_formatted_label(key) if self.parent_window else key
            isotopes.append({'symbol': sym, 'mass': mass, 'key': key, 'label': lbl})
        if not selected:
            return None, isotopes, False
        elif len(selected) == 1:
            return selected[0], isotopes, False
        else:
            return selected, isotopes, True


def _restyle(widget, css):
    """Give a widget a style sheet, unless it already has that one."""
    if widget.styleSheet() != css:
        widget.setStyleSheet(css)


class MultipleSampleSelectorDialog(_RowHighlight, QDialog):
    """Multi-sample configurator: sample list with group fields, plus isotope chips.

    Each sample shows its particle count and, once grouped, a colour tag
    shared by its group. Shift-click ticks a range; "Group Checked" gives
    the ticked samples one group name, suggested from their shared name when
    the field is empty.
    """

    def __init__(self, parent, samples, current_selection=None,
                 current_isotopes=None, current_sample_config=None, counts=None):
        super().__init__(parent)
        self.setWindowTitle("Multi-Sample Configuration")
        self.setModal(True)
        self.resize(1000, 600)
        self.setMinimumSize(800, 480)
        self.setStyleSheet(_dialog_base_style())
        _app_theme.themeChanged.connect(self._restyle_base)

        self.parent_window = parent
        self.samples = samples
        self.counts = counts or {}
        self.current_isotopes = current_isotopes or []
        self._last_clicked = None
        self._hl_init()

        if current_sample_config:
            # Pruned to the node's CURRENT sample list — carrying the whole
            # dict forward unpruned let stale keys for samples no longer
            # relevant (e.g. left over from before groups were set up)
            # accumulate forever, resurfacing as phantom 0-particle rows in
            # get_output_data() (see MultipleSampleSelectorNode.get_output_data
            # below, which trusted every key in sample_config unconditionally).
            self.current_sample_config = {
                s: v for s, v in current_sample_config.items() if s in samples}
            for s in samples:
                self.current_sample_config.setdefault(s, {
                    'included': False, 'sum_group': '', 'custom_name': s})
        else:
            self.current_sample_config = {}
            cs = current_selection or []
            for s in samples:
                self.current_sample_config[s] = {
                    'included': s in cs, 'sum_group': '', 'custom_name': s}

        self._build()

    def _restyle_base(self):
        """Re-apply the dialog's base stylesheet after a theme switch."""
        self.setStyleSheet(_dialog_base_style())

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        p = _app_theme.palette
        banner = QLabel(
            "Check samples to include; samples with the same Group name are combined. Click rows to "
            "highlight them (Shift for a range, ⌘/Ctrl to add), then Include, Exclude or Group them "
            "all at once — or right-click. Leave the group blank for individual analysis.")
        banner.setWordWrap(True)
        banner.setStyleSheet(
            f"padding:10px; background:{p.accent_soft}; border:1px solid {p.border_strong};"
            f" border-radius:6px; color:{p.text_primary}; font-size:11px;")
        root.addWidget(banner)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(1)

        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(6)

        lv.addWidget(self._make_section_label("Samples"))

        top_row = QHBoxLayout()
        self._search = QLineEdit()
        self._search.setPlaceholderText("🔍  Search samples…")
        self._search.setClearButtonEnabled(True)
        self._search.textChanged.connect(self._filter_samples)
        top_row.addWidget(self._search, 1)

        self._group_input = QLineEdit()
        self._group_input.setPlaceholderText("Group name…")
        self._group_input.setFixedWidth(170)
        self._group_input.returnPressed.connect(self._apply_group_to_checked)
        top_row.addWidget(self._group_input)

        apply_btn = QPushButton("Group")
        apply_btn.setFixedHeight(32)
        apply_btn.setToolTip("Give the highlighted samples (or the ticked ones when none are\n"
                             "highlighted) this group name; the suggested name when the field is empty")
        apply_btn.clicked.connect(self._apply_group_to_checked)
        top_row.addWidget(apply_btn)
        lv.addLayout(top_row)

        self._scroll = QScrollArea()
        self._scroll.setObjectName("sampleScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._sample_container = QWidget()
        self._sample_container.setObjectName("sampleList")
        self._sample_layout = QVBoxLayout(self._sample_container)
        self._sample_layout.setContentsMargins(4, 4, 4, 4)
        self._sample_layout.setSpacing(2)
        self._scroll.setWidget(self._sample_container)
        _style_sample_scroll(self._scroll, self._sample_container)
        lv.addWidget(self._scroll)
        lv.addWidget(self._hl_build_bar())

        btns = QHBoxLayout()
        for txt, slot in [
            ("Select All", self._select_all),
            ("Clear All", self._clear_all),
            ("Clear Groups", self._clear_groups),
            ("Auto-Group", self._auto_group),
        ]:
            b = QPushButton(txt)
            b.setFixedHeight(28)
            b.clicked.connect(slot)
            btns.addWidget(b)
        btns.addStretch()
        lv.addLayout(btns)

        splitter.addWidget(left)

        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(8, 0, 0, 0)
        rv.setSpacing(6)
        rv.addWidget(self._make_section_label("Isotopes"))

        self._chip_selector = IsotopeChipSelector()
        rv.addWidget(self._chip_selector)

        splitter.addWidget(right)
        splitter.setSizes([540, 420])
        root.addWidget(splitter, 1)

        self._preview = QLabel()
        self._preview.setWordWrap(True)
        self._preview.setStyleSheet(
            f"padding:10px; background:{p.accent_soft}; border:1px solid {p.border_strong};"
            f" border-radius:6px; color:{p.text_primary}; font-size:12px; font-weight:600;")
        root.addWidget(self._preview)

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        root.addWidget(bb)

        self._row_widgets = {}
        self._tags = {}
        self._build_sample_list(self.samples)
        self._load_isotopes()
        self._update_preview()

    def _make_section_label(self, text):
        lbl = QLabel(text.upper())
        lbl.setStyleSheet(
            f"font-size:10px; font-weight:700; letter-spacing:1px;"
            f" color:{_app_theme.palette.text_muted}; padding-bottom:2px;")
        return lbl

    def _build_sample_list(self, samples):
        while self._sample_layout.count():
            child = self._sample_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        self._row_widgets = {}
        self._tags = {}
        p = _app_theme.palette
        for s in samples:
            cfg = self.current_sample_config.get(
                s, {'included': False, 'sum_group': '', 'custom_name': s})

            row_w = QWidget()
            row = QHBoxLayout(row_w)
            row.setContentsMargins(4, 2, 4, 2)
            row.setSpacing(6)

            cb = QCheckBox()
            cb.setChecked(cfg.get('included', False))
            cb.setStyleSheet(_checkbox_style(p))
            row.addWidget(cb)

            name_lbl = QLabel(s)
            name_lbl.setStyleSheet(f"color:{p.text_primary}; background:transparent;")
            name_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            row.addWidget(name_lbl, 1)
            parts = [name_lbl]

            if s in self.counts:
                cnt = QLabel(_count_text(self.counts[s]))
                cnt.setStyleSheet(f"color:{p.text_muted}; font-size:11px; background:transparent;")
                row.addWidget(cnt)
                parts.append(cnt)

            tag = QLabel()
            tag.setFixedSize(10, 10)
            row.addWidget(tag)
            self._tags[s] = tag

            group_edit = QLineEdit()
            group_edit.setPlaceholderText("Group…")
            group_edit.setText(cfg.get('sum_group', ''))
            group_edit.setFixedWidth(120)
            group_edit.setFixedHeight(24)
            row.addWidget(group_edit)

            cb.stateChanged.connect(lambda _, s=s: self._on_change(s))
            cb.clicked.connect(lambda checked, s=s: self._on_clicked(s, checked))
            group_edit.textChanged.connect(lambda _, s=s: self._on_change(s))

            self._row_widgets[s] = (row_w, cb, group_edit)
            self._hl_track(s, row_w, *parts)
            self._sample_layout.addWidget(row_w)

        self._sample_layout.addStretch()
        self._hl_refresh()

    def _load_isotopes(self):
        if not (self.parent_window and hasattr(self.parent_window, 'selected_isotopes')):
            return
        pairs = []
        for el, isos in self.parent_window.selected_isotopes.items():
            for iso in isos:
                pairs.append((el, iso))
        if not pairs:
            return
        from results.results_periodic import CompactPeriodicTableWidget
        _tmp = CompactPeriodicTableWidget()
        elem_data = _tmp.get_elements()
        _tmp.deleteLater()
        self._chip_selector.set_available_isotopes(elem_data, pairs)
        if self.current_isotopes:
            self._chip_selector.set_selected(self.current_isotopes)

    def _visible_samples(self):
        """Samples shown under the current search, in list order."""
        return [s for s in self.samples if s in self._row_widgets and not self._row_widgets[s][0].isHidden()]

    _held_changes = 0
    _change_waiting = False

    @contextmanager
    def _one_update(self):
        """Refresh the dialog once after changing many samples, not after each."""
        self._held_changes += 1
        try:
            yield
        finally:
            self._held_changes -= 1
            if self._change_waiting and not self._held_changes:
                self._change_waiting = False
                self._update_preview()

    def _on_change(self, sample):
        if self._held_changes:
            self._change_waiting = True
            return
        row_w, cb, group_edit = self._row_widgets[sample]
        self.current_sample_config[sample] = {
            'included': cb.isChecked(),
            'sum_group': group_edit.text().strip(),
            'custom_name': sample,
        }
        self._update_preview()

    def _on_clicked(self, sample, checked):
        """Tick or untick a range when Shift is held."""
        if _shift_held() and self._last_clicked in self._row_widgets and self._last_clicked != sample:
            shown = self._visible_samples()
            if sample in shown and self._last_clicked in shown:
                a, b = sorted((shown.index(self._last_clicked), shown.index(sample)))
                with self._one_update():
                    for s in shown[a:b + 1]:
                        self._row_widgets[s][1].setChecked(checked)
        self._last_clicked = sample

    def _filter_samples(self, text):
        q = text.lower()
        for s, (row_w, cb, ge) in self._row_widgets.items():
            row_w.setVisible(q in s.lower())

    def _select_all(self):
        with self._one_update():
            for row_w, cb, ge in self._row_widgets.values():
                if not row_w.isHidden():
                    cb.setChecked(True)

    def _clear_all(self):
        with self._one_update():
            for row_w, cb, ge in self._row_widgets.values():
                if not row_w.isHidden():
                    cb.setChecked(False)

    def _clear_groups(self):
        with self._one_update():
            for row_w, cb, ge in self._row_widgets.values():
                ge.clear()

    def _group_targets(self):
        """The samples Group acts on: the highlighted ones, else the ticked shown ones."""
        if self._highlighted:
            return self._hl_ordered()
        return [s for s, (row_w, cb, ge) in self._row_widgets.items() if cb.isChecked() and not row_w.isHidden()]

    def _suggestion(self):
        """Suggested group name for the samples Group would act on."""
        if self._highlighted:
            names = self._hl_ordered()
        else:
            names = [s for s, (row_w, cb, ge) in self._row_widgets.items()
                     if cb.isChecked() and not row_w.isHidden() and not ge.text().strip()]
        return suggest_group_name(names) if len(names) >= 2 else ''

    def _apply_group_to_checked(self):
        """Give the highlighted (or ticked) samples one group name and tick them."""
        g = self._group_input.text().strip() or self._suggestion()
        targets = self._group_targets()
        if not g or not targets:
            return
        with self._one_update():
            for s in targets:
                row_w, cb, ge = self._row_widgets[s]
                ge.setText(g)
                cb.setChecked(True)
        self._group_input.clear()

    def _hl_actions(self):
        """What the action bar and right-click menu can do with the highlighted samples."""
        return [("Include", self._include_highlighted, "Tick the highlighted samples"),
                ("Exclude", self._exclude_highlighted, "Untick the highlighted samples"),
                ("Group", self._apply_group_to_checked,
                 "Give the highlighted samples one group name (the name field, or the name they share)"),
                ("Ungroup", self._ungroup_highlighted, "Clear the group of the highlighted samples")]

    def _include_highlighted(self):
        """Tick the highlighted samples."""
        with self._one_update():
            for s in self._hl_ordered():
                self._row_widgets[s][1].setChecked(True)

    def _exclude_highlighted(self):
        """Untick the highlighted samples."""
        with self._one_update():
            for s in self._hl_ordered():
                self._row_widgets[s][1].setChecked(False)

    def _ungroup_highlighted(self):
        """Clear the group of the highlighted samples."""
        with self._one_update():
            for s in self._hl_ordered():
                self._row_widgets[s][2].clear()

    def _hl_changed(self):
        """Keep the suggested group name in step with the highlight."""
        if hasattr(self, '_group_input'):
            sugg = self._suggestion()
            self._group_input.setPlaceholderText(f"e.g. {sugg}" if sugg else "Group name…")

    def _auto_group(self):
        """Detect sample groups by stripping common replicate suffixes and numeric endings.

        Uses :func:`results.insights.replicates.replicate_root`, the same rule
        Insights uses to recognise replicates. Handles patterns like:
          sample_1, sample_2         → "sample"
          ctrl_R1, ctrl_R2           → "ctrl"
          liver_rep1, liver_rep2     → "liver"
          2024_Au_A, 2024_Au_B       → "2024_Au"
          HgSe_1mg_r1, HgSe_1mg_r2  → "HgSe_1mg"
        """
        from collections import defaultdict
        from results.insights.replicates import replicate_root

        groups = defaultdict(list)
        for s in self.samples:
            root = replicate_root(s)
            groups[root].append(s)

        with self._one_update():
            for root, members in groups.items():
                if len(members) > 1:
                    for s in members:
                        if s in self._row_widgets:
                            _, cb, ge = self._row_widgets[s]
                            ge.setText(root)
                            cb.setChecked(True)

    def _group_colors(self):
        """A colour per group name, in the order the groups first appear."""
        out = {}
        for s in self.samples:
            if s not in self._row_widgets:
                continue
            g = self._row_widgets[s][2].text().strip()
            if g and g not in out:
                out[g] = GROUP_TAG_COLORS[len(out) % len(GROUP_TAG_COLORS)]
        return out

    def _update_preview(self):
        p = _app_theme.palette
        for s, (row_w, cb, ge) in self._row_widgets.items():
            self.current_sample_config[s] = {
                'included': cb.isChecked(),
                'sum_group': ge.text().strip(),
                'custom_name': s,
            }
        colors = self._group_colors()
        for s, (row_w, cb, ge) in self._row_widgets.items():
            g = ge.text().strip()
            c = colors.get(g)
            _restyle(self._tags[s],
                     f"background:{c}; border-radius:5px;" if c else "background:transparent;")
            _restyle(ge,
                     f"QLineEdit {{ background:{p.bg_tertiary}; color:{p.text_primary};"
                     f" border:1px solid {c or p.border}; border-radius:4px; padding:2px 6px;"
                     f" font-size:11px; }}"
                     f"QLineEdit:focus {{ border-color:{p.accent}; }}")
        sugg = self._suggestion()
        self._group_input.setPlaceholderText(f"e.g. {sugg}" if sugg else "Group name…")
        inc = [s for s in self.samples if self.current_sample_config.get(s, {}).get('included')]
        if not inc:
            txt = "No samples selected"
        else:
            def particles(names):
                """Particle count text for some samples, when counts are known."""
                if not self.counts:
                    return ""
                return f", {sum(self.counts.get(n, 0) for n in names):,} particles"
            indiv = [s for s in inc if not self.current_sample_config[s]['sum_group']]
            grps = {}
            for s in inc:
                g = self.current_sample_config[s]['sum_group']
                if g:
                    grps.setdefault(g, []).append(s)
            parts = [f"{len(indiv)} individual" if indiv else ""] + \
                    [f'group "{g}" ({len(ss)} samples{particles(ss)})' for g, ss in grps.items()]
            parts = [x for x in parts if x]
            txt = f"Will process: {', '.join(parts)}"
        self._preview.setText(txt)
        self._preview.setStyleSheet(
            f"padding:10px; background:{p.accent_soft}; border:1px solid {p.border_strong};"
            f" border-radius:6px; color:{p.text_primary}; font-size:12px; font-weight:600;")

    def get_selection(self):
        for s, (row_w, cb, ge) in self._row_widgets.items():
            self.current_sample_config[s] = {
                'included': cb.isChecked(),
                'sum_group': ge.text().strip(),
                'custom_name': s,
            }
        sel = [s for s, c in self.current_sample_config.items() if c['included']]
        raw_iso = self._chip_selector.get_selected()
        isotopes = []
        for sym, mass in raw_iso:
            key = f"{sym}-{mass:.4f}"
            lbl = self.parent_window.get_formatted_label(key) if self.parent_window else key
            isotopes.append({'symbol': sym, 'mass': mass, 'key': key, 'label': lbl})
        return sel, isotopes, self.current_sample_config


class SharedParticles(list):
    """The particles a sample node sends out, shared by all it feeds.

    A plain list in every way, except that a node can remember it without
    keeping it alive: once no figure uses it, its memory is freed. It is
    saved and copied as a plain list.

    Attributes:
        key: The selection the particles were worked out from.
        sources: The particle lists they were taken from.
    """

    __slots__ = ('key', 'sources', '__weakref__')

    def __reduce__(self):
        return list, (list(self),)


class _SharesParticles:
    """Lets a sample node send the same particles to every node it feeds.

    Filtering makes a copy of every particle. Without sharing, each figure
    connected to the node triggered the same work and kept its own copy.
    """

    _shared = None

    def _share_particles(self, key, sources, collect):
        """The node's particles, worked out only when something changed.

        They are worked out again when the selection differs, when a source
        list was replaced (new detection, new batch, project load), or when
        values were written into existing particles (calibration, mass
        fractions).

        Args:
            key (tuple): The node's selection.
            sources (list[list]): The particle lists to read.
            collect (callable): Works the particles out.

        Returns:
            list: The particles, not to be changed by whoever receives them.
        """
        key = (particles_revision(), tuple(map(len, sources)), key)
        shared = self._shared() if self._shared is not None else None
        if (shared is not None and shared.key == key
                and all(a is b for a, b in zip(shared.sources, sources))):
            return shared
        with _no_garbage_collection():
            shared = SharedParticles(collect())
        shared.key, shared.sources = key, sources
        self._shared = weakref.ref(shared)
        return shared

    def _particle_sources(self, samples):
        """The particle lists that hold *samples*: the batch, or one list each."""
        if self.batch_particle_data is not None:
            return [self.batch_particle_data]
        held = getattr(self.parent_window, 'sample_particle_data', None) or {}
        return [held.get(s) or _NO_PARTICLES for s in samples]

    def _filter(self, particles):
        """Copies of the particles holding a chosen isotope, with only those isotopes.

        Values of 0 or less and NaN are left out. Without chosen isotopes the
        particles are returned as they are.

        Args:
            particles (list[dict]): The particles to filter.

        Returns:
            list[dict]: The kept particles, in the same order.
        """
        if not self.selected_isotopes:
            return particles
        wanted = {i['label'] for i in self.selected_isotopes}
        out = []
        for p in particles:
            counts = {k: v for k, v in (p.get('elements') or {}).items()
                      if v > 0 and k in wanted}
            if not counts:
                continue
            kept = p.copy()
            kept['elements'] = counts
            for name in _FILTERED_VALUES:
                values = p.get(name)
                if values:
                    kept[name] = {k: v for k, v in values.items() if v > 0 and k in wanted}
                elif values is not None:
                    kept[name] = {}
            out.append(kept)
        return out


_FILTERED_VALUES = ('element_mass_fg', 'particle_mass_fg',
                    'element_moles_fmol', 'particle_moles_fmol',
                    'element_diameter_nm', 'particle_diameter_nm')
"""Per-isotope values that follow the isotope filter, besides the counts."""


@contextmanager
def _no_garbage_collection():
    """Pause Python's search for unused objects while many are being made.

    Making millions of dictionaries starts that search again and again, and
    each time it goes through every particle in memory without finding
    anything to free.
    """
    was_on = gc.isenabled()
    gc.disable()
    try:
        yield
    finally:
        if was_on:
            gc.enable()


_NO_PARTICLES = []
"""Stands for a sample without particles."""


class SampleSelectorNode(_SharesParticles, WorkflowNode):
    def __init__(self, parent_window=None):
        super().__init__("Single Sample", "sample_selector")
        self.parent_window = parent_window
        self._has_input = True
        self._has_output = True
        self.input_channels = ["input"]
        self.output_channels = ["output"]
        self.selected_sample = None
        self.selected_isotopes = []
        self.sum_replicates = False
        self.replicate_samples = []
        self.insights_number = 0
        # How a dilution-factor mismatch among self.replicate_samples was
        # resolved (see tools.particle_filter.resolve_dilution_conflict),
        # made once at Accept/OK time in configure() and reused here on
        # every recompute rather than re-prompted. None when summing is off
        # or its members don't conflict.
        self.dilution_resolution = None
        self.input_data = None
        self.batch_samples = None
        self.batch_particle_data = None
        self.batch_sample_data = None
        self.batch_available_isotopes = None
        self.batch_concentration_meta = None
        self.batch_mean_signal = None

    def process_data(self, input_data):
        self.input_data = input_data
        if input_data:
            dt = input_data.get('type', 'unknown')
            if dt == 'batch_sample_list':
                self.batch_samples = input_data.get('sample_names', [])
                self.batch_particle_data = input_data.get('particle_data', [])
                self.batch_sample_data = input_data.get('data', {})
                self.batch_available_isotopes = input_data.get('available_isotopes', {})
                self.batch_concentration_meta = input_data.get('concentration_meta', {})
                self.batch_mean_signal = input_data.get('mean_signal', {})

    def _member_means(self, sample):
        """Mean signal of each isotope of one source sample, from the batch or the main window."""
        source = (self.batch_mean_signal if self.batch_particle_data is not None
                  else getattr(self.parent_window, 'sample_mean_signal', None))
        return dict((source or {}).get(sample) or {})

    def get_output_data(self):
        if self.input_data and self.input_data.get('type') != 'batch_sample_list':
            return self.input_data
        if not self.selected_sample and not (self.sum_replicates and self.replicate_samples):
            return None
        members = (self.replicate_samples
                   if self.sum_replicates and self.replicate_samples
                   else [self.selected_sample])
        total = self._count_particles(members)
        if not total:
            return None
        if self.selected_isotopes:
            filtered = self._share_particles(
                (tuple(i['label'] for i in self.selected_isotopes), tuple(members),
                 bool(self.sum_replicates)),
                self._particle_sources(members),
                lambda: self._filter(self._get_particles()))
        else:
            filtered = self._get_particles()
        name = (f"Summed: {', '.join(self.replicate_samples)}"
                if self.sum_replicates and self.replicate_samples
                else self.selected_sample)
        all_dt = {}
        sd = self._sample_data()
        if sd:
            for k, v in sd.items():
                if isinstance(v, dict):
                    all_dt[k] = v
        if self.batch_particle_data is not None:
            metas = [(self.batch_concentration_meta or {}).get(m) for m in members]
        else:
            metas = [_sample_concentration_meta(self.parent_window, m) for m in members]
        conc_meta = _combine_concentration_meta(metas, self.dilution_resolution)
        mean_signal = {m: self._member_means(m) for m in members}
        return {
            'type': 'sample_data', 'sample_name': name,
            'data_types': all_dt, 'data': sd,
            'particle_data': filtered, 'selected_isotopes': self.selected_isotopes,
            'total_particles': total, 'filtered_particles': len(filtered),
            'sum_replicates': self.sum_replicates,
            'replicate_samples': self.replicate_samples,
            'concentration_meta': {name: conc_meta},
            'mean_signal': mean_signal,
            'parent_window': self.parent_window,
        }

    def _count_particles(self, members):
        """Particles of the chosen samples before the isotope filter."""
        sources = self._particle_sources(members)
        if self.batch_particle_data is None:
            return sum(map(len, sources))
        wanted = set(members)
        return sum(1 for p in sources[0] if p.get('source_sample') in wanted)

    def _get_particles(self):
        if self.batch_particle_data is not None:
            key = self.replicate_samples if (self.sum_replicates and self.replicate_samples) else [self.selected_sample]
            wanted = set(key)
            return [p for p in self.batch_particle_data if p.get('source_sample') in wanted]
        if not hasattr(self.parent_window, 'sample_particle_data'):
            return None
        if not self.sum_replicates or not self.replicate_samples:
            return self.parent_window.sample_particle_data.get(self.selected_sample, [])
        combined = []
        for s in self.replicate_samples:
            for p in self.parent_window.sample_particle_data.get(s, []):
                pc = p.copy()
                pc.setdefault('source_sample', s)
                pc.setdefault('original_sample', s)
                combined.append(pc)
        return combined

    def _sample_data(self):
        if self.batch_sample_data:
            return self.batch_sample_data.get(self.selected_sample)
        if not self.parent_window or not self.selected_sample:
            return None
        if hasattr(self.parent_window, 'data_by_sample'):
            return self.parent_window.data_by_sample.get(self.selected_sample)
        return None

    def configure(self, parent_window):
        """Open the dialog; arrow steps apply at once and Cancel restores the starting selection."""
        samples = (self.batch_samples if self.batch_samples
                   else list(getattr(parent_window, 'sample_to_folder_map', {}).keys()))
        before = (self.selected_sample, list(self.selected_isotopes), self.sum_replicates,
                  list(self.replicate_samples), self.dilution_resolution)
        live = {'warned': False, 'applied': False}

        def on_step(dlg):
            """Apply the sample the arrows moved to, so connected plots update."""
            if not live['warned']:
                if not _warn_before_apply_changes(dlg, self):
                    return False
                live['warned'] = True
            if self._apply_selection(dlg.get_selection(), parent_window) is False:
                return False
            live['applied'] = True
            return True

        dlg = SampleSelectorDialog(
            parent_window, samples, self.selected_sample,
            self.selected_isotopes, self.sum_replicates, self.replicate_samples,
            counts=sample_particle_counts(parent_window, samples, self.batch_particle_data),
            on_step=on_step)
        result = dlg.exec()
        release_window(dlg)
        if result == QDialog.Accepted:
            if not live['warned'] and not _warn_before_apply_changes(parent_window, self):
                self._restore(before, live['applied'])
                return False
            if self._apply_selection(dlg.get_selection(), parent_window) is False:
                self._restore(before, live['applied'])
                return False
            return True
        self._restore(before, live['applied'])
        return False

    def _restore(self, before, applied):
        """Put back the selection the dialog started from, after live steps were applied."""
        if not applied:
            return
        (self.selected_sample, self.selected_isotopes, self.sum_replicates,
         self.replicate_samples, self.dilution_resolution) = before
        self.configuration_changed.emit()

    def _apply_selection(self, selection, parent_window):
        """Store a dialog selection on the node and tell the connected nodes.

        Args:
            selection (tuple): ``(sample, isotopes, summed)`` from the dialog.
            parent_window: Main window, for the dilution check of summed samples.

        Returns:
            bool: True when applied, False when nothing was selected or the
            user backed out of the dilution check.
        """
        sample, isotopes, sr = selection
        if not sample:
            return False
        if sr and isinstance(sample, list):
            if len(sample) >= 2:
                from tools.particle_filter import (
                    resolve_dilution_conflict)
                if self.batch_particle_data is not None:
                    members = [
                        (s, (self.batch_concentration_meta or {}).get(s))
                        for s in sample]
                else:
                    members = [
                        (s, _sample_concentration_meta(parent_window, s))
                        for s in sample]
                res = resolve_dilution_conflict(
                    parent_window, f"Summed: {', '.join(sample)}",
                    members)
                if res is False:
                    return False
                self.dilution_resolution = res
            else:
                self.dilution_resolution = None
            self.replicate_samples = sample
            self.selected_sample = sample[0] if sample else None
            self.sum_replicates = True
        else:
            self.selected_sample = sample
            self.replicate_samples = []
            self.sum_replicates = False
            self.dilution_resolution = None
        self.selected_isotopes = isotopes
        self.configuration_changed.emit()
        ual = _ual()
        if ual:
            ual.log_action('SAMPLE_SELECT',
                           f'Canvas node configured: {self.selected_sample}',
                           {'node': 'SampleSelector',
                            'sample': self.selected_sample,
                            'sum_replicates': self.sum_replicates,
                            'isotope_count': len(isotopes)})
        return True


class MultipleSampleSelectorNode(_SharesParticles, WorkflowNode):
    def __init__(self, parent_window=None):
        super().__init__("Multi-Sample", "multiple_sample_selector")
        self.parent_window = parent_window
        self._has_input = True
        self._has_output = True
        self.input_channels = ["input"]
        self.output_channels = ["output"]
        self.selected_samples = []
        self.sample_config = {}
        self.selected_isotopes = []
        self.sum_replicates = False
        self.insights_number = 0
        # {sum_group_name: resolution_dict} -- how a dilution-factor
        # mismatch among that group's members was resolved (see
        # tools.particle_filter.resolve_dilution_conflict), made once at
        # Accept/OK time in configure() and reused here on every recompute
        # rather than re-prompted.
        self.dilution_resolutions = {}
        self.input_data = None
        self.batch_samples = None
        self.batch_particle_data = None
        self.batch_sample_data = None
        self.batch_available_isotopes = None
        self.batch_concentration_meta = None
        self.batch_mean_signal = None

    def process_data(self, input_data):
        self.input_data = input_data
        if input_data:
            dt = input_data.get('type', 'unknown')
            if dt == 'batch_sample_list':
                self.batch_samples = input_data.get('sample_names', [])
                self.batch_particle_data = input_data.get('particle_data', [])
                self.batch_sample_data = input_data.get('data', {})
                self.batch_available_isotopes = input_data.get('available_isotopes', {})
                self.batch_concentration_meta = input_data.get('concentration_meta', {})
                self.batch_mean_signal = input_data.get('mean_signal', {})

    def _member_means(self, sample):
        """Mean signal of each isotope of one source sample, from the batch or the main window."""
        source = (self.batch_mean_signal if self.batch_particle_data is not None
                  else getattr(self.parent_window, 'sample_mean_signal', None))
        return dict((source or {}).get(sample) or {})

    def get_output_data(self):
        if self.input_data and self.input_data.get('type') != 'batch_sample_list':
            return self.input_data
        sample_config = self.sample_config
        if sample_config:
            # Defensively re-narrow to the node's current sample universe —
            # same source configure() passes into the dialog. Guards against
            # stale keys in sample_config (e.g. from a project saved before
            # the dialog-side pruning fix existed) resurfacing as phantom
            # 0-particle rows below; built as a local view rather than
            # mutating self.sample_config since this can run off the GUI
            # thread via _run_calculation_async.
            universe = set(self.batch_samples if self.batch_samples else
                          getattr(self.parent_window, 'sample_to_folder_map', {}).keys())
            if universe:
                sample_config = {s: c for s, c in sample_config.items()
                                 if s in universe}
        included = ([s for s, c in sample_config.items() if c.get('included')]
                    if sample_config else self.selected_samples)
        if not included:
            return None

        indiv, groups, names = [], {}, []
        if sample_config:
            for s in included:
                c = sample_config.get(s, {'sum_group': '', 'custom_name': s})
                g = c.get('sum_group', '')
                if not g:
                    indiv.append(s)
                    names.append(s)
                else:
                    groups.setdefault(g, []).append(s)
            for g in groups:
                names.append(g)
        else:
            names = list(included)
            indiv = list(included)

        def collect():
            """Filter the samples and label each particle with its output name."""
            held = self._raw_particles(order)
            out = []
            for s in indiv:
                self._add_individual(s, held[s], out)
            for g, ss in groups.items():
                self._add_group(g, ss, held, out)
            return out

        order = indiv + [s for ss in groups.values() for s in ss]
        total = self._count_particles(order)
        if self.selected_isotopes:
            combined = self._share_particles(
                (tuple(i['label'] for i in self.selected_isotopes), tuple(indiv),
                 tuple((g, tuple(ss)) for g, ss in groups.items())),
                self._particle_sources(order), collect)
        else:
            combined = collect()

        if not combined:
            return None

        csd, adt = {}, {}
        src = self.batch_sample_data or getattr(self.parent_window, 'data_by_sample', {})
        for s in included:
            sd = src.get(s)
            if sd:
                csd[s] = sd
                for dt, dv in sd.items():
                    if isinstance(dv, dict):
                        adt.setdefault(dt, {})
                        for el, val in dv.items():
                            adt[dt].setdefault(el, []).append(val)

        if self.batch_particle_data is not None:
            conc_src = lambda m: (self.batch_concentration_meta or {}).get(m)
        else:
            conc_src = lambda m: _sample_concentration_meta(self.parent_window, m)
        name_members = {}
        if sample_config:
            for s in included:
                c = sample_config.get(s, {'sum_group': '', 'custom_name': s})
                g = c.get('sum_group', '')
                name_members.setdefault(g or s, []).append(s)
        else:
            for s in included:
                name_members.setdefault(s, []).append(s)
        concentration_meta = {
            nm: _combine_concentration_meta(
                [conc_src(m) for m in mem], self.dilution_resolutions.get(nm))
            for nm, mem in name_members.items()
        }
        mean_signal = {s: self._member_means(s) for s in included}

        return {
            'type': 'multiple_sample_data', 'sample_names': names,
            'original_sample_names': list(included),
            'sample_config': self.sample_config or None,
            'data_types': adt, 'data': csd, 'particle_data': combined,
            'selected_isotopes': self.selected_isotopes,
            'total_particles': total, 'filtered_particles': len(combined),
            'sum_replicates': self.sum_replicates,
            'concentration_meta': concentration_meta,
            'mean_signal': mean_signal,
            'parent_window': self.parent_window,
        }

    def _count_particles(self, samples):
        """Particles of the chosen samples before the isotope filter."""
        sources = self._particle_sources(samples)
        if self.batch_particle_data is None:
            return sum(map(len, sources))
        held = Counter(p.get('source_sample') for p in sources[0])
        return sum(held[s] for s in samples)

    def _own_copies(self, particles):
        """Filtered particles that can be labelled without changing the source."""
        if self.selected_isotopes:
            return self._filter(particles)
        return [p.copy() for p in particles]

    def _add_individual(self, name, particles, out):
        """Add a sample's filtered particles under its own name."""
        for p in self._own_copies(particles):
            p['source_sample'] = name
            p.setdefault('original_sample', name)
            out.append(p)

    def _add_group(self, gname, members, held, out):
        """Add the filtered particles of summed samples under the group's name."""
        for s in members:
            for p in self._own_copies(held[s]):
                p['source_sample'] = gname
                p.setdefault('original_sample', s)
                p['sum_group'] = gname
                p['is_summed'] = True
                out.append(p)

    def _raw_particles(self, samples):
        """Unfiltered particles of each sample, reading a batch only once.

        Args:
            samples (list[str]): Sample names.

        Returns:
            dict[str, list]: The particles of each sample.
        """
        if self.batch_particle_data is None:
            return {s: list(src) for s, src in zip(samples, self._particle_sources(samples))}
        held = {s: [] for s in samples}
        for p in self.batch_particle_data:
            mine = held.get(p.get('source_sample'))
            if mine is not None:
                mine.append(p)
        return held

    def configure(self, parent_window):
        samples = (self.batch_samples if self.batch_samples
                   else list(getattr(parent_window, 'sample_to_folder_map', {}).keys()))
        dlg = MultipleSampleSelectorDialog(
            parent_window, samples, self.selected_samples,
            self.selected_isotopes, self.sample_config,
            counts=sample_particle_counts(parent_window, samples, self.batch_particle_data))
        result = dlg.exec()
        release_window(dlg)
        if result == QDialog.Accepted:
            if not _warn_before_apply_changes(parent_window, self):
                return False
            sel, iso, cfg = dlg.get_selection()
            if sel:
                groups = {}
                for s in sel:
                    g = (cfg.get(s, {}).get('sum_group') or '').strip()
                    if g:
                        groups.setdefault(g, []).append(s)
                groups = {g: names for g, names in groups.items()
                         if len(names) >= 2}
                new_resolutions = {}
                if groups:
                    from tools.particle_filter import (
                        resolve_dilution_conflict)
                    if self.batch_particle_data is not None:
                        def conc_src(m):
                            return (self.batch_concentration_meta or {}).get(m)
                    else:
                        def conc_src(m):
                            return _sample_concentration_meta(parent_window, m)
                    for gname, names in groups.items():
                        members = [(n, conc_src(n)) for n in names]
                        res = resolve_dilution_conflict(
                            parent_window, gname, members)
                        if res is False:
                            return False
                        if res is not None:
                            new_resolutions[gname] = res
                self.dilution_resolutions = new_resolutions
                self.selected_samples = sel
                self.selected_isotopes = iso
                self.sample_config = cfg
                self.configuration_changed.emit()
                return True
        return False


class BatchSampleSelectorNode(_SharesParticles, WorkflowNode):
    """Combines the samples of several main windows into one batch.

    Each window contributes a *part* (its samples, particles and means,
    labelled ``W<n> (<project>)``). When a selected window is closed, its
    last part is kept so the batch and everything downstream keep their data;
    the dialog lists it as a closed window, and it leaves the batch only when
    the user unticks or removes it. A batch reopened from a saved project is
    split back into one kept part per window in the same way.
    """

    def __init__(self, parent_window=None):
        super().__init__("Batch Windows", "batch_sample_selector")
        self.parent_window = parent_window
        self._has_output = True
        self.output_channels = ["output"]
        self.selected_windows = []
        self._saved_output_snapshot = None
        self._kept_parts = {}
        self._window_parts = {}

    @staticmethod
    def project_key(label):
        """Project name inside a window label (``W2 (B7-8)`` → ``b7-8``), or None.

        Two windows of the same project hold the same samples, so a batch may
        include only one of them. Unsaved windows (``Unnamed``) never match.
        """
        import re as _re
        m = _re.search(r"\(([^()]*)\)\s*$", str(label or ""))
        name = (m.group(1) if m else "").strip()
        if not name or name.lower() == "unnamed":
            return None
        return name.lower()

    @staticmethod
    def window_label(w):
        """Label of a window inside batch sample names, e.g. ``W2 (B7-8)``."""
        num = getattr(w, 'window_number', '?')
        fp = getattr(w, '_project_filepath', None)
        proj_name = Path(fp).stem if fp else "Unnamed"
        return f"W{num} ({proj_name})"

    @staticmethod
    def _window_part(w, before=None):
        """Samples, particles and means one live window adds to the batch.

        Args:
            w: An open main window.
            before (dict | None): The part this window gave last time. Its
                particle copies are used again when nothing changed since.

        Returns:
            dict: The part. ``taken_from`` tells what its particles were
            copied from.
        """
        lbl = BatchSampleSelectorNode.window_label(w)
        part = {'label': lbl, 'names': [], 'particles': [], 'data': {},
                'isos': {}, 'concentration_meta': {}, 'mean_signal': {}}
        if hasattr(w, 'selected_isotopes'):
            for el, il in w.selected_isotopes.items():
                part['isos'].setdefault(el, set()).update(il)
        if hasattr(w, 'data_by_sample'):
            for sn, sd in w.data_by_sample.items():
                dn = f"{sn} [{lbl}]"
                part['names'].append(dn)
                part['data'][dn] = sd
                part['concentration_meta'][dn] = _sample_concentration_meta(w, sn)
                part['mean_signal'][dn] = dict(
                    (getattr(w, 'sample_mean_signal', None) or {}).get(sn) or {})
        held = getattr(w, 'sample_particle_data', None) or {}
        names = list(getattr(w, 'data_by_sample', None) or {})
        sources = [held.get(sn) or _NO_PARTICLES for sn in names]
        key = (particles_revision(), lbl, tuple(names), tuple(map(len, sources)))
        part['taken_from'] = (key, sources)
        old_key, old_sources = (before or {}).get('taken_from') or (None, [])
        if old_key == key and all(a is b for a, b in zip(old_sources, sources)):
            part['particles'] = before['particles']
            return part
        with _no_garbage_collection():
            for sn, source in zip(names, sources):
                dn = f"{sn} [{lbl}]"
                for p in source:
                    pc = p.copy()
                    pc['source_sample'] = dn
                    pc['source_window'] = lbl
                    pc['original_sample'] = sn
                    part['particles'].append(pc)
        return part

    @staticmethod
    def split_snapshot(snap):
        """Split a saved batch output into one kept part per source window."""
        import re as _re
        parts = {}
        isos = {k: set(v) for k, v in (snap.get('available_isotopes') or {}).items()}

        def part_for(label):
            return parts.setdefault(label, {
                'label': label, 'names': [], 'particles': [], 'data': {},
                'isos': {k: set(v) for k, v in isos.items()},
                'concentration_meta': {}, 'mean_signal': {}})

        label_of = {}
        for name in snap.get('sample_names') or []:
            m = _re.search(r"\[([^\[\]]+)\]\s*$", str(name))
            label = m.group(1) if m else "Saved batch"
            label_of[name] = label
            part = part_for(label)
            part['names'].append(name)
            part['concentration_meta'][name] = (snap.get('concentration_meta') or {}).get(name)
            part['mean_signal'][name] = (snap.get('mean_signal') or {}).get(name) or {}
        for p in snap.get('particle_data') or []:
            label = p.get('source_window') or label_of.get(p.get('source_sample'), "Saved batch")
            part_for(label)['particles'].append(p)
        return parts

    @staticmethod
    def _is_open(w):
        """Whether a window is still an open main window."""
        try:
            return w in _collect_main_windows()
        except Exception:
            return False

    def _sync_closed(self):
        """Keep the data of selected windows that have been closed since."""
        if self._saved_output_snapshot and not self._kept_parts:
            self._kept_parts = self.split_snapshot(self._saved_output_snapshot)
            self._saved_output_snapshot = None
        still_open = []
        for w in self.selected_windows:
            if self._is_open(w):
                still_open.append(w)
                continue
            part = self._window_parts.pop(id(w), None)
            if part:
                part.pop('taken_from', None)
                self._kept_parts[part['label']] = part
        self.selected_windows = still_open

    def kept_parts(self):
        """Parts kept from closed windows or a saved project, by window label."""
        self._sync_closed()
        return dict(self._kept_parts)

    def has_data(self):
        """Whether the batch holds any window, open or kept."""
        return bool(self.selected_windows or self._kept_parts or self._saved_output_snapshot)

    def apply_selection(self, windows, kept_labels):
        """Use these open windows plus the kept parts named in *kept_labels*."""
        self._sync_closed()
        self.selected_windows = list(windows)
        self._kept_parts = {k: v for k, v in self._kept_parts.items() if k in set(kept_labels)}
        self._saved_output_snapshot = None
        live = {id(w) for w in self.selected_windows}
        self._window_parts = {k: v for k, v in self._window_parts.items() if k in live}

    def get_output_data(self):
        """Combined dataset of the open windows and the kept closed windows.

        Returns None when the batch holds no window at all.
        """
        self._sync_closed()
        parts = []
        live_labels = set()
        live_keys = set()
        for w in self.selected_windows:
            part = self._window_part(w, self._window_parts.get(id(w)))
            cached = dict(part)
            cached['data'] = {}
            self._window_parts[id(w)] = cached
            key = self.project_key(part['label'])
            if key is not None and key in live_keys:
                continue
            live_keys.add(key)
            live_labels.add(part['label'])
            parts.append(part)
        parts = [p for lbl, p in self._kept_parts.items()
                 if lbl not in live_labels
                 and (self.project_key(lbl) is None or self.project_key(lbl) not in live_keys)] + parts
        if not parts:
            return None
        particles = self._share_particles(
            tuple(part['label'] for part in parts), [part['particles'] for part in parts],
            lambda: [p for part in parts for p in part['particles']])
        names, data, isos = [], {}, {}
        concentration_meta, mean_signal = {}, {}
        for part in parts:
            names.extend(part['names'])
            data.update(part.get('data') or {})
            for el, il in (part.get('isos') or {}).items():
                isos.setdefault(el, set()).update(il)
            concentration_meta.update(part.get('concentration_meta') or {})
            mean_signal.update(part.get('mean_signal') or {})
        return {
            'type': 'batch_sample_list', 'sample_names': names,
            'particle_data': particles, 'data': data,
            'available_isotopes': {k: list(v) for k, v in isos.items()},
            'concentration_meta': concentration_meta,
            'mean_signal': mean_signal,
            'is_batch': True, 'source_windows': len(parts),
            'parent_window': self.parent_window,
        }

    def configure(self, parent_window):
        """Open the window selector.

        Open windows can be ticked; windows closed since they were added (or
        restored from a saved project) are listed with their kept data and
        stay in the batch until they are unticked or removed.
        """
        dlg = BatchSampleSelectorDialog(
            parent_window,
            previously_selected=self.selected_windows,
            kept_parts=self.kept_parts())
        result = dlg.exec()
        release_window(dlg)
        if result == QDialog.Accepted:
            if not _warn_before_apply_changes(parent_window, self):
                return False
            windows, kept = dlg.get_selection()
            before = (list(self.selected_windows), sorted(self._kept_parts))
            self.apply_selection(windows, kept)
            if self.has_data() or (list(self.selected_windows), sorted(self._kept_parts)) != before:
                self.configuration_changed.emit()
                return True
        return False


class TempPassThroughNode(WorkflowNode):
    """Neutral single-input, single-output relay.

    Created by "Create Temp Node" (Manage Connections) to hold a fan-out's
    sinks in place while the user swaps in a new upstream node — passes its
    input straight through unchanged. Deliberately kept single-input, with
    no configuration or merge logic of its own: any real multi-source
    combining need already has a home in a `supports_multi_input` node
    (e.g. the Particle Filter), so this stays a plain relay rather than
    becoming a second filter with its own opinions.

    Holds NO data of its own — it is pure wiring, not a data bank. Anything
    pulling its output reads the current upstream live (``get_output_data``),
    and any value pushed into it is forwarded straight on to whatever it
    feeds (``process_data`` → ``_forward``). This is what makes a source
    swap behave correctly: reconnect a different upstream and the plots
    behind the temp update to the new source instead of showing a cached
    copy of the old one, and no second copy of the particle data is kept
    alive by the temp.
    """

    def __init__(self, parent_window=None):
        super().__init__("Temp Node", "temp_pass_through")
        self.parent_window = parent_window
        self._has_input = True
        self._has_output = True
        self.input_channels = ["input"]
        self.output_channels = ["output"]
        # Set by the scene in add_node so the relay can find its own links.
        self.scene_ref = None

    def _forward(self, data):
        """Push a value straight on to every node this temp feeds."""
        scene = getattr(self, 'scene_ref', None)
        if scene is None:
            return
        for lk in list(getattr(scene, 'workflow_links', [])):
            if lk.source_node is self and hasattr(lk.sink_node, 'process_data'):
                lk.sink_node.process_data(data)

    def process_data(self, input_data):
        # Don't store — forward. A push from the upstream (e.g. after it is
        # reconfigured) flows through to the plots behind this temp.
        self._forward(input_data)

    def get_output_data(self):
        # Pull the current upstream live rather than returning a cache, so
        # the output always reflects whatever is connected right now.
        scene = getattr(self, 'scene_ref', None)
        if scene is not None:
            for lk in getattr(scene, 'workflow_links', []):
                if lk.sink_node is self:
                    return lk.get_data()
        return None


class ManageConnectionsDialog(QDialog):
    """Right-click "Manage Connections" — one checkbox per current link on
    this node, checked = keep. Everything is staged locally and only
    applied to the scene graph on OK; Cancel touches nothing. "Create Temp
    Node" is the one exception — it's a distinct, deliberate compound
    action (add a node + rewire several links) and commits immediately
    rather than waiting for OK.
    """

    def __init__(self, scene, node, parent=None):
        super().__init__(parent)
        self.scene = scene
        self.node = node
        self.setWindowTitle(f"Manage Connections — {node.title}")
        self.setModal(True)
        self.resize(380, 420)
        self.setStyleSheet(_dialog_base_style())
        _app_theme.themeChanged.connect(self._restyle_base)

        self._output_checks = {}   # WorkflowLink -> QCheckBox
        self._input_checks = {}    # WorkflowLink -> QCheckBox (multi-input only)
        self._single_input_disconnect = None  # QPushButton, if single-input
        self._single_input_link = None
        self._build()

    def _restyle_base(self):
        """Re-apply the dialog's base stylesheet after a theme switch."""
        self.setStyleSheet(_dialog_base_style())

    def _current_output_links(self):
        return [lk for lk in self.scene.workflow_links
                if lk.source_node is self.node]

    def _current_input_links(self):
        return [lk for lk in self.scene.workflow_links
                if lk.sink_node is self.node]

    #: Representative node types probed to describe a Temp Node's current
    #: connectivity in plain language (see _temp_connectivity_summary).
    #: Throwaway instances only — never added to the scene.
    _DISPLAY_CANDIDATE_TYPES = [
        ("Batch Windows", "batch_sample_selector"),
        ("Sample Selector", "sample_selector"),
        ("Multi-Sample Selector", "multiple_sample_selector"),
        ("Particle Filter", "particle_filter"),
        ("Particle Classifier", "particle_classifier"),
        ("Visualization nodes", "histogram_plot"),
    ]

    def _temp_connectivity_summary(self):
        """Human-readable description of this Temp Node's current,
        dynamically-derived connectivity (see
        EnhancedCanvasScene._check_link_allowed / _temp_real_peers).

        Reflects what's ACTUALLY wired right now, not a fixed label
        recorded when the node was created — disconnecting either side
        changes what the other side can newly accept, and a temp with
        nothing connected at all is an unconstrained blank slate.

        Returns:
            str: Multi-line plain-text summary for display.
        """
        scene = self.scene
        up = scene._temp_real_peers(self.node, 'upstream')
        down = scene._temp_real_peers(self.node, 'downstream')
        if not up and not down:
            return ("Not connected to anything yet — a blank-slate temp "
                    "node accepts any input and any output.")
        lines = [
            "Input: " + (", ".join(sorted({p.title for p in up}))
                        if up else "not connected — input slot is open"),
            "Output: " + (", ".join(sorted({p.title for p in down}))
                         if down else "not connected to anything yet"),
        ]
        if up:
            compatible = []
            for label, ntype in self._DISPLAY_CANDIDATE_TYPES:
                factory = _NODE_FACTORIES.get(ntype)
                if not factory:
                    continue
                probe = factory(None)
                if all(scene._direct_link_allowed(u, probe)[0] for u in up):
                    compatible.append(label)
            lines.append("A new output can be: "
                        + (", ".join(compatible) or "nothing, currently"))
            lines.append("Input slot is full — disconnect it to accept a "
                        "different source.")
        else:
            lines.append("A new output can be: anything, since nothing "
                        "feeds this temp yet.")
            lines.append("A new input can be: anything (input slot is open).")
        return "\n".join(lines)

    def _build(self):
        p = _app_theme.palette
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        title = QLabel(f"Manage Connections — {self.node.title}")
        title.setStyleSheet(
            f"font-size:14px; font-weight:700; color:{p.text_primary};")
        title.setWordWrap(True)
        root.addWidget(title)

        if self.node.node_type == "temp_pass_through":
            summary = QLabel(self._temp_connectivity_summary())
            summary.setWordWrap(True)
            summary.setStyleSheet(
                f"color:{p.text_secondary}; font-size:11.5px; "
                f"padding:8px; background:{p.accent_soft}; "
                f"border:1px solid {p.accent}; border-radius:6px;")
            root.addWidget(summary)

        if getattr(self.node, '_has_input', False):
            root.addWidget(self._section_label("Inputs"))
            in_links = self._current_input_links()
            if not in_links:
                root.addWidget(self._muted_label("Not connected"))
            elif getattr(self.node, 'supports_multi_input', False):
                row = QHBoxLayout()
                sel_btn = QPushButton("Select all inputs")
                sel_btn.clicked.connect(
                    lambda: self._toggle_all(self._input_checks))
                row.addWidget(sel_btn)
                row.addStretch()
                root.addLayout(row)
                for lk in in_links:
                    cb = QCheckBox(lk.source_node.title)
                    cb.setChecked(True)
                    self._input_checks[lk] = cb
                    root.addWidget(cb)
            else:
                lk = in_links[0]
                self._single_input_link = lk
                row = QHBoxLayout()
                row.addWidget(QLabel(f"Connected to {lk.source_node.title}"), 1)
                dbtn = QPushButton("Disconnect")
                dbtn.setCheckable(True)
                dbtn.toggled.connect(
                    lambda checked, b=dbtn: b.setText(
                        "Will disconnect on OK" if checked else "Disconnect"))
                row.addWidget(dbtn)
                self._single_input_disconnect = dbtn
                root.addLayout(row)

        if getattr(self.node, '_has_output', False):
            root.addWidget(self._section_label("Outputs"))
            out_links = self._current_output_links()
            if not out_links:
                root.addWidget(self._muted_label("Not connected to anything"))
            else:
                row = QHBoxLayout()
                sel_btn = QPushButton("Select all outputs")
                sel_btn.clicked.connect(
                    lambda: self._toggle_all(self._output_checks))
                row.addWidget(sel_btn)
                row.addStretch()
                # No "Create Temp Node" on a temp node itself — chaining pure
                # relays (temp → temp) adds no capability and only costs
                # performance, so temp-of-temp is disallowed by construction.
                if self.node.node_type != "temp_pass_through":
                    temp_btn = QPushButton("Create Temp Node")
                    temp_btn.setToolTip(
                        "Inserts a new pass-through node between here and the "
                        "checked outputs, right now — this doesn't wait for OK.")
                    temp_btn.clicked.connect(self._create_temp_node)
                    row.addWidget(temp_btn)
                root.addLayout(row)
                for lk in out_links:
                    cb = QCheckBox(lk.sink_node.title)
                    cb.setChecked(True)
                    self._output_checks[lk] = cb
                    root.addWidget(cb)

        hint = QLabel(
            "Checked = stays connected. Uncheck a row and press OK to "
            "disconnect it.")
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color:{p.text_muted}; font-size:11px;")
        root.addWidget(hint)
        root.addStretch()

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._apply_and_accept)
        bb.rejected.connect(self.reject)
        root.addWidget(bb)

    @staticmethod
    def _section_label(text):
        p = _app_theme.palette
        lbl = QLabel(text)
        lbl.setStyleSheet(
            f"font-size:12px; font-weight:700; color:{p.text_secondary}; "
            f"margin-top:6px;")
        return lbl

    @staticmethod
    def _muted_label(text):
        p = _app_theme.palette
        lbl = QLabel(text)
        lbl.setStyleSheet(
            f"color:{p.text_muted}; font-size:12px; font-style:italic;")
        return lbl

    def _toggle_all(self, checks):
        if not checks:
            return
        all_checked = all(cb.isChecked() for cb in checks.values())
        for cb in checks.values():
            cb.setChecked(not all_checked)

    def _create_temp_node(self):
        """Insert a TempPassThroughNode between this node and the checked
        outputs. Commits immediately (see class docstring) and closes the
        dialog, since the graph shape just changed underneath it.
        """
        selected = [lk for lk, cb in self._output_checks.items()
                   if cb.isChecked()
                   and lk.sink_node.node_type != "temp_pass_through"]
        if not selected:
            return
        pos = self.node.position + QPointF(DS.NODE_W + 60, 0)
        parent_window = (getattr(self.node, 'parent_window', None)
                         or getattr(self.scene, 'parent_window', None))
        temp = TempPassThroughNode(parent_window)
        # No family/type is pinned on the temp itself: a fresh temp with
        # nothing wired to it yet is a blank slate, so this very first link
        # (source -> temp) is always allowed regardless of what family the
        # source is (see EnhancedCanvasScene._check_link_allowed). The
        # temp's effective connectivity is derived dynamically from there on.
        self.scene.add_node(temp, pos)
        src_ch = selected[0].source_channel

        # Rewire with data flow suppressed: a single-input sink must lose its
        # direct link before it can take the temp's (cardinality), and the
        # brief orphan state would otherwise clear+blank the sink. One push
        # through the temp at the end repopulates every sink exactly once.
        prev_suppress = getattr(self.scene, '_suppress_data_flow', False)
        self.scene._suppress_data_flow = True
        src_to_temp = None
        try:
            src_to_temp = self.scene.add_link(self.node, src_ch, temp, "input")
            if src_to_temp is None:
                # Couldn't wire the source into the temp — abort without ever
                # deleting a direct link (never remove a connection before its
                # replacement is confirmed in place).
                ni = self.scene.node_items.get(temp)
                if ni:
                    self.scene.delete_node(ni)
                return
            for lk in selected:
                sink_node, sink_ch = lk.sink_node, lk.sink_channel
                li = self.scene.link_items.get(lk)
                if li:
                    self.scene.delete_link(li)
                if self.scene.add_link(
                        temp, "output", sink_node, sink_ch) is None:
                    # Replacement failed — put the direct link back so this
                    # sink isn't left orphaned.
                    self.scene.add_link(self.node, src_ch, sink_node, sink_ch)
        finally:
            self.scene._suppress_data_flow = prev_suppress
        # Push the source's data through the temp to every sink, once.
        if src_to_temp is not None:
            self.scene._trigger_data_flow(src_to_temp)
        self.accept()

    def _apply_and_accept(self):
        for lk, cb in self._output_checks.items():
            if not cb.isChecked():
                li = self.scene.link_items.get(lk)
                if li:
                    self.scene.delete_link(li)
        for lk, cb in self._input_checks.items():
            if not cb.isChecked():
                li = self.scene.link_items.get(lk)
                if li:
                    self.scene.delete_link(li)
        if (self._single_input_disconnect is not None
                and self._single_input_disconnect.isChecked()
                and self._single_input_link is not None):
            li = self.scene.link_items.get(self._single_input_link)
            if li:
                self.scene.delete_link(li)
        self.accept()


class BatchSampleSelectorDialog(QDialog):
    """Pick the windows of a batch.

    Open windows are listed with a checkbox. Windows that were in the batch
    and have been closed (or come from a saved project) are listed after them
    as "window closed · data kept", ticked, with a Remove button; their data
    stays in the batch until they are unticked or removed.
    """

    def __init__(self, parent_window, previously_selected=None, kept_parts=None):
        super().__init__(parent_window)
        self.setWindowTitle("Batch Window Selector")
        self.setModal(True)
        self.resize(900, 600)
        self.setStyleSheet(_dialog_base_style())
        _app_theme.themeChanged.connect(self._restyle_base)

        self.parent_window = parent_window
        self.previously_selected = previously_selected or []
        self.kept_parts = dict(kept_parts or {})
        self.all_windows = _collect_main_windows()
        self.window_checkboxes = []
        self.kept_checkboxes = {}
        self.kept_rows = {}
        self._build()

    def _restyle_base(self):
        """Re-apply the dialog's base stylesheet after a theme switch."""
        self.setStyleSheet(_dialog_base_style())

    @staticmethod
    def _part_counts(part):
        return len(part.get('names') or []), len(part.get('particles') or [])

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(16)
        layout.setContentsMargins(20, 20, 20, 20)

        p = _app_theme.palette
        hdr = QLabel("Select Windows to Include")
        hdr.setStyleSheet(f"font-size: 18px; font-weight: bold; color: {p.text_primary};")
        layout.addWidget(hdr)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("QScrollArea { background: transparent; }")
        scroll.viewport().setAutoFillBackground(False)

        sw = QWidget()
        sw.setObjectName("batchWindowList")
        sw.setStyleSheet(
            f"#batchWindowList {{ background: transparent; }}"
            f" QCheckBox {{ color: {p.text_primary}; }}")
        sl = QVBoxLayout(sw)
        sl.setSpacing(8)
        sl.setContentsMargins(12, 12, 12, 12)

        for w in self.all_windows:
            sc = len(getattr(w, 'data_by_sample', {}))
            pc = sum(len(p) for p in getattr(w, 'sample_particle_data', {}).values())
            num = getattr(w, 'window_number', '?')
            fp = getattr(w, '_project_filepath', None)
            proj_name = Path(fp).stem if fp else "Unnamed"
            label = f"Window {num} ({proj_name})  —  {sc} samples, {pc:,} particles"

            cb = QCheckBox(label)
            cb.setChecked(w in self.previously_selected)
            cb.window_ref = w
            cb.project_key = BatchSampleSelectorNode.project_key(
                BatchSampleSelectorNode.window_label(w))
            cb.stateChanged.connect(lambda _st, c=cb: self._on_ticked(c))
            cb.stateChanged.connect(self._preview)
            sl.addWidget(cb)
            self.window_checkboxes.append(cb)

        for lbl, part in self.kept_parts.items():
            ns, npart = self._part_counts(part)
            row = QFrame()
            row.setStyleSheet(
                f"QFrame {{ background:{p.accent_soft}; border:1px solid {p.border};"
                f" border-radius:6px; }}")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(8, 4, 8, 4)
            col = QVBoxLayout()
            col.setSpacing(0)
            cb = QCheckBox(f"Window {lbl[1:]}  —  {ns} samples, {npart:,} particles"
                           if lbl.startswith("W") else f"{lbl}  —  {ns} samples, {npart:,} particles")
            cb.setChecked(True)
            cb.setStyleSheet("QCheckBox { background:transparent; border:none; }")
            cb.project_key = BatchSampleSelectorNode.project_key(lbl)
            cb.stateChanged.connect(lambda _st, c=cb: self._on_ticked(c))
            cb.stateChanged.connect(self._preview)
            note = QLabel("window closed · data kept in the batch · untick or remove to drop it")
            note.setStyleSheet(
                f"background:transparent; border:none; color:{p.text_secondary}; font-size:11px;")
            col.addWidget(cb)
            col.addWidget(note)
            rl.addLayout(col, 1)
            rm = QPushButton("Remove")
            rm.setToolTip("Remove this closed window's data from the batch")
            rm.clicked.connect(lambda _=False, k=lbl: self._remove_kept(k))
            rl.addWidget(rm)
            sl.addWidget(row)
            self.kept_checkboxes[lbl] = cb
            self.kept_rows[lbl] = row

        sl.addStretch()
        scroll.setWidget(sw)
        layout.addWidget(scroll)

        self.preview_label = QLabel("No windows selected")
        self.preview_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.preview_label)
        self._resolve_initial_duplicates()
        self._mark_duplicates()
        self._preview()

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addWidget(bb)

    def _all_checkboxes(self):
        return list(self.window_checkboxes) + list(self.kept_checkboxes.values())

    def _on_ticked(self, cb):
        """Ticking a window unticks the other windows of the same project.

        The same project opened twice (or kept and reopened) holds the same
        samples, so only one of them can be in the batch.
        """
        if not cb.isChecked() or cb.project_key is None:
            return
        for other in self._all_checkboxes():
            if other is not cb and other.project_key == cb.project_key and other.isChecked():
                other.blockSignals(True)
                other.setChecked(False)
                other.blockSignals(False)

    def _mark_duplicates(self):
        """Tooltip on windows that share a project with another listed window."""
        by_key = {}
        for cb in self._all_checkboxes():
            if cb.project_key is not None:
                by_key.setdefault(cb.project_key, []).append(cb)
        for group in by_key.values():
            for cb in group:
                cb.setToolTip(
                    "Same project as another window in this list: only one of them "
                    "can be included, ticking one unticks the others."
                    if len(group) > 1 else "")

    def _resolve_initial_duplicates(self):
        """If two windows of one project start ticked, keep the open one."""
        seen = set()
        for cb in self._all_checkboxes():
            if not cb.isChecked() or cb.project_key is None:
                continue
            if cb.project_key in seen:
                cb.blockSignals(True)
                cb.setChecked(False)
                cb.blockSignals(False)
            seen.add(cb.project_key)

    def _remove_kept(self, label):
        """Drop a closed window from the list; it leaves the batch on OK."""
        row = self.kept_rows.pop(label, None)
        self.kept_checkboxes.pop(label, None)
        if row is not None:
            row.hide()
            row.deleteLater()
        self._preview()

    def _preview(self):
        p = _app_theme.palette
        sel = [cb for cb in self.window_checkboxes if cb.isChecked()]
        kept = [k for k, cb in self.kept_checkboxes.items() if cb.isChecked()]
        if not sel and not kept:
            self.preview_label.setText("No windows selected")
            self.preview_label.setStyleSheet(
                f"padding:12px; background:{p.bg_tertiary}; border:1px solid {p.border};"
                f" border-radius:6px; color:{p.text_secondary}; font-weight:600;")
            return
        ts = sum(len(getattr(cb.window_ref, 'data_by_sample', {})) for cb in sel)
        tp = sum(sum(len(p2) for p2 in getattr(cb.window_ref, 'sample_particle_data', {}).values())
                 for cb in sel)
        for k in kept:
            ns, npart = self._part_counts(self.kept_parts[k])
            ts += ns
            tp += npart
        self.preview_label.setText(
            f"{len(sel) + len(kept)} window(s)  •  {ts} samples  •  {tp:,} particles")
        self.preview_label.setStyleSheet(
            f"padding:12px; background:{p.accent_soft}; border:1px solid {p.accent};"
            f" border-radius:6px; color:{p.text_primary}; font-weight:bold;")

    def get_selection(self):
        """Return ``(open windows ticked, labels of kept windows still ticked)``."""
        windows = [cb.window_ref for cb in self.window_checkboxes if cb.isChecked()]
        kept = [k for k, cb in self.kept_checkboxes.items() if cb.isChecked()]
        return windows, kept

class _CalculationWorker(QThread):
    """Runs a node's ``get_output_data()`` off the GUI thread.

    The Single- and Multi-Sample selector nodes filter and combine the raw
    particle data when their selection is confirmed (the OK button). On large
    datasets this can take a noticeable amount of time. Doing it here keeps the
    canvas responsive instead of freezing while the calculation runs.

    The ``finished_ok`` / ``failed`` signals are emitted from the worker thread
    but, because the receiving node lives on the GUI thread, Qt delivers them
    back on the GUI thread — so the slots are free to touch the scene/UI.
    """

    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, compute_fn, parent=None):
        super().__init__(parent)
        self._compute_fn = compute_fn

    def run(self):
        """Execute the calculation and report the result via a signal."""
        try:
            result = self._compute_fn()
        except Exception as exc:
            _itk_log.exception("Handled exception in run")
            self.failed.emit(str(exc))
            return
        self.finished_ok.emit(result)


class _StatusNodeMixin:
    """Adds status badge rendering to icon nodes."""

    def _status_text(self):
        return ""

    def _status_color(self):
        return DS.TEXT_SECONDARY

    def _is_calc_busy(self):
        """Return True while a background calculation is running.

        Returns:
            bool: Whether at least one worker thread is still active.
        """
        return bool(getattr(self, "_calc_workers", None))

    def _run_calculation_async(self):
        """Compute this node's output in a background thread, then push the
        result to every connected sink.

        Replaces the old synchronous loop (which called ``get_output_data()``
        directly on the GUI thread) so the canvas stays responsive while the
        calculation runs.
        """
        s = self.scene()
        if not s:
            self._finish_refresh()
            return
        has_sink = any(lk.source_node == self.workflow_node
                       for lk in s.workflow_links)
        if not has_sink:
            self._finish_refresh()
            return

        if not hasattr(self, "_calc_workers"):
            self._calc_workers = set()

        worker = _CalculationWorker(self.workflow_node.get_output_data)
        self._calc_workers.add(worker)
        worker.finished_ok.connect(self._on_calc_done)
        worker.failed.connect(self._on_calc_failed)
        worker.finished.connect(self._cleanup_finished_worker)

        self.update()
        worker.start()

    def _on_calc_done(self, result):
        """Deliver the freshly computed output to every connected sink.

        Runs back on the GUI thread, so calling ``process_data`` here is safe.
        """
        s = self.scene()
        if s:
            for lk in s.workflow_links:
                if lk.source_node == self.workflow_node:
                    try:
                        if hasattr(lk.sink_node, "process_data"):
                            lk.sink_node.process_data(result)
                    except Exception as exc:
                        _itk_log.exception("Handled exception in _on_calc_done")
                        _itk_log.error(f"Data flow error: {exc}")
        self.update()
        self._finish_refresh()

    def _finish_refresh(self):
        """Report the end of a canvas refresh calculation to whoever asked for it."""
        callback = getattr(self, "_after_calc", None)
        if callback is not None:
            self._after_calc = None
            callback(self)

    def _on_calc_failed(self, message):
        """Handle a failed background calculation.

        Args:
            message (str): Error text from the worker thread.
        """
        _itk_log.error(f"Calculation error: {message}")
        self.update()
        self._finish_refresh()

    def _cleanup_finished_worker(self):
        """Release the worker that just finished, on the GUI thread.

        Connected as a method of the node item, so Qt runs it on the GUI
        thread. A lambda would run on the worker's own thread and could drop
        the last reference to the thread from inside it, which aborts the
        application. The short wait covers the moment between the finished
        signal and the thread's actual end.
        """
        worker = self.sender()
        if worker is None:
            return
        worker.wait(2000)
        self._cleanup_worker(worker)

    def _cleanup_worker(self, worker):
        """Drop a finished worker so it can be garbage-collected."""
        workers = getattr(self, "_calc_workers", None)
        if workers is not None:
            workers.discard(worker)
        worker.deleteLater()
        self.update()


class SampleSelectorNodeItem(NodeItem, _StatusNodeMixin):
    """Single beaker icon."""
    def __init__(self, wf, pw=None):
        super().__init__(wf)
        self.parent_window = pw
        wf.configuration_changed.connect(self.update)
        wf.configuration_changed.connect(self._trigger)
        self.setAcceptHoverEvents(True)
        self._hovered = False

        self._tooltip_widget = ModernNodeTooltip()
        self._tooltip_widget.hide()

        self.hover_timer = QTimer()
        self.hover_timer.setSingleShot(True)
        self.hover_timer.timeout.connect(self._show_tooltip)
        self.hover_pos = None

    def paint(self, painter, option, widget=None):
        wf = self.workflow_node
        badge, bc = "", None
        if wf.selected_sample or (wf.sum_replicates and wf.replicate_samples):
            badge, bc = "✓", DS.SUCCESS
        elif wf.input_data:
            badge, bc = "⟳", DS.PURPLE
        else:
            badge, bc = "!", DS.ERROR

        if self._hovered:
            glow_color = QColor("#6366F1")
            for i in range(18, 0, -1):
                glow_color.setAlpha(int(120 * (1 - i / 18)))
                painter.setPen(QPen(glow_color, i * 1.2))
                painter.setBrush(Qt.NoBrush)
                painter.drawEllipse(self.boundingRect().center(), i * 2.2, i * 2.2)

        if self._is_calc_busy():
            badge, bc = "⏳", DS.WARNING

        self.paint_icon_node(
            painter, ("#6366F1", "#4338CA"),
            "fa6s.flask", "Sample",
            badge, bc,
        )
        self.paint_number_badge(painter, getattr(wf, "insights_number", 0))

    def _trigger(self):
        """Run the node calculation in a background thread on (re)configure."""
        self._run_calculation_async()

    def configure_node(self):
        if self.parent_window:
            self.workflow_node.configure(self.parent_window)
            self.refresh_attention()

    def samples_used(self):
        """Samples whose results this node shows.

        Returns:
            set | None: Sample names, or None when it takes them from a batch.
        """
        wf = self.workflow_node
        if wf.batch_particle_data is not None:
            return None
        if wf.sum_replicates and wf.replicate_samples:
            return set(wf.replicate_samples)
        return {wf.selected_sample} if wf.selected_sample else set()

    def needs_attention(self):
        """Pulse when the node's sample (or one of its replicates) is gone from the project.

        A node with no sample yet does not pulse: it reads the newest data
        as soon as it is set up.

        Returns:
            bool: Whether the node should be opened.
        """
        wf = self.workflow_node
        if not (wf.selected_sample or (wf.sum_replicates and wf.replicate_samples)):
            return False
        available = _node_available_samples(self.parent_window, wf)
        if available is None:
            return False
        wanted = list(wf.replicate_samples) if (wf.sum_replicates and wf.replicate_samples) \
            else [wf.selected_sample]
        return any(s not in available for s in wanted)

    def _build_tooltip_lines(self):
        wf = self.workflow_node
        lines = ["Single Sample"]
        if wf.selected_sample:
            lines.append(f"Sample: {wf.selected_sample}")
            if wf.sum_replicates and wf.replicate_samples:
                lines.append(f"Replicates: {', '.join(wf.replicate_samples)}")
            if wf.selected_isotopes:
                lines.append(f"Isotopes: {', '.join(i['label'] if isinstance(i, dict) else str(i) for i in wf.selected_isotopes)}")


        else:
            lines.append("Status: Not configured")
        return lines

    def _show_tooltip(self):
        if not self.isUnderMouse() or self.hover_pos is None:
            return
        lines = self._build_tooltip_lines()
        self._tooltip_widget.set_content(lines, accent_color="#6366F1")
        pos = self.hover_pos
        tw = self._tooltip_widget
        x = pos.x() + 14
        y = pos.y() - tw.height() - 8
        screen = (QApplication.screenAt(pos) or QApplication.primaryScreen()).availableGeometry()
        if x + tw.width() > screen.right():
            x = pos.x() - tw.width() - 14
        if y < screen.top():
            y = pos.y() + 20
        tw.move(int(x), int(y))
        tw.show()
        tw.raise_()

    def hoverEnterEvent(self, event):
        super().hoverEnterEvent(event)
        self._hovered = True
        self.hover_pos = event.screenPos()
        self.hover_timer.start(400)
        self.update()

    def hoverMoveEvent(self, event):
        super().hoverMoveEvent(event)
        self.hover_pos = event.screenPos()
        if not self._tooltip_widget.isVisible():
            self.hover_timer.start(400)

    def hoverLeaveEvent(self, event):
        self.hover_timer.stop()
        self._tooltip_widget.hide()
        self._hovered = False
        super().hoverLeaveEvent(event)
        self.hover_pos = None
        self.update()


class ModernNodeTooltip(QWidget):
    """Custom floating tooltip with glow effect."""
    def __init__(self, parent=None):
        super().__init__(parent, Qt.ToolTip | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self._lines = []
        self._accent = QColor("#8B5CF6")

    def set_content(self, lines, accent_color=None):
        self._lines = lines
        if accent_color:
            self._accent = QColor(accent_color)
        self._recompute_size()
        self.update()

    def _recompute_size(self):
        fm = QFontMetrics(self._body_font())
        title_fm = QFontMetrics(self._title_font())
        max_w = 0
        for i, line in enumerate(self._lines):
            f = title_fm if i == 0 else fm
            max_w = max(max_w, QFontMetrics(f).horizontalAdvance(line))
        pad_x, pad_y = 18, 14
        line_h = fm.height()
        title_h = title_fm.height()
        total_h = pad_y * 2 + title_h + 6
        if len(self._lines) > 1:
            total_h += (len(self._lines) - 1) * (line_h + 4)
        self.setFixedSize(max_w + pad_x * 2, total_h + 6)

    def _title_font(self):
        f = QFont()
        f.setPixelSize(12)
        f.setWeight(QFont.Bold)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 0.8)
        return f

    def _body_font(self):
        f = QFont()
        f.setPixelSize(11)
        return f

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        w, h = self.width(), self.height()
        glow_margin = 6
        rect = QRectF(glow_margin, glow_margin, w - glow_margin * 2, h - glow_margin * 2)

        accent = self._accent
        for i in range(glow_margin, 0, -1):
            glow = QColor(accent)
            glow.setAlpha(int(60 * (1 - i / glow_margin)))
            p.setPen(Qt.NoPen)
            p.setBrush(Qt.NoBrush)
            pen = QPen(glow, i * 1.5)
            p.setPen(pen)
            p.drawRoundedRect(rect.adjusted(-i, -i, i, i), 10 + i, 10 + i)

        bg = QColor(15, 10, 30, 230)
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(rect, 10, 10)

        bar_grad = QLinearGradient(rect.left(), rect.top(), rect.right(), rect.top())
        bar_grad.setColorAt(0, QColor(accent.red(), accent.green(), accent.blue(), 200))
        bar_grad.setColorAt(1, QColor(accent.red(), accent.green(), accent.blue(), 0))
        p.setBrush(bar_grad)
        bar_rect = QRectF(rect.left(), rect.top(), rect.width(), 3)
        p.drawRect(bar_rect)

        border_color = QColor(accent)
        border_color.setAlpha(160)
        p.setPen(QPen(border_color, 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(rect, 10, 10)

        pad_x, pad_y = 18, 14
        x = int(rect.left()) + pad_x
        y = int(rect.top()) + pad_y

        for i, line in enumerate(self._lines):
            if i == 0:
                p.setFont(self._title_font())
                p.setPen(QColor(accent))
                p.drawText(x, y + QFontMetrics(self._title_font()).ascent(), line)
                y += QFontMetrics(self._title_font()).height() + 2
                sep_color = QColor(accent)
                sep_color.setAlpha(60)
                p.setPen(QPen(sep_color, 1))
                p.drawLine(x, y + 2, int(rect.right()) - pad_x, y + 2)
                y += 8
            else:
                p.setFont(self._body_font())
                fm = QFontMetrics(self._body_font())
                if ": " in line:
                    label, val = line.split(": ", 1)
                    p.setPen(QColor(180, 170, 210))
                    p.drawText(x, y + fm.ascent(), label + ": ")
                    label_w = fm.horizontalAdvance(label + ": ")
                    p.setPen(QColor(230, 225, 255))
                    p.drawText(x + label_w, y + fm.ascent(), val)
                else:
                    p.setPen(QColor(200, 195, 230))
                    p.drawText(x, y + fm.ascent(), line)
                y += fm.height() + 4

        p.end()


class FigurePreviewPopup(QWidget):
    """Small framed thumbnail preview of a node's figure, shown on hover.

    Styled like the figure cards in the spread prototype: a compact white card
    with rounded corners, a soft drop shadow and the plot tucked inside.
    """

    _PAD = 13
    _INNER = 7
    _WIDTH = 190
    _RADIUS = 12

    def __init__(self, parent=None):
        super().__init__(parent, Qt.ToolTip | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self._pm = None
        self._accent = QColor("#38BDF8")

    def set_pixmap(self, pm, accent=None):
        """Set the preview thumbnail and resize the card to fit it."""
        if accent:
            self._accent = QColor(accent)
        if pm is not None and not pm.isNull():
            self._pm = pm.scaledToWidth(self._WIDTH, Qt.SmoothTransformation)
            card_w = self._pm.width() + self._INNER * 2
            card_h = self._pm.height() + self._INNER * 2
            self.setFixedSize(card_w + self._PAD * 2, card_h + self._PAD * 2)
        else:
            self._pm = None
        self.update()

    def paintEvent(self, event):
        """Paint a soft-shadowed white card with the figure thumbnail inside."""
        if self._pm is None or self._pm.isNull():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        pad = self._PAD
        card = QRectF(pad, pad, self.width() - pad * 2, self.height() - pad * 2)
        r = self._RADIUS

        p.setPen(Qt.NoPen)
        for i in range(10, 0, -1):
            p.setBrush(QColor(0, 0, 0, 7))
            p.drawRoundedRect(card.adjusted(-i, -i + 1, i, i + 3), r + i, r + i)

        p.setBrush(QColor(255, 255, 255))
        p.drawRoundedRect(card, r, r)

        inner = card.adjusted(self._INNER, self._INNER, -self._INNER, -self._INNER)
        clip = QPainterPath()
        clip.addRoundedRect(inner, 6, 6)
        p.save()
        p.setClipPath(clip)
        p.drawPixmap(inner.toRect(), self._pm)
        p.restore()

        p.setPen(QPen(QColor(226, 230, 238), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(card, r, r)
        p.end()


class _FanCardItem(QGraphicsObject):
    """One animated figure card in the hover fan (rotates/scales into place)."""

    selected = Signal(object)
    killed = Signal(object)

    def __init__(self, view, accent, pm):
        super().__init__()
        self.view = view
        self._accent = QColor(accent)
        self._pm = pm
        self.w = pm.width() + 12
        self.h = pm.height() + 12
        self.setOpacity(0.0)
        self.setScale(0.55)
        self.setZValue(1)
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.PointingHandCursor)
        self._x_rect = QRectF(self.w / 2 - 24, -self.h / 2 + 6, 19, 19)
        self._seq = None
        self._hover_anim = None
        self._base_scale = 1.0
        self._base_z = 1

    def boundingRect(self):
        return QRectF(-self.w / 2 - 2, -self.h / 2 - 2, self.w + 4, self.h + 4)

    def paint(self, p, opt, widget=None):
        """Draw the white card, the clipped plot image, the accent border and
        the corner close (✕) button."""
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        rect = QRectF(-self.w / 2, -self.h / 2, self.w, self.h)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255))
        p.drawRoundedRect(rect, 10, 10)
        inner = rect.adjusted(6, 6, -6, -6)
        clip = QPainterPath()
        clip.addRoundedRect(inner, 6, 6)
        p.save()
        p.setClipPath(clip)
        p.drawPixmap(inner.toRect(), self._pm)
        p.restore()
        bc = QColor(self._accent)
        bc.setAlpha(170)
        p.setPen(QPen(bc, 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(rect, 10, 10)
        xr = self._x_rect
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 140))
        p.drawEllipse(xr)
        p.setPen(QPen(QColor(255, 255, 255), 1.6))
        p.drawLine(QPointF(xr.left() + 6, xr.top() + 6), QPointF(xr.right() - 6, xr.bottom() - 6))
        p.drawLine(QPointF(xr.right() - 6, xr.top() + 6), QPointF(xr.left() + 6, xr.bottom() - 6))

    def mousePressEvent(self, event):
        """Emit ``killed`` when the ✕ is clicked, otherwise ``selected``."""
        if self._x_rect.contains(event.pos()):
            self.killed.emit(self.view)
        else:
            self.selected.emit(self.view)
        event.accept()

    def hoverEnterEvent(self, event):
        self.setZValue(100)
        self._scale_to(self._base_scale * 1.14)
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):
        self.setZValue(self._base_z)
        self._scale_to(self._base_scale)
        super().hoverLeaveEvent(event)

    def _scale_to(self, scale):
        """Animate the card to ``scale`` (used for the hover pop)."""
        a = QPropertyAnimation(self, b"scale")
        a.setDuration(140)
        a.setEndValue(float(scale))
        a.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim = a
        a.start()

    def animate_to(self, pos, rot, scale, opac, delay, dur=440):
        """Animate position, rotation, scale and opacity together (after an
        optional stagger ``delay``) to fan the card into place."""
        self._base_scale = float(scale)
        if self._seq:
            self._seq.stop()
        grp = QParallelAnimationGroup()
        for prop, end in ((b"pos", pos), (b"rotation", float(rot)),
                          (b"scale", float(scale)), (b"opacity", float(opac))):
            an = QPropertyAnimation(self, prop)
            an.setDuration(dur)
            an.setEndValue(end)
            an.setEasingCurve(QEasingCurve.Type.OutCubic)
            grp.addAnimation(an)
        if delay > 0:
            seq = QSequentialAnimationGroup()
            seq.addAnimation(QPauseAnimation(int(delay)))
            seq.addAnimation(grp)
            self._seq = seq
        else:
            self._seq = grp
        self._seq.start()


class FigureFanPopup(QWidget):
    """Hover fan of a node's open figures: spread, animated cards you pick/kill.

    Mirrors the spread prototype: cards emerge from a pivot near the node and
    fan out (rotation + scale + fade), staggered.
    """

    select_figure = Signal(object)
    close_figure = Signal(object)

    ANGLE = 110.0
    DISTANCE = 80.0
    STAGGER = 110

    def __init__(self, parent=None):
        super().__init__(parent, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self._gview = QGraphicsView(self)
        self._gview.setFrameShape(QFrame.NoFrame)
        self._gview.setStyleSheet("background: transparent; border: none;")
        self._gview.setRenderHint(QPainter.Antialiasing)
        self._gview.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._gview.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._gview.setAttribute(Qt.WA_TranslucentBackground)
        self._gview.viewport().setAttribute(Qt.WA_TranslucentBackground)
        self._scene = QGraphicsScene(self)
        self._gview.setScene(self._scene)
        self._gview.viewport().installEventFilter(self)
        self._cards = []
        self.on_enter = None
        self.on_leave = None

    def eventFilter(self, obj, event):
        """Forward viewport enter/leave to the on_enter/on_leave callbacks."""
        if obj is self._gview.viewport():
            if event.type() == QEvent.Type.Enter and self.on_enter:
                self.on_enter()
            elif event.type() == QEvent.Type.Leave and self.on_leave:
                self.on_leave()
        return False

    def has_cards(self):
        """True if the fan currently holds any figure cards."""
        return bool(self._cards)

    def _placeholder_pixmap(self, w, idx, accent):
        """A neutral 'Figure N' card image for a restored figure with no thumbnail."""
        h = int(w * 0.72)
        pm = QPixmap(w, h)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(245, 247, 250))
        p.drawRoundedRect(0, 0, w, h, 8, 8)
        ac = QColor(accent)
        ac.setAlpha(70)
        p.setPen(QPen(ac, 1.4))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(1, 1, w - 2, h - 2, 8, 8)
        p.setPen(QColor(120, 130, 145))
        f = QFont(DS.FONT_FAMILY)
        f.setPixelSize(max(11, int(w * 0.1)))
        f.setBold(True)
        p.setFont(f)
        p.drawText(QRectF(0, 0, w, h), Qt.AlignCenter, f"Figure {idx}")
        p.end()
        return pm

    def set_views(self, views, accent, zoom=1.0):
        """Build one card per figure view and fan them out around a pivot.

        Cards are sized to the canvas zoom, laid out along an arc of ``ANGLE``
        degrees at radius ``DISTANCE`` and animated into place with a per-card
        ``STAGGER`` delay.
        """
        import math
        for c in self._cards:
            try:
                self._scene.removeItem(c)
            except Exception:
                pass
        self._cards = []
        z = max(0.65, min(1.6, zoom))
        thumb_w = int(150 * z)
        data = []
        for idx, v in enumerate(views, 1):
            pm = getattr(v, 'thumbnail', None)
            if pm is None or pm.isNull():
                spm = self._placeholder_pixmap(thumb_w, idx, accent)
            else:
                spm = pm.scaledToWidth(thumb_w, Qt.SmoothTransformation)
            data.append((v, spm))
        n = len(data)
        if n == 0:
            self.setFixedSize(1, 1)
            return
        cw = data[0][1].width() + 12
        ch = data[0][1].height() + 12
        R = self.DISTANCE * z
        half = math.radians(self.ANGLE / 2.0)
        span_w = 2.0 * (R * math.sin(half)) + cw + 40
        W = int(max(cw + 50, span_w))
        H = int(R + ch + 44)
        self.setFixedSize(W, H)
        self._gview.setGeometry(0, 0, W, H)
        self._scene.setSceneRect(0, 0, W, H)
        pivot = QPointF(W / 2.0, H - ch / 2.0 - 10)
        for i, (v, spm) in enumerate(data):
            card = _FanCardItem(v, accent, spm)
            card.selected.connect(self.select_figure)
            card.killed.connect(self.close_figure)
            self._scene.addItem(card)
            card.setPos(pivot)
            self._cards.append(card)
            t = 0.0 if n == 1 else (i - (n - 1) / 2.0) / (n - 1)
            ang = t * self.ANGLE
            rad = math.radians(ang)
            cx = pivot.x() + R * math.sin(rad)
            cy = pivot.y() - R * math.cos(rad)
            card.animate_to(QPointF(cx, cy), ang, 1.0, 1.0, delay=i * self.STAGGER)

    def enterEvent(self, event):
        if self.on_enter:
            self.on_enter()

    def leaveEvent(self, event):
        if self.on_leave:
            self.on_leave()


class StickyNoteItem(QGraphicsWidget):
    """A movable, editable sticky note with color, font-size and transparency support.
    Right-click empty canvas → Add Note. Double-click to edit."""
    MIN_W, MIN_H = 160, 80

    COLOR_PRESETS = [
        ("Yellow",  "#FFF8DC", "#3D3000", "#E6B800"),
        ("Blue",    "#DBEAFE", "#1E3A5F", "#3B82F6"),
        ("Green",   "#DCFCE7", "#052E16", "#22C55E"),
        ("Pink",    "#FCE7F3", "#4A0020", "#EC4899"),
        ("Purple",  "#EDE9FE", "#2E1065", "#A855F7"),
        ("Orange",  "#FFEDD5", "#431407", "#F97316"),
        ("White",   "#FFFFFF", "#334155", "#94A3B8"),
    ]

    def __init__(self, text="Double-click to edit…", parent=None):
        super().__init__(parent)
        self._text = text
        self._color_index = 0
        self._font_size = DS.FONT_SMALL
        self._transparent = False
        self.setFlag(QGraphicsItem.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.ItemSendsGeometryChanges, True)
        self.setAcceptHoverEvents(True)
        self._hovered = False
        self.resize(self.MIN_W, self.MIN_H)

    # ── helpers ────────────────────────────────────────────────────────────
    def _current_colors(self):
        """Return (bg_color, border_color, text_color) based on current settings."""
        _, light_bg, dark_bg, border_hex = self.COLOR_PRESETS[self._color_index]
        if self._transparent:
            bg = QColor(0, 0, 0, 0)
        else:
            bg = QColor(light_bg) if not _app_theme.is_dark else QColor(dark_bg)
        border = QColor(border_hex)
        if self.isSelected() or self._hovered:
            border = border.lighter(130)
        if self._transparent:
            txt = QColor(_app_theme.palette.text_primary)
        elif not _app_theme.is_dark:
            txt = QColor(bg).darker(180)
        else:
            txt = QColor(bg).lighter(220)
        return bg, border, txt

    def boundingRect(self):
        m = 6
        return QRectF(-m, -m, self.size().width() + 2*m, self.size().height() + 2*m)

    def paint(self, painter, option, widget=None):
        painter.setRenderHint(QPainter.Antialiasing)
        w, h = self.size().width(), self.size().height()
        body = QRectF(0, 0, w, h)
        bg, border_col, txt_col = self._current_colors()

        if not self._transparent:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(0, 0, 0, 25))
            painter.drawRoundedRect(body.adjusted(3, 4, 3, 4), 6, 6)

        painter.setBrush(bg)
        pen_width = 2.0 if (self.isSelected() or self._hovered) else 1.5
        painter.setPen(QPen(border_col, pen_width))
        painter.drawRoundedRect(body, 6, 6)

        if not self._transparent:
            fold = 14
            fold_path = QPainterPath()
            fold_path.moveTo(w - fold, 0)
            fold_path.lineTo(w, fold)
            fold_path.lineTo(w - fold, fold)
            fold_path.closeSubpath()
            painter.setBrush(border_col.darker(115))
            painter.setPen(Qt.NoPen)
            painter.drawPath(fold_path)

        painter.setPen(txt_col)
        f = QFont(DS.FONT_FAMILY, self._font_size)
        painter.setFont(f)
        right_margin = -18 if not self._transparent else -8
        painter.drawText(body.adjusted(8, 8, right_margin, -6),
                         Qt.AlignTop | Qt.AlignLeft | Qt.TextWordWrap, self._text)

    def hoverEnterEvent(self, event):
        self._hovered = True; self.update(); super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):
        self._hovered = False; self.update(); super().hoverLeaveEvent(event)

    def mouseDoubleClickEvent(self, event):
        from PySide6.QtWidgets import QInputDialog
        parent_widget = None
        if self.scene() and self.scene().views():
            parent_widget = self.scene().views()[0]
        text, ok = QInputDialog.getMultiLineText(
            parent_widget, "Edit Note", "Note text:", self._text
        )
        if ok:
            self._text = text
            fm = QFontMetrics(QFont(DS.FONT_FAMILY, self._font_size))
            lines = max(2, text.count("\n") + 1 + sum(len(ln) // 18 for ln in text.split("\n")))
            self.resize(self.size().width(), max(self.MIN_H, 16 + lines * (fm.height() + 2)))
            self.update()
        super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            self._show_context_menu(event.screenPos())
            return
        if event.button() == Qt.LeftButton:
            if self.scene() and not self.isSelected():
                self.scene().clearSelection()
            self.setSelected(True)
        super().mousePressEvent(event)

    def _show_context_menu(self, global_pos):
        menu = QMenu()
        menu.setStyleSheet(NodeItem._ctx_menu_style())

        # ── Color submenu ──────────────────────────────────────────────────
        color_menu = menu.addMenu(
            qta.icon('fa6s.palette', color=DS.ACCENT), "  Note Color")
        color_menu.setStyleSheet(NodeItem._ctx_menu_style())
        for i, (name, light_bg, dark_bg, border) in enumerate(self.COLOR_PRESETS):
            act = color_menu.addAction(name)
            preview = QColor(light_bg) if not _app_theme.is_dark else QColor(dark_bg)
            px = QPixmap(14, 14)
            px.fill(preview)
            act.setIcon(QIcon(px))
            if i == self._color_index:
                act.setText(f"✓  {name}")
            act.setData(i)
            act.triggered.connect(lambda checked=False, idx=i: self._set_color(idx))

        # ── Font size submenu ──────────────────────────────────────────────
        size_menu = menu.addMenu(
            qta.icon('fa6s.text-height', color=DS.ACCENT), "  Text Size")
        size_menu.setStyleSheet(NodeItem._ctx_menu_style())
        for size, label in [(8, "Tiny (8)"), (9, "Small (9)"), (10, "Normal (10)"),
                             (12, "Medium (12)"), (14, "Large (14)"), (16, "XL (16)")]:
            act = size_menu.addAction(f"✓  {label}" if size == self._font_size else f"   {label}")
            act.triggered.connect(lambda checked=False, s=size: self._set_font_size(s))

        menu.addSeparator()

        # ── Transparency toggle ────────────────────────────────────────────
        trans_icon = 'fa6s.eye-slash' if self._transparent else 'fa6s.eye'
        trans_label = "  Make Opaque" if self._transparent else "  Make Transparent"
        trans_act = menu.addAction(qta.icon(trans_icon, color=DS.CYAN), trans_label)
        trans_act.triggered.connect(self._toggle_transparent)

        menu.addSeparator()
        del_act = menu.addAction(qta.icon("fa6s.trash-can", color=DS.ERROR), "  Delete Note")
        del_act.triggered.connect(self._delete_self)
        menu.exec(global_pos)

    def _set_color(self, index):
        self._color_index = index
        self.update()

    def _set_font_size(self, size):
        self._font_size = size
        fm = QFontMetrics(QFont(DS.FONT_FAMILY, size))
        lines = max(2, self._text.count("\n") + 1 +
                    sum(len(ln) // 18 for ln in self._text.split("\n")))
        self.resize(self.size().width(), max(self.MIN_H, 16 + lines * (fm.height() + 2)))
        self.update()

    def _toggle_transparent(self):
        self._transparent = not self._transparent
        self.update()

    def _delete_self(self):
        if self.scene():
            self.scene().removeItem(self)

class MultipleSampleSelectorNodeItem(NodeItem, _StatusNodeMixin):
    def __init__(self, wf, pw=None):
        super().__init__(wf)
        self.parent_window = pw
        wf.configuration_changed.connect(self.update)
        wf.configuration_changed.connect(self._trigger)
        self.setAcceptHoverEvents(True)

        self._tooltip_widget = ModernNodeTooltip()
        self._tooltip_widget.hide()

        self.hover_timer = QTimer()
        self.hover_timer.setSingleShot(True)
        self.hover_timer.timeout.connect(self._show_tooltip)

        self.hover_pos = None

    def paint(self, painter, option, widget=None):
        wf = self.workflow_node
        badge, bc = "", None
        if wf.selected_samples:
            badge, bc = "✓", DS.SUCCESS
        elif wf.input_data:
            badge, bc = "⟳", DS.PURPLE
        else:
            badge, bc = "!", DS.ERROR
        if self._is_calc_busy():
            badge, bc = "⏳", DS.WARNING
        self.paint_icon_node(
            painter, ("#8B5CF6", "#6D28D9"),
            "fa6s.flask-vial", "Multi-Sample",
            badge, bc,
        )
        self.paint_number_badge(painter, getattr(wf, "insights_number", 0))

    def _trigger(self):
        """Run the node calculation in a background thread on (re)configure."""
        self._run_calculation_async()

    def configure_node(self):
        if self.parent_window:
            self.workflow_node.configure(self.parent_window)
            self.acknowledge_attention()
            self.refresh_attention()

    def acknowledge_attention(self):
        """Remember the samples the user has seen in the node's dialog."""
        self._known_samples = _node_available_samples(self.parent_window, self.workflow_node)

    def samples_used(self):
        """Samples whose results this node shows.

        Returns:
            set | None: Sample names, or None when it takes them from a batch.
        """
        wf = self.workflow_node
        if wf.batch_particle_data is not None:
            return None
        return set(wf.selected_samples or [])

    def needs_attention(self):
        """Pulse when one of the node's samples is gone or new samples arrived.

        A node with no samples yet does not pulse: it lists every sample as
        soon as it is opened.

        Returns:
            bool: Whether the node should be opened.
        """
        wf = self.workflow_node
        if not wf.selected_samples:
            return False
        available = _node_available_samples(self.parent_window, wf)
        if available is None:
            return False
        if getattr(self, '_known_samples', None) is None:
            self._known_samples = available
        if any(s not in available for s in wf.selected_samples):
            return True
        return bool(available - self._known_samples)

    def _build_tooltip_lines(self):
        wf = self.workflow_node
        lines = ["Multi-Sample"]
        if wf.selected_samples:
            lines.append(f"Total: {len(wf.selected_samples)} samples")
            if hasattr(wf, 'sample_config') and wf.sample_config:
                groups = set()
                for config in wf.sample_config.values():
                    if config.get('included', False):
                        group = config.get('sum_group', '').strip()
                        if group:
                            groups.add(group)
                if groups:
                    lines.append(f"Groups: {', '.join(sorted(groups))}")
            if wf.selected_isotopes:
                lines.append(f"Isotopes: {', '.join(i['label'] if isinstance(i, dict) else str(i) for i in wf.selected_isotopes)}")

        else:
            lines.append("Status: Not configured")
        return lines

    def _show_tooltip(self):
        if not self.isUnderMouse() or self.hover_pos is None:
            return
        lines = self._build_tooltip_lines()
        self._tooltip_widget.set_content(lines, accent_color="#8B5CF6")
        pos = self.hover_pos
        tw = self._tooltip_widget
        x = pos.x() + 14
        y = pos.y() - tw.height() - 8
        screen = (QApplication.screenAt(pos) or QApplication.primaryScreen()).availableGeometry()
        if x + tw.width() > screen.right():
            x = pos.x() - tw.width() - 14
        if y < screen.top():
            y = pos.y() + 20
        tw.move(int(x), int(y))
        tw.show()
        tw.raise_()

    def hoverEnterEvent(self, event):
        super().hoverEnterEvent(event)
        self.hover_pos = event.screenPos()
        self.hover_timer.start(400)

    def hoverMoveEvent(self, event):
        super().hoverMoveEvent(event)
        self.hover_pos = event.screenPos()
        if not self._tooltip_widget.isVisible():
            self.hover_timer.start(400)

    def hoverLeaveEvent(self, event):
        self.hover_timer.stop()
        self._tooltip_widget.hide()
        super().hoverLeaveEvent(event)
        self.hover_pos = None

class BatchSampleSelectorNodeItem(NodeItem, _StatusNodeMixin):
    """Globe / multi-window icon."""
    def __init__(self, wf, pw=None):
        super().__init__(wf)
        self.parent_window = pw
        wf.configuration_changed.connect(self.update)
        wf.configuration_changed.connect(self._trigger)

    def paint(self, painter, option, widget=None):
        wf = self.workflow_node
        badge, bc = "", None
        if wf.has_data():
            badge, bc = "✓", DS.SUCCESS
        else:
            badge, bc = "!", DS.ERROR
        self.paint_icon_node(
            painter, ("#14B8A6", "#0F766E"),
            "fa6s.window-restore", "Batch",
            badge, bc,
        )

    def _trigger(self):
        s = self.scene()
        if s:
            for lk in s.workflow_links:
                if lk.source_node == self.workflow_node:
                    s._trigger_data_flow(lk)

    def configure_node(self):
        if self.parent_window:
            self.workflow_node.configure(self.parent_window)
            self.acknowledge_attention()
            self.refresh_attention()

    def acknowledge_attention(self):
        """Remember the windows that were open when the user last opened the node."""
        self._known_windows = {id(w) for w in _collect_main_windows()}

    def samples_used(self):
        """A batch gathers every sample of its windows, so it always updates.

        Returns:
            None: Always.
        """
        return None

    def needs_attention(self):
        """Pulse when a window has been opened since the batch was last opened.

        An empty batch does not pulse: it lists every window when opened.

        Returns:
            bool: Whether the node should be opened.
        """
        if not self.workflow_node.has_data():
            return False
        if getattr(self, '_known_windows', None) is None:
            self.acknowledge_attention()
            return False
        return any(id(w) not in self._known_windows for w in _collect_main_windows())

def _make_viz_icon_node(grad_colors, icon_name, label, dialog_class, multi_figure=False):
    """Factory: creates a circular icon node for each visualization type."""

    class VizIconNodeItem(NodeItem):
        def __init__(self, wf, pw=None):
            super().__init__(wf)
            self.parent_window = pw
            wf.configuration_changed.connect(self.update)
            self.setAcceptHoverEvents(True)
            self._accent = grad_colors[0]
            self._preview_timer = QTimer()
            self._preview_timer.setSingleShot(True)
            self._preview_timer.timeout.connect(self._show_preview)
            self._watch_timer = QTimer()
            self._watch_timer.setInterval(120)
            self._watch_timer.timeout.connect(self._watch_cursor)
            self._preview_pos = None
            self._prime_attempted = False
            self._preview_popup = FigurePreviewPopup()
            self._preview_popup.hide()
            if multi_figure:
                self._fan = FigureFanPopup()
                self._fan.hide()
                self._fan.select_figure.connect(self._focus_figure)
                self._fan.close_figure.connect(self._close_figure)
                self._restore_saved_figures(wf)
            else:
                self._fan = None

        def _restore_saved_figures(self, wf):
            """Rebuild figures saved with the project (no windows opened yet)."""
            stashed = getattr(wf, '_restored_figure_configs', None)
            if not stashed:
                return
            wf._restored_figure_configs = None
            try:
                from results.shared_plot_utils import rebuild_node_figures
                rebuild_node_figures(wf, dialog_class, self.parent_window, stashed)
                self.update()
            except Exception:
                _itk_log.exception("Handled exception in _restore_saved_figures")

        def paint(self, painter, option, widget=None):
            if multi_figure:
                n = len(getattr(self.workflow_node, '_figures', []) or [])
                badge = str(n) if n else ""
                bc = QColor(grad_colors[0]) if n else None
                self.paint_icon_node(painter, grad_colors, icon_name, label, badge, bc)
            else:
                self.paint_icon_node(painter, grad_colors, icon_name, label)

        def configure_node(self):
            """Open the node's figure on double-click.

            For multi-figure nodes each call opens a new independent figure;
            closing one only hides it, so it stays selectable from the hover
            fan. Single-figure nodes reuse one persistent dialog.
            """
            ual = _ual()
            if ual:
                ual.log_action('DIALOG_OPEN', f'Opened viz node: {label}',
                            {'node_type': self.workflow_node.node_type,
                                'dialog': dialog_class.__name__})
            if multi_figure:
                from results.shared_plot_utils import open_node_figures
                self._active_dialog = open_node_figures(
                    self.workflow_node, dialog_class, self.parent_window,
                    always_new=True)
                self.update()
            else:
                from results.shared_plot_utils import show_persistent_figure
                self._active_dialog = show_persistent_figure(
                    self.workflow_node,
                    lambda: dialog_class(self.workflow_node, self.parent_window))

        def _figure_views(self):
            """Return all of this node's figure views (live or restored)."""
            return list(getattr(self.workflow_node, '_figures', []) or [])

        def _current_zoom(self):
            try:
                vs = self.scene().views()
                if vs:
                    return vs[0].transform().m11()
            except Exception:
                pass
            return 1.0

        def _screen_geo(self, pt):
            """Available geometry of the screen under ``pt``.

            Resolves the monitor the cursor/node is actually on so popups land
            on the correct display in a multi-monitor setup, falling back to the
            primary screen.
            """
            scr = None
            try:
                if pt is not None:
                    scr = QApplication.screenAt(pt)
            except Exception:
                scr = None
            if scr is None:
                scr = QApplication.primaryScreen()
            return scr.availableGeometry()

        def _show_preview(self):
            """Show the hover preview for this node.

            Multi-figure nodes with open figures fan them out; otherwise a
            single thumbnail is shown. This single path also serves a multi
            node before any figure exists, so a freshly-connected node previews
            automatically, priming the thumbnail off-screen when missing.
            """
            try:
                if not self.isUnderMouse() or self._preview_pos is None:
                    return
                if multi_figure and self._figure_views():
                    self._show_fan()
                    return
                pm = getattr(self.workflow_node, '_figure_thumbnail', None)
                if pm is None or pm.isNull():
                    if self._prime_thumbnail():
                        self._preview_timer.start(600)
                    return
                tw = self._preview_popup
                tw.set_pixmap(pm, self._accent)
                pos = self._preview_pos
                x = pos.x() + 18
                y = pos.y() - tw.height() - 10
                screen = self._screen_geo(pos)
                if x + tw.width() > screen.right():
                    x = pos.x() - tw.width() - 18
                if y < screen.top():
                    y = pos.y() + 22
                tw.move(int(x), int(y))
                tw.show()
                tw.raise_()
                self._start_watch()
            except Exception:
                _itk_log.exception("Handled exception in _show_preview")

        def _show_fan(self):
            """Position and show the hover fan above the node, on-screen-clamped."""
            views = self._figure_views()
            if not views:
                return
            fan = self._fan
            fan.set_views(views, self._accent, self._current_zoom())
            if not fan.has_cards():
                return
            pos = self._preview_pos
            x = pos.x() - fan.width() // 2
            y = pos.y() - fan.height() - 12
            screen = self._screen_geo(pos)
            x = max(screen.left() + 8, min(x, screen.right() - fan.width() - 8))
            if y < screen.top() + 8:
                y = pos.y() + 24
            fan.move(int(x), int(y))
            fan.show()
            fan.raise_()
            self._start_watch()

        def _focus_figure(self, view):
            """Bring the figure picked from the fan to the front."""
            try:
                from results.shared_plot_utils import focus_node_figure
                focus_node_figure(view)
                if self._fan is not None:
                    self._fan.raise_()
            except Exception:
                _itk_log.exception("Handled exception in _focus_figure")

        def _close_figure(self, view):
            """Kill the figure picked from the fan, then refresh or hide the fan."""
            try:
                from results.shared_plot_utils import close_node_figure
                close_node_figure(view)
                self.update()
                views = self._figure_views()
                if views:
                    self._fan.set_views(views, self._accent, self._current_zoom())
                else:
                    self._do_hide()
            except Exception:
                _itk_log.exception("Handled exception in _close_figure")

        def _prime_thumbnail(self):
            """Build the figure off-screen once (if it has data) so a preview
            exists before the user opens it. Returns True if a build started."""
            if self._prime_attempted:
                return False
            wf = self.workflow_node
            if getattr(wf, 'input_data', None) is None:
                return False
            self._prime_attempted = True
            try:
                from results.shared_plot_utils import prime_figure_thumbnail
                prime_figure_thumbnail(
                    wf, lambda: dialog_class(wf, self.parent_window))
                return True
            except Exception:
                _itk_log.exception("Handled exception in _prime_thumbnail")
                return False

        def _node_screen_rect(self):
            """This node's bounding box in global screen coordinates."""
            try:
                vs = self.scene().views()
                if not vs:
                    return None
                view = vs[0]
                r = view.mapFromScene(self.sceneBoundingRect()).boundingRect()
                tl = view.viewport().mapToGlobal(r.topLeft())
                return QRect(tl.x(), tl.y(), r.width(), r.height())
            except Exception:
                return None

        def _start_watch(self):
            if not self._watch_timer.isActive():
                self._watch_timer.start()

        def _watch_cursor(self):
            """Hide the popup once the cursor leaves the node and popup areas.

            Keeps the preview/fan open while the cursor is within a small margin
            of either the node or any visible popup, so the user can move onto
            the popup without it vanishing.
            """
            try:
                cur = QCursor.pos()
                m = 28
                over = False
                nr = self._node_screen_rect()
                if nr is not None and nr.adjusted(-m, -m, m, m).contains(cur):
                    over = True
                for popup in (self._fan, self._preview_popup):
                    if popup is not None and popup.isVisible():
                        if popup.geometry().adjusted(-m, -m, m, m).contains(cur):
                            over = True
                if not over:
                    self._do_hide()
            except Exception:
                _itk_log.exception("Handled exception in _watch_cursor")

        def _do_hide(self):
            try:
                self._watch_timer.stop()
                if self._fan is not None:
                    self._fan.hide()
                if self._preview_popup is not None:
                    self._preview_popup.hide()
            except Exception:
                _itk_log.exception("Handled exception in _do_hide")

        def _popup_visible(self):
            return ((self._fan is not None and self._fan.isVisible())
                    or (self._preview_popup is not None
                        and self._preview_popup.isVisible()))

        def hoverEnterEvent(self, event):
            super().hoverEnterEvent(event)
            self._preview_pos = event.screenPos()
            self._preview_timer.start(350)

        def hoverMoveEvent(self, event):
            super().hoverMoveEvent(event)
            self._preview_pos = event.screenPos()
            if not self._popup_visible():
                self._preview_timer.start(350)

        def hoverLeaveEvent(self, event):
            """Stop the open timer; the cursor-watch timer handles hiding."""
            self._preview_timer.stop()
            super().hoverLeaveEvent(event)

    VizIconNodeItem.__name__ = f"{label.replace(' ', '').replace('/', '')}IconNodeItem"
    return VizIconNodeItem

HistogramPlotNodeItem = _make_viz_icon_node(
    ("#F97316", "#C2410C"), "fa6s.chart-column", "Histogram",
    HistogramDisplayDialog, multi_figure=True)

ElementBarChartPlotNodeItem = _make_viz_icon_node(
    ("#EF4444", "#B91C1C"), "fa6s.chart-bar", "Bar Chart",
    ElementBarChartDisplayDialog, multi_figure=True)

BoxPlotNodeItem = _make_viz_icon_node(
    ("#8B5CF6", "#6D28D9"), "fa6s.chart-simple", "Box Plot",
    BoxPlotDisplayDialog, multi_figure=True)

CorrelationPlotNodeItem = _make_viz_icon_node(
    ("#EC4899", "#BE185D"), "fa6s.chart-line", "Correlation",
    CorrelationPlotDisplayDialog, multi_figure=True)

PieChartPlotNodeItem = _make_viz_icon_node(
    ("#14B8A6", "#0F766E"), "fa6s.chart-pie", "Pie Chart",
    PieChartDisplayDialog, multi_figure=True)

ElementCompositionPlotNodeItem = _make_viz_icon_node(
    ("#06B6D4", "#0E7490"), "fa6s.circle-half-stroke", "Composition",
    ElementCompositionDisplayDialog, multi_figure=True)

HeatmapPlotNodeItem = _make_viz_icon_node(
    ("#F59E0B", "#B45309"), "fa6s.fire", "Heatmap",
    HeatmapDisplayDialog, multi_figure=True)

MolarRatioPlotNodeItem = _make_viz_icon_node(
    ("#6366F1", "#4338CA"), "fa6s.divide", "Molar Ratio",
    MolarRatioDisplayDialog, multi_figure=True)

IsotopicRatioPlotNodeItem = _make_viz_icon_node(
    ("#A855F7", "#7E22CE"), "fa6s.atom", "Isotope Ratio",
    IsotopicRatioDisplayDialog, multi_figure=True)

TrianglePlotNodeItem = _make_viz_icon_node(
    ("#22C55E", "#15803D"), "fa6s.play", "Ternary",
    TriangleDisplayDialog, multi_figure=True)

SingleMultipleElementPlotNodeItem = _make_viz_icon_node(
    ("#3B82F6", "#1D4ED8"), "fa6s.layer-group", "Single/Multi",
    SingleMultipleElementDisplayDialog, multi_figure=True)

_ClusteringIconItem = _make_viz_icon_node(
    ("#0EA5E9", "#0369A1"), "fa6s.circle-nodes", "Clustering",
    ClusteringDisplayDialog, multi_figure=True)


class ClusteringPlotNodeItem(_ClusteringIconItem):
    """The Clustering icon, which also sends its clusters to the nodes it feeds.

    Its output (see :mod:`results.cluster.output`) changes when a clustering
    finishes, when another algorithm or naming is chosen, and when its input
    changes; each time it is pushed to every connected node, and a node fed
    by a clustering that no longer matches its input is cleared. Pushes are
    collapsed to one per event-loop turn and skipped while a project's links
    are being restored, as for the Particle Classifier.
    """

    def __init__(self, wf, pw=None):
        super().__init__(wf, pw)
        self._push_timer = QTimer()
        self._push_timer.setSingleShot(True)
        self._push_timer.setInterval(0)
        self._push_timer.timeout.connect(self._push_downstream)
        wf.configuration_changed.connect(self._schedule_downstream_push)
        wf.output_changed.connect(self._schedule_downstream_push)

    def _schedule_downstream_push(self):
        """Queue one push for the end of this event-loop turn."""
        s = self.scene()
        if s is None or getattr(s, '_suppress_data_flow', False):
            return
        self._push_timer.start()

    def paint(self, painter, option, widget=None):
        """Draw the icon with the number Insights lists its clusters by."""
        super().paint(painter, option, widget)
        self.paint_number_badge(painter, getattr(self.workflow_node, "insights_number", 0))

    def _push_downstream(self):
        """Send the current clusters to every node this one feeds."""
        self._push_timer.stop()
        s = self.scene()
        if not s:
            return
        try:
            result = self.workflow_node.get_output_data()
        except Exception:
            _itk_log.exception("Handled exception in ClusteringPlotNodeItem._push_downstream")
            return
        for lk in list(s.workflow_links):
            if lk.source_node is not self.workflow_node:
                continue
            try:
                if result is None and hasattr(s, '_clear_node_data'):
                    s._clear_node_data(lk.sink_node)
                elif result is not None and hasattr(lk.sink_node, "process_data"):
                    lk.sink_node.process_data(result)
            except Exception:
                _itk_log.exception("Handled exception in ClusteringPlotNodeItem._push_downstream")

CorrelationMatrixNodeItem = _make_viz_icon_node(
    ("#F43F5E", "#BE123C"), "fa6s.table-cells", "Corr. Matrix",
    CorrelationMatrixDisplayDialog, multi_figure=True)

ConcentrationComparisonNodeItem = _make_viz_icon_node(
    ("#8B5CF6", "#6D28D9"), "fa6s.arrows-left-right", "Concentration",
    ConcentrationDisplayDialog, multi_figure=True)

NetworkDiagramNodeItem = _make_viz_icon_node(
    ("#14B8A6", "#0F766E"), "fa6s.diagram-project", "Network",
    NetworkDisplayDialog, multi_figure=True)

FigureBuilderNodeItem = _make_viz_icon_node(
    ("#2A78D6", "#4A3AA7"), "fa6s.pen-ruler", "Figure Builder",
    FigureBuilderDialog, multi_figure=False)


class AIAssistantNodeItem(NodeItem):
    """AI sparkle icon."""
    def __init__(self, wf, pw=None):
        super().__init__(wf)
        self.parent_window = pw
        wf.configuration_changed.connect(self.update)

    def paint(self, painter, option, widget=None):
        st = "✓" if self.workflow_node.input_data else ""
        sc = DS.SUCCESS if self.workflow_node.input_data else None
        self.paint_icon_node(
            painter, ("#EC4899", "#BE185D"),
            "fa6s.wand-magic-sparkles", "AI Assistant",
            st, sc,
        )

    def configure_node(self):
        if self.parent_window:
            self.workflow_node.configure(self.parent_window)

_PENDING_DRAG_NODE_TYPE = None


class DraggableNodeButton(QPushButton):

    def __init__(self, text, node_type, icon_name=None, color=None):
        super().__init__(text)
        self.node_type = node_type
        self._full_text = text
        self._icon_name = icon_name
        self._color = color or DS.ACCENT
        self.setMinimumHeight(34)
        self.setMinimumWidth(40)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setCursor(QCursor(Qt.OpenHandCursor))
        self.setToolTip(text)
        self._refresh_style()
        _app_theme.themeChanged.connect(self._refresh_style)

    def natural_width(self):
        """Width the button needs to show its whole name, icon and padding."""
        shown = self.text()
        self.setText(self._full_text)
        width = super().sizeHint().width()
        self.setText(shown)
        return width

    def resizeEvent(self, event):
        """Shorten the name with an ellipsis when the palette is too narrow for it."""
        super().resizeEvent(event)
        icon = self.iconSize().width() + 8 if self._icon_name else 0
        room = max(0, self.width() - icon - 26)
        text = self.fontMetrics().elidedText(self._full_text, Qt.ElideRight, room)
        if text != self.text():
            self.setText(text)

    def _refresh_style(self):
        p = _app_theme.palette
        if self._icon_name:
            self.setIcon(qta.icon(self._icon_name, color=self._color))
        self.setStyleSheet(f"""
            QPushButton {{
                background: {p.bg_tertiary};
                color: {p.text_primary};
                border: 1px solid {p.border};
                border-radius: 8px;
                padding: 7px 10px;
                text-align: left;
                font-size: 12px;
                font-weight: 500;
                font-family: '{DS.FONT_FAMILY}';
            }}
            QPushButton:hover {{
                background: {p.accent_soft};
                border-color: {p.accent};
                color: {p.accent};
            }}
        """)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            ual = _ual()
            if ual:
                ual.log_action('CLICK',
                               f'Dragged node from palette: {self.text().strip()}',
                               {'node_type': self.node_type})
            self._drag = QDrag(self)
            self._mime = QMimeData()
            self._mime.setText(self.node_type)
            self._drag.setMimeData(self._mime)
            px = self.grab()
            self._drag.setPixmap(px)
            self._drag.setHotSpot(QPoint(px.width()//2, px.height()//2))
            global _PENDING_DRAG_NODE_TYPE
            _PENDING_DRAG_NODE_TYPE = self.node_type
            try:
                self._drag.exec_(Qt.CopyAction)
            finally:
                _PENDING_DRAG_NODE_TYPE = None
        super().mousePressEvent(event)

class _CollapsibleGroup(QWidget):
    def __init__(self, title, parent=None):
        super().__init__(parent)
        self._expanded = True
        self._title = title
        self._btn = QPushButton(f"  ▾  {title}")
        self._btn.setCursor(QCursor(Qt.PointingHandCursor))
        self._btn.clicked.connect(self.toggle)
        self._container = QWidget()
        self._layout = QVBoxLayout(self._container)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(4)

        vl = QVBoxLayout(self)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(0)
        vl.addWidget(self._btn)
        vl.addWidget(self._container)

        self._apply_theme()
        _app_theme.themeChanged.connect(self._apply_theme)

    def _apply_theme(self):
        p = _app_theme.palette
        self._btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent;
                color: {p.text_secondary};
                border: none;
                text-align: left;
                font-weight: 700;
                font-size: 11px;
                padding: 6px 4px;
                font-family: '{DS.FONT_FAMILY}';
            }}
            QPushButton:hover {{ color: {p.accent}; }}
        """)

    def addWidget(self, w):
        self._layout.addWidget(w)

    def toggle(self):
        self._expanded = not self._expanded
        self._container.setVisible(self._expanded)
        arrow = "▾" if self._expanded else "▸"
        self._btn.setText(f"  {arrow}  {self._title}")


class _PaletteGrip(QWidget):
    """Thin handle on the right edge of the canvas node list; drag it to resize."""

    def __init__(self, dialog):
        super().__init__()
        self._dialog = dialog
        self._start_x = None
        self._start_w = 0
        self._hover = False
        self.setFixedWidth(6)
        self.setCursor(Qt.SizeHorCursor)
        self.setToolTip("Drag to resize the node list")

    def enterEvent(self, event):
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        if not (self._hover or self._start_x is not None):
            return
        painter = QPainter(self)
        painter.fillRect(QRect(2, 0, 2, self.height()), QColor(_app_theme.palette.accent))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._start_x = event.globalPosition().x()
            self._start_w = self._dialog._palette_frame.width()
            event.accept()

    def mouseMoveEvent(self, event):
        if self._start_x is not None:
            delta = event.globalPosition().x() - self._start_x
            target = self._start_w + delta
            if target < self._dialog._PALETTE_MIN - self._dialog._PALETTE_CLOSE_PULL:
                self._start_x = None
                self._dialog._save_palette_width()
                self._dialog._toggle_palette()
            else:
                self._dialog._set_palette_width(target)
            event.accept()

    def mouseReleaseEvent(self, event):
        if self._start_x is not None:
            self._start_x = None
            self._dialog._save_palette_width()
            self.update()
            event.accept()


def _palette_groups():
    """Node list shown in the palette and in the canvas right-click menu.

    Returns:
        list[tuple[str, list[tuple[str, str, str, str]]]]: Group title and its
        ``(label, node type, icon, colour)`` entries.
    """
    return [
        ("DATA PROCESSING", [
            ("Single Sample",    "sample_selector",          'fa6s.flask',           DS.INDIGO),
            ("Multiple Sample",  "multiple_sample_selector", 'fa6s.flask-vial',      DS.PURPLE),
            ("Batch Windows",    "batch_sample_selector",    'fa6s.window-restore',  DS.TEAL),
            ("Particle Filter",  "particle_filter",          'fa6s.filter',          DS.TEAL),
            ("Particle Classifier", "particle_classifier",   'fa6s.tags',            DS.INDIGO),
        ]),
        ("VISUALIZATION", [
            ("Histogram",         "histogram_plot",                'fa6s.chart-column',       DS.ORANGE),
            ("Element Bar Chart", "element_bar_chart_plot",        'fa6s.chart-bar',          DS.ERROR),
            ("Box Plot",          "box_plot",                      'fa6s.chart-simple',       DS.PURPLE),
            ("Correlation",       "correlation_plot",              'fa6s.chart-line',         DS.PINK),
            ("Pie Chart",         "pie_chart_plot",                'fa6s.chart-pie',          DS.TEAL),
            ("Composition",       "element_composition_plot",      'fa6s.circle-half-stroke', DS.CYAN),
            ("Heatmap",           "heatmap_plot",                  'fa6s.fire',               DS.WARNING),
            ("Molar Ratio",       "molar_ratio_plot",              'fa6s.divide',             DS.INDIGO),
            ("Isotopic Ratio",    "isotopic_ratio_plot",           'fa6s.atom',               DS.PURPLE),
            ("Ternary Plot",      "triangle_plot",                 'fa6s.play',               DS.SUCCESS),
            ("Single / Multiple", "single_multiple_element_plot",  'fa6s.layer-group',        DS.ACCENT),
            ("Clustering",        "clustering_plot",               'fa6s.circle-nodes',       DS.CYAN),
            ("Corr. Matrix",      "correlation_matrix",            'fa6s.table-cells',        DS.PINK),
            ("Concentration",     "concentration_comparison",      'fa6s.arrows-left-right',  DS.PURPLE),
            ("Network",           "network_diagram",               'fa6s.diagram-project',    DS.TEAL),
            ("Figure Builder",    "figure_builder",                'fa6s.pen-ruler',          DS.INDIGO),
        ]),
        ("AI & ANALYTICS", [
            ("AI Data Assistant", "ai_assistant", 'fa6s.wand-magic-sparkles', DS.PINK),
        ]),
    ]


class NodePalette(QWidget):

    def __init__(self, parent_window=None):
        super().__init__()
        self.parent_window = parent_window
        self._all_buttons = []
        self._setup()

    def _setup(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self._apply_palette_theme()
        _app_theme.themeChanged.connect(self._apply_palette_theme)

        self.search = QLineEdit()
        self.search.setPlaceholderText("  🔍  Search nodes…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        root.addWidget(self.search)
        self._apply_palette_theme()  

        self._scroll_area = QScrollArea()
        scroll = self._scroll_area
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        content = QWidget()
        content.setStyleSheet("background: transparent;")
        cl = QVBoxLayout(content)
        cl.setContentsMargins(10, 4, 10, 10)
        cl.setSpacing(4)

        # ── Data Processing ────────────────────────────────────────────────
        for title, entries in _palette_groups():
            group = _CollapsibleGroup(title)
            for txt, ntype, icon, color in entries:
                b = DraggableNodeButton(txt, ntype, icon, color)
                group.addWidget(b)
                self._all_buttons.append((b, txt))
            cl.addWidget(group)

        cl.addStretch()
        scroll.setWidget(content)
        root.addWidget(scroll)

        self._hint_label = QLabel("Drag → Canvas  •  Del = delete  •  Ctrl+C = duplicate  •  Ctrl+Z = undo  •  Ctrl+L = arrange")
        hint = self._hint_label
        hint.setWordWrap(True)
        root.addWidget(hint)
        self._apply_palette_theme()

    def set_glass(self, on):
        """Paint the palette transparent so the frosted column behind it shows."""
        self._glass = bool(on)
        self._apply_palette_theme()

    def _apply_palette_theme(self):
        p = _app_theme.palette
        glass = getattr(self, '_glass', False)
        self.setStyleSheet("background: transparent;" if glass else f"background: {p.bg_secondary};")
        if hasattr(self, 'search'):
            self.search.setStyleSheet(f"""
                QLineEdit {{
                    background: {p.bg_tertiary};
                    color: {p.text_primary};
                    border: 1px solid {p.border};
                    border-radius: 7px;
                    padding: 4px 10px;
                    margin: 6px 16px 6px 10px;
                    font-size: 12px;
                }}
                QLineEdit:focus {{ border: 2px solid {p.accent}; }}
            """)
        if hasattr(self, '_scroll_area'):
            self._scroll_area.setStyleSheet(f"""
                QScrollArea {{ border: none; background: transparent; }}
                QScrollBar:vertical {{
                    background: transparent; width: 6px; border-radius: 3px;
                }}
                QScrollBar::handle:vertical {{
                    background: {p.border}; border-radius: 3px; min-height: 20px;
                }}
                QScrollBar::handle:vertical:hover {{ background: {p.text_muted}; }}
                QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
            """)
        if hasattr(self, '_hint_label'):
            hint_bg = "transparent" if glass else p.bg_primary
            self._hint_label.setStyleSheet(
                f"color: {p.text_muted}; font-size: 10px;"
                f" padding: 8px 12px; background: {hint_bg};"
                f" border-top: 1px solid {p.border};"
            )
    def required_width(self):
        """Palette width at which every node name and group title is fully visible."""
        widest = max([b.natural_width() for b, _ in self._all_buttons] or [160])
        return widest + 20 + 10

    def _filter(self, text):
        q = text.lower()
        for btn, name in self._all_buttons:
            btn.setVisible(q in name.lower())


# ── Node-type connection compatibility ──────────────────────────────────────
# Each node type carries an (input_family, output_family) pair. A link
# source→sink is only allowed when the source's output family equals the
# sink's input family (and both exist). Two families:
#   'batch'  — a Batch Windows list (batch_sample_list)
#   'sample' — single/multi sample data (what selectors, filters, temp emit
#              and what filters, temp, and every plot node consume)
# Cardinality (how many inputs a node tolerates) is a SEPARATE concern,
# handled by supports_multi_input — a Particle Filter is ('sample','sample')
# here AND accepts several sources because it walks every input link itself.
_NODE_IO_FAMILIES = {
    "batch_sample_selector":        (None,     "batch"),
    "sample_selector":              ("batch",  "sample"),
    "multiple_sample_selector":     ("batch",  "sample"),
    "particle_filter":              ("sample", "sample"),
    "temp_pass_through":            ("sample", "sample"),
}


def _io_families(node):
    """Return (input_family, output_family) for a node.

    Reads an explicit per-instance override first (future node types can set
    ``input_family``/``output_family`` directly), then the type map, then
    falls back to treating any input/output as the 'sample' family — which
    is correct for every plot/analysis node (a 'sample'-consuming sink).
    """
    inst = (getattr(node, 'input_family', None),
            getattr(node, 'output_family', None))
    if inst != (None, None):
        return inst
    nt = getattr(node, 'node_type', None)
    if nt in _NODE_IO_FAMILIES:
        return _NODE_IO_FAMILIES[nt]
    return ('sample' if getattr(node, '_has_input', False) else None,
            'sample' if getattr(node, '_has_output', False) else None)


class EnhancedCanvasScene(QGraphicsScene):

    node_selection_changed = Signal(int)

    def __init__(self, parent_window=None):
        super().__init__()
        self.parent_window = parent_window
        self.dragging_connection = False
        self.drag_start_anchor = None
        self.temp_link_item = None

        self.workflow_nodes = []
        self.workflow_links = []
        self.node_items = {}
        self.link_items = {}

        self._undo_stack = deque(maxlen=50)
        self._undoing = False
        # Interactive connection rules (cardinality + type compatibility) are
        # enforced in add_link. Project load flips this off around its restore
        # loop so a project saved before these rules existed isn't silently
        # pruned of links the rules would now reject.
        self._enforce_connection_rules = True
        # When True, add_link's per-link data push is skipped; a single
        # flush_data_flow() pass replaces it (see project load).
        self._suppress_data_flow = False
        units.unitsChanged.connect(self._on_units_changed)

        self._attention_timer = QTimer(self)
        self._attention_timer.setInterval(1500)
        self._attention_timer.timeout.connect(self.refresh_attention)
        self._attention_timer.start()

        self.setSceneRect(self.BASE_RECT)
        self.selectionChanged.connect(self._on_selection)
        self._rect_timer = QTimer(self)
        self._rect_timer.setSingleShot(True)
        self._rect_timer.setInterval(40)
        self._rect_timer.timeout.connect(self.fit_scene_rect)
        self.changed.connect(lambda _regions: self._rect_timer.start())

    BASE_RECT = QRectF(-2000, -2000, 4000, 4000)
    SCENE_MARGIN = 1500

    def fit_scene_rect(self):
        """Grow or shrink the scrollable area so every item, wherever it is, can be reached.

        The area always covers the default 4000 x 4000 square and every
        item plus a margin, so nodes and notes placed far away stay within
        reach of the scroll bars and the trackpad.
        """
        content = self.itemsBoundingRect()
        rect = QRectF(self.BASE_RECT)
        if not content.isNull():
            m = self.SCENE_MARGIN
            rect = rect.united(content.adjusted(-m, -m, m, m))
        if rect != self.sceneRect():
            self.setSceneRect(rect)

    def _on_selection(self):
        n = sum(1 for i in self.selectedItems() if isinstance(i, NodeItem))
        self.node_selection_changed.emit(n)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Z and (event.modifiers() & Qt.ControlModifier):
            self.undo()
        elif event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.delete_selected_items()
        elif event.key() == Qt.Key_D and event.modifiers() == Qt.ControlModifier:
            self.duplicate_selected_nodes()
        elif event.key() == Qt.Key_A and event.modifiers() == Qt.ControlModifier:
            self.select_all_items()
        elif event.key() == Qt.Key_L and event.modifiers() == Qt.ControlModifier:
            self.arrange_nodes()
        elif event.key() == Qt.Key_Escape:
            self.clearSelection()
        else:
            super().keyPressEvent(event)

    def undo(self):
        """Reverse the last tracked action (add/delete node or link)."""
        if not self._undo_stack:
            return
        self._undoing = True
        _peek_type = self._undo_stack[-1][0]
        ual = _ual()
        if ual:
            ual.log_action('CLICK', f'Canvas undo: {_peek_type}',
                           {'action': _peek_type,
                            'remaining_undo': len(self._undo_stack) - 1})
        try:
            action_type, data = self._undo_stack.pop()
            if action_type == 'add_node':
                ni = self.node_items.get(data['wf_node'])
                if ni:
                    self.delete_node(ni)
            elif action_type == 'delete_node':
                self.add_node(data['wf_node'], data['pos'])
                # Restore the node's links too, now that the node exists
                # again in node_items — one delete = one undo, and the node
                # comes back wired exactly as it was (see delete_node).
                prev_suppress = self._suppress_data_flow
                self._suppress_data_flow = True
                try:
                    for src, sch, snk, snkch in data.get('links', []):
                        self.add_link(src, sch, snk, snkch)
                finally:
                    self._suppress_data_flow = prev_suppress
                # The node let go of its data when it was deleted (see
                # _release_node_data); one ordered pass sends it again, to
                # the node first and then on to whatever it feeds.
                self.flush_data_flow()
            elif action_type == 'add_link':
                li = data.get('li')
                if li and li.scene():
                    self.delete_link(li)
            elif action_type == 'delete_link':
                self.add_link(data['src_node'], data['src_ch'],
                              data['snk_node'], data['snk_ch'])
            elif action_type == 'move_nodes':
                self._animate_to({wn: pos for wn, pos in data['positions'].items()
                                  if wn in self.node_items})
        finally:
            self._undoing = False

    def delete_selected_items(self):
        nodes = [i for i in self.selectedItems() if isinstance(i, NodeItem)]
        links = [i for i in self.selectedItems() if isinstance(i, LinkItem)]
        notes = [i for i in self.selectedItems() if isinstance(i, StickyNoteItem)]
        for l in links:
            self.delete_link(l)
        for n in nodes:
            self.delete_node(n)
        for note in notes:
            self.removeItem(note)

    def delete_node(self, ni):
        if not isinstance(ni, NodeItem):
            return
        wn = ni.workflow_node
        # Capture the links this node touches so the whole delete (node +
        # its connections) is one undo unit — undoing it re-adds the node
        # and then these links, in that order. Doing it link-by-link with
        # separate undo entries used to replay a link before its node
        # existed, which left an unremovable ghost link (see add_link).
        touched = [(lk.source_node, lk.source_channel, lk.sink_node,
                    lk.sink_channel)
                   for lk in self.workflow_links
                   if lk.source_node == wn or lk.sink_node == wn]
        if not self._undoing:
            self._undo_stack.append(('delete_node',
                                     {'wf_node': wn, 'pos': ni.pos(),
                                      'links': touched}))
            ual = _ual()
            if ual:
                ual.log_action('DATA_OP', f'Deleted node: {wn.title}',
                               {'node_type': wn.node_type,
                                'remaining_nodes': len(self.workflow_nodes) - 1})
        # Remove the links without letting each push its own undo entry —
        # they belong to the single delete_node entry above.
        _was_undoing = self._undoing
        self._undoing = True
        try:
            for lk in list(self.workflow_links):
                if lk.source_node == wn or lk.sink_node == wn:
                    li = self.link_items.get(lk)
                    if li:
                        self.delete_link(li)
        finally:
            self._undoing = _was_undoing
        self.workflow_nodes.remove(wn) if wn in self.workflow_nodes else None
        self.node_items.pop(wn, None)
        self.removeItem(ni)
        self._release_node_data(wn)
        # What this node fed has lost its source, exactly as when the link
        # alone is deleted: it forgets its data instead of showing, and
        # holding, particles that no longer reach it.
        if not self._suppress_data_flow:
            for _src, _sch, snk, _snkch in touched:
                if snk is not wn and snk in self.node_items:
                    self._clear_if_orphaned(snk)

    def clear_workflow(self):
        """Remove every node, link and note, and let go of what they held.

        Used by "Clear canvas" and before a project is loaded. Each node's
        particle data and hidden figure windows are released as in
        :meth:`delete_node`, the undo history is emptied (it would otherwise
        keep the old nodes, and bring them back into a canvas they no longer
        belong to), and Insights drops the particles its caches were built from.
        """
        for node in list(self.workflow_nodes):
            self._release_node_data(node)
        self._undo_stack.clear()
        try:
            from results.insights.engine import invalidate_context_cache
            invalidate_context_cache()
        except Exception:
            _itk_log.exception("Handled exception releasing the Insights caches")
        self.workflow_nodes.clear()
        self.workflow_links.clear()
        self.node_items.clear()
        self.link_items.clear()
        self.clear()

    @staticmethod
    def _release_node_data(node):
        """Let go of the particle data a deleted node was holding.

        The undo history keeps a deleted node so it can be brought back, and
        with it everything the node holds: its own copy of every particle
        that reached it, which is most of what a node costs in memory, and
        the figure window it keeps hidden for quick reopening (see
        :func:`results.shared_plot_utils.release_node_figures`). The node's
        settings are all that undo needs; the data is sent to it again when
        it is restored (see :meth:`undo`). Only what arrived through a link,
        the windows built from it and what was computed from it are dropped,
        never a node's own settings: a Clustering node also loses its saved
        clustering, so an undone one has to be run again. The Insights caches
        are emptied only when the node held data Insights reads (a selector's
        batch particles, a saved clustering or its own Insights pool), so
        deleting a plot leaves the findings as they are.

        Args:
            node: The workflow node just removed from the canvas.
        """
        feeds_insights = any(
            getattr(node, name, None) is not None
            for name in ('batch_particle_data', 'saved_cluster_state', '_insights_pool'))
        if getattr(node, 'input_data', None) is not None:
            node.input_data = None
        try:
            from results.shared_plot_utils import release_node_figures
            release_node_figures(node)
        except Exception:
            _itk_log.exception("Handled exception releasing a deleted node's figures")
        for name in ('batch_samples', 'batch_particle_data', 'batch_sample_data',
                     'batch_available_isotopes', 'batch_concentration_meta',
                     'batch_mean_signal'):
            if getattr(node, name, None) is not None:
                setattr(node, name, None)
        dialog = getattr(node, '_active_dialog', None)
        if dialog is not None:
            try:
                from results.shared_plot_utils import _tear_down
                _tear_down(dialog)
            except Exception:
                _itk_log.exception("Handled exception closing a deleted node's window")
            node._active_dialog = None
        if getattr(node, 'saved_cluster_state', None) is not None:
            node.saved_cluster_state = None
        if getattr(node, '_insights_pool', None) is not None:
            node._insights_pool = None
        if not feeds_insights:
            return
        try:
            from results.insights.engine import invalidate_context_cache
            invalidate_context_cache()
        except Exception:
            _itk_log.exception("Handled exception releasing the Insights caches")

    def remove_and_reconnect_temp(self, ni):
        """Right-click "Remove and Reconnect" on a Temp Node: delete it and
        directly rewire whatever fed it to everything it fed, preserving
        the same effective data flow — for once a fan-out has settled into
        its final shape and the temp (a placeholder holding sinks in place
        while rewiring) is no longer needed.

        Only meaningful, and only offered in the context menu (see
        NodeItem.show_context_menu), when the temp is wired on both ends —
        a no-op otherwise, since there is nothing to bridge.

        Every new direct link this creates was already effectively valid:
        it's exactly what _check_link_allowed resolved through the temp to
        check in the first place, so none of these add_link calls are
        expected to fail. They're still checked (not force-added) and any
        that unexpectedly does fail is logged rather than silently
        dropping that sink's connection.
        """
        if not isinstance(ni, NodeItem):
            return
        wn = ni.workflow_node
        if getattr(wn, 'node_type', None) != 'temp_pass_through':
            return
        up_links = [lk for lk in self.workflow_links if lk.sink_node is wn]
        down_links = [lk for lk in self.workflow_links if lk.source_node is wn]
        if not up_links or not down_links:
            return
        src_node, src_ch = up_links[0].source_node, up_links[0].source_channel
        sinks = [(lk.sink_node, lk.sink_channel) for lk in down_links]

        ual = _ual()
        if ual:
            ual.log_action(
                'DATA_OP', f'Removed & reconnected temp: {wn.title}',
                {'source': src_node.title,
                 'sinks': [s.title for s, _ in sinks]})

        prev_suppress = self._suppress_data_flow
        self._suppress_data_flow = True
        try:
            self.delete_node(ni)
            for sink_node, sink_ch in sinks:
                if self.add_link(src_node, src_ch, sink_node, sink_ch) is None:
                    _itk_log.warning(
                        "Remove and Reconnect: could not reconnect %s -> %s "
                        "directly after removing the temp — this sink is "
                        "now disconnected.",
                        getattr(src_node, 'title', src_node),
                        getattr(sink_node, 'title', sink_node))
        finally:
            self._suppress_data_flow = prev_suppress
        self.flush_data_flow()

    def delete_link(self, li):
        if not isinstance(li, LinkItem):
            return
        wl = li.workflow_link
        if not self._undoing and wl:
            self._undo_stack.append(('delete_link', {
                'src_node': wl.source_node, 'src_ch': wl.source_channel,
                'snk_node': wl.sink_node,  'snk_ch': wl.sink_channel,
            }))
            ual = _ual()
            if ual:
                ual.log_action('DATA_OP',
                               f'Removed connection: {wl.source_node.title} → {wl.sink_node.title}',
                               {'source': wl.source_node.title,
                                'sink': wl.sink_node.title})
        if wl in self.workflow_links:
            self.workflow_links.remove(wl)
        self.link_items.pop(wl, None)
        self.removeItem(li)
        # A node with no live input should hold no cached data — dropping a
        # disconnected node's data keeps the app lightweight and stops a
        # detached plot from still showing (and pinning in memory) its old
        # source's particles. Skipped during undo/bulk-delete/load, where the
        # disconnect is transient or the graph is mid-rebuild.
        if wl and not self._undoing and not self._suppress_data_flow:
            self._clear_if_orphaned(wl.sink_node)

    def _clear_if_orphaned(self, node):
        """Drop a node's cached input once it has no incoming link left.

        Only acts on a node with zero live inputs. Recurses through a temp
        pass-through: the temp holds nothing itself, but the plots it feeds
        are now fed by an empty source and must forget their data too.
        """
        if any(lk.sink_node is node for lk in self.workflow_links):
            return
        self._clear_node_data(node)

    def _clear_node_data(self, node):
        if getattr(node, 'input_data', None) is not None:
            node.input_data = None
            sig = getattr(node, 'configuration_changed', None)
            if sig is not None:
                try:
                    sig.emit()
                except Exception:
                    _itk_log.exception("Handled exception in _clear_node_data")
        if getattr(node, 'node_type', None) == 'temp_pass_through':
            for lk in list(self.workflow_links):
                if lk.source_node is node:
                    self._clear_node_data(lk.sink_node)

    def duplicate_selected_nodes(self):
        sel = [i for i in self.selectedItems() if isinstance(i, NodeItem)]
        self.clearSelection()
        for ni in sel:
            d = self.duplicate_node(ni)
            if d:
                d.setSelected(True)

    def duplicate_node(self, ni):
        import copy
        wf = ni.workflow_node
        factory = _NODE_FACTORIES.get(wf.node_type)
        if not factory:
            return None
        new_wf = factory(self.parent_window)
        for attr in ('config', 'selected_sample', 'selected_isotopes',
                     'sum_replicates', 'replicate_samples',
                     'selected_samples', 'sample_config',
                     'sample_filters', 'selected_sources', 'merged_name',
                     'merge_singles', 'sample_groups', 'duplicate_resolutions',
                     'saved_cluster_state',
                     # Particle Classifier (tools/particle_classifier_node.py)
                     # -- same full state list carried by save/load in
                     # save_export/project_manager.py's config_attributes.
                     'definitions', 'groups', 'overlap_mode',
                     'unmatched_mode', 'unclassified_color',
                     'group_pooling_policies', '_has_unresolved_issues',
                     'confound_dismissals'):
            if hasattr(wf, attr):
                try:
                    setattr(new_wf, attr, copy.deepcopy(getattr(wf, attr)))
                except Exception:
                    _itk_log.exception("Handled exception in duplicate_node")
        pos = ni.pos() + QPointF(DS.NODE_W + 30, 20)
        _, item = self.add_node(new_wf, pos)
        ual = _ual()
        if ual:
            ual.log_action('CLICK', f'Duplicated node: {wf.title}',
                           {'node_type': wf.node_type,
                            'total_nodes': len(self.workflow_nodes)})
        return item

    def node_box(self, item):
        """The ``(left, top, right, bottom)`` a node item takes up on the canvas."""
        pos = item.pos()
        w = float(getattr(item, 'width', 0) or item.boundingRect().width() or DS.NODE_W)
        h = float(getattr(item, 'height', 0) or item.boundingRect().height() or DS.NODE_H)
        return (float(pos.x()), float(pos.y()), float(pos.x()) + w, float(pos.y()) + h)

    def node_boxes(self, skip=()):
        """Boxes of every node item, leaving out the workflow nodes in *skip*."""
        return [self.node_box(it) for wn, it in self.node_items.items() if wn not in skip]

    def arrange_nodes(self, animate=True):
        """Tidy every node into columns by data flow; Ctrl+Z puts them back.

        Each node moves one column right of its furthest upstream node and
        branches are stacked beside their parent. Unconnected groups are
        packed side by side in columns, shaped like the visible canvas, so
        many groups fill the view instead of making one tall line. Sticky
        notes stay where they are.

        Args:
            animate (bool): Glide the nodes to their places.

        Returns:
            int: How many nodes moved.
        """
        items = dict(self.node_items)
        if not items:
            return 0
        keys = list(items)
        size, current = {}, {}
        for wn, it in items.items():
            l, t, r, b = self.node_box(it)
            size[wn] = (r - l, b - t)
            current[wn] = (l, t)
        edges = [(lk.source_node, lk.sink_node) for lk in self.workflow_links
                 if lk.source_node in items and lk.sink_node in items]
        aspect = 1.6
        views = self.views()
        if views:
            vp = views[0].viewport()
            if vp.width() > 50 and vp.height() > 50:
                aspect = vp.width() / vp.height()
        target = _layout.arrange(keys, edges, size, current, aspect=aspect)
        moved = {wn: QPointF(*xy) for wn, xy in target.items()
                 if abs(xy[0] - current[wn][0]) > 0.5 or abs(xy[1] - current[wn][1]) > 0.5}
        if not moved:
            return 0
        if not self._undoing:
            self._undo_stack.append(('move_nodes', {
                'positions': {wn: QPointF(*current[wn]) for wn in moved}}))
            ual = _ual()
            if ual:
                ual.log_action('CLICK', 'Arranged canvas', {'nodes_moved': len(moved)})
        self._animate_to(moved, animate)
        return len(moved)

    def _animate_to(self, positions, animate=True, msec=320):
        """Move node items to *positions* (``workflow node -> QPointF``), gliding when asked."""
        pairs = [(self.node_items[wn], pos) for wn, pos in positions.items() if wn in self.node_items]
        if not pairs:
            return
        old = getattr(self, '_arrange_anim', None)
        if old is not None:
            old.stop()
        if not animate:
            for item, pos in pairs:
                item.setPos(pos)
            self.fit_scene_rect()
            return
        start = [(item, QPointF(item.pos()), pos) for item, pos in pairs]
        anim = QVariantAnimation(self)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setDuration(msec)
        anim.setEasingCurve(QEasingCurve.OutCubic)

        def step(t):
            """Place every node a fraction *t* of the way to its target."""
            t = float(t)
            for item, a, b in start:
                item.setPos(QPointF(a.x() + (b.x() - a.x()) * t, a.y() + (b.y() - a.y()) * t))

        anim.valueChanged.connect(step)
        anim.finished.connect(lambda: (step(1.0), self.fit_scene_rect()))
        self._arrange_anim = anim
        anim.start()

    def select_all_items(self):
        for i in self.items():
            if isinstance(i, (NodeItem, LinkItem)):
                i.setSelected(True)

    NUMBERED_NODE_TYPES = ("sample_selector", "multiple_sample_selector", "clustering_plot")
    """Node types given a number that Insights lists their findings by."""

    def _assign_insights_number(self, wf_node):
        """Give a Single or Multi-Sample node a number no other node on the canvas carries.

        A node keeps the number it already has (from a saved project) unless
        another node carries it; otherwise it gets the smallest free one, so
        numbers stay put when other nodes are removed.
        """
        if getattr(wf_node, 'node_type', '') not in self.NUMBERED_NODE_TYPES:
            return
        used = {getattr(n, 'insights_number', 0) for n in self.workflow_nodes
                if n is not wf_node and getattr(n, 'node_type', '') in self.NUMBERED_NODE_TYPES}
        current = getattr(wf_node, 'insights_number', 0) or 0
        if current > 0 and current not in used:
            return
        number = 1
        while number in used:
            number += 1
        wf_node.insights_number = number

    def add_node(self, wf_node, pos):
        wf_node.set_position(pos)
        self.workflow_nodes.append(wf_node)
        self._assign_insights_number(wf_node)
        item_cls = _NODE_ITEM_MAP.get(wf_node.node_type, NodeItem)
        if item_cls in (NodeItem,):
            ni = item_cls(wf_node)
        else:
            ni = item_cls(wf_node, self.parent_window)
        ni.setPos(pos)
        self.addItem(ni)
        self.node_items[wf_node] = ni
        # Nodes that pull their own inputs from the scene graph (Particle
        # Filter, Temp Node) need a back-reference to it — hand it over here
        # so it survives duplication and project load, not just interactive
        # placement.
        if hasattr(wf_node, 'scene_ref'):
            wf_node.scene_ref = self
        if not self._undoing:
            self._undo_stack.append(('add_node', {'wf_node': wf_node}))
            ual = _ual()
            if ual:
                ual.log_action('DATA_OP', f'Added node: {wf_node.title}',
                               {'node_type': wf_node.node_type,
                                'total_nodes': len(self.workflow_nodes)})
        return wf_node, ni

    def _reaches(self, start, target):
        """True if ``target`` is reachable downstream from ``start``.

        Walks outgoing links only. Used by add_link to reject a back-edge
        before it closes a cycle: if the prospective sink can already reach
        the prospective source, wiring source -> sink would form a loop.
        """
        seen = set()
        stack = [start]
        while stack:
            n = stack.pop()
            if n is target:
                return True
            if id(n) in seen:
                continue
            seen.add(id(n))
            for lk in self.workflow_links:
                if lk.source_node is n:
                    stack.append(lk.sink_node)
        return False

    def _direct_link_allowed(self, src_node, snk_node):
        """Whether src_node -> snk_node is a valid link on its own terms.

        Ignores cardinality and cycles (those are separate checks in
        add_link). Assumes NEITHER endpoint is a Temp Node — see
        _check_link_allowed, which resolves through a temp to its real
        peer(s) before ever reaching here.

        Returns:
            tuple: (allowed (bool), refusal_message (str or None)) — the
                message is only set for a Particle Classifier rule
                violation (worth surfacing to the user); a plain family
                mismatch returns (False, None), same as the existing
                silent-rejection convention for that case.
        """
        refusal = validate_classifier_link(src_node, snk_node)
        if refusal:
            return False, refusal
        # Type compatibility: the source's output family must match the
        # sink's input family (see _NODE_IO_FAMILIES). Blocks nonsensical
        # wiring like sample→sample or filter→sample-selector.
        src_out = _io_families(src_node)[1]
        snk_in = _io_families(snk_node)[0]
        if src_out is None or snk_in is None or src_out != snk_in:
            return False, None
        return True, None

    def _temp_real_peers(self, temp, direction, _seen=None):
        """The real (non-temp) node(s) currently wired to ``temp`` on
        ``direction`` ('upstream' or 'downstream'), walking transparently
        through any chained temp nodes.

        Returns [] when nothing is connected that way — a temp with an
        empty side imposes no constraint on that side at all. Temp Nodes
        have never shipped in any prior release, so there is no legacy
        behavior to preserve here: a disconnected temp being a blank slate
        is the correct starting position, not a compatibility shim (see
        _check_link_allowed).

        Args:
            temp (WorkflowNode): A temp_pass_through node.
            direction (str): 'upstream' or 'downstream'.
            _seen (set): Internal recursion guard (temp identities already
                visited), so a temp accidentally chained back on itself
                can't recurse forever.

        Returns:
            list: Real (non-temp) WorkflowNode peers, possibly empty.
        """
        if _seen is None:
            _seen = set()
        if id(temp) in _seen:
            return []
        _seen.add(id(temp))
        out = []
        if direction == 'upstream':
            links = [lk for lk in self.workflow_links if lk.sink_node is temp]
        else:
            links = [lk for lk in self.workflow_links if lk.source_node is temp]
        for lk in links:
            peer = lk.source_node if direction == 'upstream' else lk.sink_node
            if getattr(peer, 'node_type', None) == 'temp_pass_through':
                out.extend(self._temp_real_peers(peer, direction, _seen))
            else:
                out.append(peer)
        return out

    def _check_link_allowed(self, src_node, snk_node):
        """Temp-aware connectivity check wrapping _direct_link_allowed.

        A Temp Node is fully transparent: connecting something to its
        empty side is validated against whatever real node is CURRENTLY
        wired to its OTHER side, as if the temp weren't there at all — not
        against the temp itself. A side with nothing connected yet
        imposes no constraint (see _temp_real_peers). This is what makes
        e.g. ``classifier -> temp -> classifier`` correctly rejected
        (temp's upstream peer, the first classifier, isn't an allowed
        upstream type for the second) while ``filter -> temp ->
        classifier`` is correctly allowed, and why disconnecting one side
        of a temp frees up what the other side can newly accept.

        Returns:
            tuple: (allowed (bool), refusal_message (str or None))
        """
        if getattr(src_node, 'node_type', None) == 'temp_pass_through':
            peers = self._temp_real_peers(src_node, 'upstream')
            if not peers:
                return True, None
            for peer in peers:
                ok, reason = self._check_link_allowed(peer, snk_node)
                if not ok:
                    return ok, reason
            return True, None
        if getattr(snk_node, 'node_type', None) == 'temp_pass_through':
            peers = self._temp_real_peers(snk_node, 'downstream')
            if not peers:
                return True, None
            for peer in peers:
                ok, reason = self._check_link_allowed(src_node, peer)
                if not ok:
                    return ok, reason
            return True, None
        return self._direct_link_allowed(src_node, snk_node)

    def add_link(self, src_node, src_ch, snk_node, snk_ch):
        for lk in self.workflow_links:
            if (lk.source_node == src_node and lk.sink_node == snk_node
                    and lk.source_channel == src_ch and lk.sink_channel == snk_ch):
                return None
        if self._enforce_connection_rules:
            ok, refusal = self._check_link_allowed(src_node, snk_node)
            if not ok:
                if refusal:
                    involves_temp = (
                        getattr(src_node, 'node_type', None) == 'temp_pass_through'
                        or getattr(snk_node, 'node_type', None) == 'temp_pass_through')
                    if involves_temp:
                        refusal = (
                            "This connection isn't allowed, based on what "
                            "the Temp Node is already wired to: " + refusal)
                    _itk_log.warning(
                        "Blocked link %s -> %s: %s",
                        getattr(src_node, 'title', src_node),
                        getattr(snk_node, 'title', snk_node), refusal)
                    QMessageBox.warning(
                        self.views()[0] if self.views() else None,
                        "Connection Not Allowed", refusal)
                return None
            # Cardinality: a node that reads a single overwritable input slot
            # can't take a second incoming link (it would silently lose the
            # tug-of-war). Multi-input nodes (Particle Filter, Particle
            # Classifier — both walk every input link themselves) opt out via
            # supports_multi_input.
            if not getattr(snk_node, 'supports_multi_input', False):
                for lk in self.workflow_links:
                    if lk.sink_node is snk_node and lk.sink_channel == snk_ch:
                        return None
            # Acyclicity: data flows strictly source -> sink. The graph is a
            # DAG (flush_data_flow topologically sorts it; every
            # get_output_data pulls upstream recursively). A back-edge that
            # closes a loop — including a node onto itself — makes those pulls
            # recurse until RecursionError, which get_output_data's broad
            # except swallows into a silent None: the graph would look
            # connected while producing nothing, at ~1000-deep-stack cost per
            # recompute. Reject it at creation, like an illegal type or an
            # over-subscribed input. (Only enforced interactively — project
            # load disables these rules, and flush tolerates a stray cycle.)
            if src_node is snk_node or self._reaches(snk_node, src_node):
                return None
        # Validate everything BEFORE mutating workflow_links — otherwise a
        # failed add (e.g. undo replaying a link whose endpoint node no
        # longer exists) would leave a "ghost" link: present in
        # workflow_links (so Manage Connections and data-flow both see it as
        # connected) but with no LinkItem drawn and no way to remove or
        # reconnect it (the dedup check above would reject the redraw).
        si = self.node_items.get(src_node)
        di = self.node_items.get(snk_node)
        if not si or not di:
            return None
        sa = si.get_anchor(src_ch)
        da = di.get_anchor(snk_ch)
        if not (sa and da):
            return None
        wl = WorkflowLink(src_node, src_ch, snk_node, snk_ch)
        li = LinkItem()
        li.set_workflow_link(wl)
        self.workflow_links.append(wl)
        li.set_source_anchor(sa)
        li.set_sink_anchor(da)
        self.addItem(li)
        self.link_items[wl] = li
        if not self._undoing:
            self._undo_stack.append(('add_link', {'li': li}))
            ual = _ual()
            if ual:
                ual.log_action('DATA_OP',
                               f'Connected: {src_node.title} → {snk_node.title}',
                               {'source': src_node.title,
                                'source_type': src_node.node_type,
                                'sink': snk_node.title,
                                'sink_type': snk_node.node_type,
                                'total_links': len(self.workflow_links)})
        QApplication.processEvents()
        self._trigger_data_flow(wl)
        # After a genuine user connection into a node that cares (e.g. a
        # Particle Filter), let it reconcile its saved per-sample settings
        # against the newly connected source — a duplicated filter wired to
        # a different sample wipes to a blank slate, a partial match warns.
        # Deferred so any dialog opens after this connect event settles, and
        # skipped during undo/project-load (those aren't user rewiring).
        if (self._enforce_connection_rules and not self._undoing
                and hasattr(snk_node, 'reconcile_incoming')):
            QTimer.singleShot(
                0, lambda n=snk_node, l=wl: n.reconcile_incoming(
                    self.parent_window, new_link=l))
        return wl

    def _trigger_data_flow(self, wl):
        # Suppressed during bulk restore: add_link is called once per saved
        # link, and pushing here would recompute each source node's output
        # once PER outgoing link (a filter feeding N plots computes N times,
        # dragging its own upstream along each time). flush_data_flow() does
        # a single per-node pass instead once every link exists.
        if self._suppress_data_flow:
            return
        try:
            data = wl.get_data()
            if hasattr(wl.sink_node, 'process_data'):
                wl.sink_node.process_data(data)
        except Exception as e:
            _itk_log.exception("Handled exception in _trigger_data_flow")
            _itk_log.error(f"Data flow error: {e}")

    def _on_units_changed(self, *_):
        """Send every node's data again so each figure redraws in the new units."""
        try:
            self.flush_data_flow()
        except RuntimeError:
            try:
                units.unitsChanged.disconnect(self._on_units_changed)
            except (RuntimeError, TypeError):
                pass

    def refresh_sources(self, changed_samples=None, progress=None):
        """Recalculate the sample, Multi-Sample and Batch nodes that use changed samples.

        Each sample node calculates in a background thread, like after OK in
        its dialog, and then hands its data to the nodes it feeds. A Batch
        node gathers its windows on the GUI thread, since it reads the open
        windows; the sample nodes it feeds then follow in the background.

        Args:
            changed_samples (set | None): Changed sample names; every sample
                when None.
            progress (callable | None): Called as ``progress(remaining, total)``
                whenever a node finishes.
        """
        feeds = {lk.source_node for lk in self.workflow_links}
        batch_fed = {lk.sink_node for lk in self.workflow_links
                     if getattr(lk.source_node, 'node_type', None) == 'batch_sample_selector'}
        jobs, followers = [], {}
        for wf, item in list(self.node_items.items()):
            uses = getattr(item, 'samples_used', None)
            if uses is None or wf not in feeds or wf in batch_fed:
                continue
            used = uses()
            if used is not None and not used:
                continue
            if changed_samples is not None and used is not None and not (used & changed_samples):
                continue
            jobs.append(item)
            if wf.node_type == 'batch_sample_selector':
                followers[item] = [self.node_items[lk.sink_node] for lk in self.workflow_links
                                   if lk.source_node is wf and lk.sink_node in feeds
                                   and hasattr(self.node_items.get(lk.sink_node), 'samples_used')]
        total = len(jobs) + sum(len(v) for v in followers.values())
        state = {'remaining': total}

        def done(item):
            state['remaining'] -= 1
            for follower in followers.pop(item, []):
                follower._after_calc = done
                follower._run_calculation_async()
            if progress:
                progress(state['remaining'], total)

        if progress:
            progress(total, total)
        for item in jobs:
            if item.workflow_node.node_type == 'batch_sample_selector':
                item._trigger()
                done(item)
            else:
                item._after_calc = done
                item._run_calculation_async()

    def refresh_attention(self):
        """Let every node start or stop its pulsing ring, e.g. after samples were added."""
        for item in list(self.node_items.values()):
            try:
                item.refresh_attention()
            except RuntimeError:
                pass

    def flush_data_flow(self):
        """Push each node's output to its sinks exactly once, sources first.

        Used after a bulk restore (see _deserialize_canvas_state): computes
        every node's ``get_output_data()`` a single time and distributes it
        to all its sinks, instead of add_link's per-link recompute. Ordered
        so a node is processed after the nodes feeding it, so each level's
        input is populated before it computes.

        Runs with ``_suppress_data_flow`` set for its whole duration. The
        ``process_data`` calls below make each node emit
        ``configuration_changed``, and nodes that auto-forward on that signal
        (see ``ParticleClassifierNodeItem._schedule_downstream_push``) would
        otherwise queue a second, redundant push of the chain this pass is
        already walking in topological order.
        """
        prev_suppress = self._suppress_data_flow
        self._suppress_data_flow = True
        try:
            self._flush_data_flow_inner()
        finally:
            self._suppress_data_flow = prev_suppress

    def _flush_data_flow_inner(self):
        """The topological push itself; see :meth:`flush_data_flow`."""
        # Kahn topological order over the workflow graph.
        nodes = list(self.workflow_nodes)
        indeg = {n: 0 for n in nodes}
        outgoing = {n: [] for n in nodes}
        for lk in self.workflow_links:
            if lk.source_node in indeg and lk.sink_node in indeg:
                indeg[lk.sink_node] += 1
                outgoing[lk.source_node].append(lk)
        queue = [n for n in nodes if indeg[n] == 0]
        order = []
        while queue:
            n = queue.pop()
            order.append(n)
            for lk in outgoing[n]:
                indeg[lk.sink_node] -= 1
                if indeg[lk.sink_node] == 0:
                    queue.append(lk.sink_node)
        # A cycle (shouldn't happen) would leave nodes out of `order`; append
        # them so their sinks still get pushed rather than silently skipped.
        order.extend(n for n in nodes if n not in order)

        # Memoize get_output_data for this pass only. ParticleFilterNode and
        # TempPassThroughNode don't read the value pushed below at all — they
        # pull their own upstream fresh by walking scene.workflow_links
        # (_pull_upstream_all / WorkflowLink.get_data), every time they're
        # asked, regardless of who's asking or how many times. Without this,
        # a branching pipeline of such nodes (a completely normal shape for
        # a canvas built up over months — chained filters fanning out to
        # several plots each) recomputes every shared ancestor once per
        # downstream path, compounding with depth AND fan-out — confirmed by
        # a depth-4/branch-2 test tree computing 30 filters 104 times, and
        # this is what turned into real multi-minute hangs on an actual
        # project with real particle counts instead of this test's stub
        # data. Instance-level monkeypatch, restored in `finally` so normal
        # interactive use (which deliberately always recomputes fresh, to
        # avoid the stale-data bugs this project has repeatedly hit) is
        # completely unaffected outside this one call.
        cache = {}
        originals = {}
        for n in nodes:
            if hasattr(n, 'get_output_data'):
                originals[n] = n.get_output_data

                def _memoized(node=n, orig=originals[n]):
                    if node not in cache:
                        try:
                            cache[node] = orig()
                        except Exception:
                            _itk_log.exception(
                                "Handled exception in flush_data_flow")
                            cache[node] = None
                    return cache[node]
                n.get_output_data = _memoized

        try:
            for n in order:
                links = outgoing.get(n) or []
                if not links:
                    continue
                try:
                    data = n.get_output_data() if hasattr(n, 'get_output_data') else None
                except Exception:
                    _itk_log.exception("Handled exception in flush_data_flow")
                    data = None
                for lk in links:
                    try:
                        if hasattr(lk.sink_node, 'process_data'):
                            lk.sink_node.process_data(data)
                    except Exception:
                        _itk_log.exception("Handled exception in flush_data_flow")
        finally:
            for n, orig in originals.items():
                n.get_output_data = orig

    def add_node_of_type(self, ntype, scene_pos):
        """Create a node of ``ntype`` at ``scene_pos``, snapped to the grid.

        Same result as dragging it in from the palette.

        Args:
            ntype (str): Node type key, as used by the palette.
            scene_pos (QPointF): Where to place it.
        """
        factory = _NODE_FACTORIES.get(ntype)
        if not factory:
            return
        gs = DS.GRID_SIZE
        snapped = QPointF(round(scene_pos.x() / gs) * gs, round(scene_pos.y() / gs) * gs)
        self.add_node(factory(self.parent_window), snapped)
        if ntype == "particle_classifier":
            QTimer.singleShot(0, lambda: maybe_show_classifier_onboarding(self.parent_window))

    def contextMenuEvent(self, event):
        """Right-click on empty canvas space → canvas context menu."""
        items = self.items(event.scenePos())
        if any(isinstance(i, (NodeItem, LinkItem, StickyNoteItem)) for i in items):
            super().contextMenuEvent(event)
            return
        menu = QMenu()
        menu.setStyleSheet(NodeItem._ctx_menu_style())
        add_actions = {}
        group_icons = {
            "DATA PROCESSING": ('fa6s.flask', DS.INDIGO),
            "VISUALIZATION": ('fa6s.chart-column', DS.ORANGE),
            "AI & ANALYTICS": ('fa6s.wand-magic-sparkles', DS.PINK),
        }
        for title, entries in _palette_groups():
            label = title.title().replace('Ai ', 'AI ').replace('&', '&&')
            icon_name, icon_color = group_icons.get(title, ('fa6s.plus', DS.ACCENT))
            sub = menu.addMenu(qta.icon(icon_name, color=icon_color), f"  Add {label}")
            sub.setStyleSheet(NodeItem._ctx_menu_style())
            for txt, ntype, icon, color in entries:
                act = sub.addAction(qta.icon(icon, color=color), f"  {txt}")
                add_actions[act] = ntype
        menu.addSeparator()
        note_act = menu.addAction(
            qta.icon('fa6s.note-sticky', color=DS.WARNING), "  Add Note")
        arrange_act = menu.addAction(
            qta.icon('fa6s.wand-magic-sparkles', color=DS.ACCENT), "  Arrange  (Ctrl+L)")
        arrange_act.setEnabled(len(self.node_items) > 1)
        menu.addSeparator()
        undo_act = menu.addAction(
            qta.icon('fa6s.rotate-left', color=DS.ACCENT), "  Undo  (Ctrl+Z)")
        undo_act.setEnabled(bool(self._undo_stack))
        result = menu.exec(event.screenPos())
        if result in add_actions:
            self.add_node_of_type(add_actions[result], event.scenePos())
        elif result == note_act:
            note = StickyNoteItem()
            note.setPos(event.scenePos())
            self.addItem(note)
        elif result == arrange_act:
            self.arrange_nodes()
        elif result == undo_act:
            self.undo()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            item = self.itemAt(event.scenePos(), self.views()[0].transform() if self.views() else QTransform())
            cur = item
            while cur and not isinstance(cur, AnchorPoint):
                cur = cur.parentItem()
            if isinstance(cur, AnchorPoint) and not cur.is_input:
                self._start_drag(cur, event.scenePos())
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.dragging_connection and self.temp_link_item:
            pos = event.scenePos()
            near = self._nearest_candidate(pos, 70)
            if near is not None:
                if getattr(self, '_snap_anchor', None) is not near:
                    if getattr(self, '_snap_anchor', None) is not None:
                        self._snap_anchor.set_drag_target('candidate')
                    near.set_drag_target('snap')
                    self._snap_anchor = near
                if self.temp_link_item.sink_anchor:
                    self.temp_link_item.sink_anchor.setPos(near.scenePos())
            else:
                if getattr(self, '_snap_anchor', None) is not None:
                    self._snap_anchor.set_drag_target('candidate')
                    self._snap_anchor = None
                if self.temp_link_item.sink_anchor:
                    self.temp_link_item.sink_anchor.setPos(pos)
        else:
            self._update_near_port(event.scenePos())
            super().mouseMoveEvent(event)

    def _update_near_port(self, pos):
        """Grow the port closest to the pointer, and shrink the one it left.

        Args:
            pos (QPointF): Pointer position in scene coordinates.
        """
        r = DS.PORT_NEAR_R
        best, bestd = None, float(r) * float(r)
        for it in self.items(QRectF(pos.x() - r, pos.y() - r, 2 * r, 2 * r)):
            if isinstance(it, AnchorPoint) and it.parentItem() is not None:
                ap = it.scenePos()
                d = (ap.x() - pos.x()) ** 2 + (ap.y() - pos.y()) ** 2
                if d < bestd:
                    best, bestd = it, d
        old = getattr(self, '_near_port', None)
        if best is old:
            return
        if old is not None:
            try:
                old.set_near(False)
            except RuntimeError:
                _itk_log.debug("Near port was already deleted")
        if best is not None:
            best.set_near(True)
        self._near_port = best

    def mouseReleaseEvent(self, event):
        if self.dragging_connection:
            self._end_drag(event.scenePos())
        else:
            super().mouseReleaseEvent(event)

    def _nearest_candidate(self, pos, radius):
        """Closest highlighted input anchor to ``pos`` within ``radius``, or None."""
        best, bestd = None, float(radius) * float(radius)
        for a in getattr(self, '_candidate_anchors', []):
            try:
                ap = a.scenePos()
                dx, dy = ap.x() - pos.x(), ap.y() - pos.y()
                d = dx * dx + dy * dy
                if d < bestd:
                    bestd, best = d, a
            except Exception:
                pass
        return best

    def _start_drag(self, anchor, pos):
        """Begin a connection drag from ``anchor``.

        Every valid input anchor on other nodes is highlighted as a candidate
        drop target so the connection is easy to land.
        """
        self._update_near_port(QPointF(-1e9, -1e9))
        self.dragging_connection = True
        self.drag_start_anchor = anchor
        self.temp_link_item = LinkItem()
        self.temp_link_item.set_source_anchor(anchor)
        self.temp_link_item.setZValue(100)
        ta = AnchorPoint(None, "temp", is_input=True)
        ta.setPos(pos)
        self.addItem(ta)
        self.temp_link_item.set_sink_anchor(ta)
        self.addItem(self.temp_link_item)
        src_node = anchor.parentItem()
        self._candidate_anchors = [
            it for it in self.items()
            if isinstance(it, AnchorPoint) and it.is_input
            and it.parentItem() is not None and it.parentItem() is not src_node]
        for a in self._candidate_anchors:
            a.set_drag_target('candidate')
        self._snap_anchor = None

    def _end_drag(self, pos):
        """Finish a connection drag.

        Connects to whatever the wire snapped to, or the nearest candidate port,
        so the user need not release exactly on the small anchor dot.
        """
        target = getattr(self, '_snap_anchor', None) or self._nearest_candidate(pos, 70)
        for a in getattr(self, '_candidate_anchors', []):
            try:
                a.set_drag_target('none')
            except Exception:
                pass
        self._candidate_anchors = []
        self._snap_anchor = None

        if self.temp_link_item:
            if self.temp_link_item.sink_anchor:
                self.removeItem(self.temp_link_item.sink_anchor)
            self.removeItem(self.temp_link_item)
            self.temp_link_item = None

        if target is None:
            for item in self.items(pos, Qt.IntersectsItemShape, Qt.DescendingOrder):
                if isinstance(item, AnchorPoint) and item.is_input and item != self.drag_start_anchor:
                    target = item
                    break

        if target and self.drag_start_anchor:
            sni = self.drag_start_anchor.parentItem()
            dni = target.parentItem()
            if sni and dni and sni != dni:
                swf = next((w for w, i in self.node_items.items() if i == sni), None)
                dwf = next((w for w, i in self.node_items.items() if i == dni), None)
                if swf and dwf:
                    self.add_link(swf, self.drag_start_anchor.channel_name,
                                  dwf, target.channel_name)

        self.dragging_connection = False
        self.drag_start_anchor = None

class EnhancedCanvasView(QGraphicsView):

    zoom_changed = Signal(float)

    def __init__(self, parent_window=None):
        super().__init__()
        self.parent_window = parent_window
        self.scene = EnhancedCanvasScene(parent_window)
        self.setScene(self.scene)

        self.setDragMode(QGraphicsView.RubberBandDrag)
        self.setRenderHint(QPainter.Antialiasing)
        self.setRenderHint(QPainter.SmoothPixmapTransform)
        self.setAcceptDrops(True)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorUnderMouse)
        self.setFocusPolicy(Qt.StrongFocus)

        self._apply_view_theme()
        self._view_theme_handler = self._safe_apply_view_theme
        _app_theme.themeChanged.connect(self._view_theme_handler)
        self.destroyed.connect(self._view_disconnect_theme)

        self._zoom = 1.0
        self._panning = False
        self._pan_start = QPoint()
        self._setup_shortcuts()

    def _apply_view_theme(self):
        p = _app_theme.palette
        self.setStyleSheet(
            f"QGraphicsView {{ background: {p.bg_primary}; border: none; }}")
        self.viewport().update()

    def _safe_apply_view_theme(self):
        try:
            self._apply_view_theme()
        except RuntimeError:
            _itk_log.exception("Handled exception in _safe_apply_view_theme")

    def _view_disconnect_theme(self):
        try:
            _app_theme.themeChanged.disconnect(self._view_theme_handler)
        except Exception:
            _itk_log.exception("Handled exception in _view_disconnect_theme")

    def _setup_shortcuts(self):
        QShortcut(QKeySequence.Delete, self).activated.connect(
            self.scene.delete_selected_items)
        QShortcut(QKeySequence("Ctrl+C"), self).activated.connect(
            self.scene.duplicate_selected_nodes)
        QShortcut(QKeySequence.SelectAll, self).activated.connect(
            self.scene.select_all_items)
        QShortcut(QKeySequence("Escape"), self).activated.connect(
            self.scene.clearSelection)
        QShortcut(QKeySequence.Undo, self).activated.connect(
            self.scene.undo)

    MIN_ZOOM = 0.1
    MAX_ZOOM = 5.0

    @staticmethod
    def _is_trackpad(event):
        """Whether a wheel event comes from a trackpad swipe rather than a mouse wheel."""
        try:
            if event.phase() != Qt.NoScrollPhase:
                return True
        except Exception:
            pass
        return not event.pixelDelta().isNull()

    def wheelEvent(self, event: QWheelEvent):
        """Swipe on a trackpad to move around; pinch, Cmd/Ctrl + scroll or a mouse wheel to zoom."""
        mods = event.modifiers()
        zoom_key = bool(mods & (Qt.ControlModifier | Qt.MetaModifier))
        if self._is_trackpad(event) and not zoom_key:
            super().wheelEvent(event)
            return
        dy = event.angleDelta().y() or event.pixelDelta().y()
        if dy:
            self._zoom_by(1.15 ** max(-3.0, min(3.0, dy / 120.0)))
        event.accept()

    def viewportEvent(self, event):
        """Zoom on a trackpad pinch."""
        if event.type() == QEvent.NativeGesture:
            try:
                if event.gestureType() == Qt.ZoomNativeGesture:
                    self._zoom_by(1.0 + float(event.value()))
                    return True
            except Exception:
                _itk_log.exception("Handled exception in pinch zoom")
        return super().viewportEvent(event)

    def _zoom_by(self, factor):
        """Zoom by *factor*, kept between MIN_ZOOM and MAX_ZOOM."""
        self.set_zoom(self._zoom * factor)

    def set_zoom(self, value):
        value = max(self.MIN_ZOOM, min(self.MAX_ZOOM, float(value)))
        factor = value / self._zoom
        if abs(factor - 1.0) < 1e-6:
            return
        self._zoom = value
        self.scale(factor, factor)
        self.zoom_changed.emit(self._zoom)

    def fit_content(self):
        self.scene.fit_scene_rect()
        items_rect = self.scene.itemsBoundingRect().adjusted(-60, -60, 60, 60)
        if items_rect.isNull():
            return
        self.fitInView(items_rect, Qt.KeepAspectRatio)
        self._zoom = self.transform().m11()
        self.zoom_changed.emit(self._zoom)

    def mousePressEvent(self, event):
        if event.button() == Qt.MiddleButton:
            self._panning = True
            self._pan_start = event.pos()
            self.setCursor(Qt.ClosedHandCursor)
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._panning:
            delta = event.pos() - self._pan_start
            self._pan_start = event.pos()
            self.horizontalScrollBar().setValue(
                self.horizontalScrollBar().value() - delta.x())
            self.verticalScrollBar().setValue(
                self.verticalScrollBar().value() - delta.y())
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MiddleButton:
            self._panning = False
            self.setCursor(Qt.ArrowCursor)
            return
        super().mouseReleaseEvent(event)

    def drawBackground(self, painter, rect):
        p = _app_theme.palette
        painter.fillRect(rect, QColor(p.bg_primary))

        gs = DS.GRID_SIZE
        if _app_theme.is_dark:
            dot = QColor(255, 255, 255, DS.GRID_DOT_ALPHA)
        else:
            dot = QColor(0, 0, 0, 40)

        painter.setPen(QPen(dot, 1.5))
        left = int(rect.left()) - (int(rect.left()) % gs)
        top  = int(rect.top())  - (int(rect.top())  % gs)
        y = top
        while y < rect.bottom():
            x = left
            while x < rect.right():
                painter.drawPoint(x, y)
                x += gs
            y += gs

    def drawForeground(self, painter, rect):
        """Draw a centered hint while the canvas has no result blocks yet."""
        super().drawForeground(painter, rect)
        try:
            scene = self.scene
            if getattr(scene, 'workflow_nodes', None):
                return
            if any(isinstance(i, (NodeItem, StickyNoteItem)) for i in scene.items()):
                return
            p = _app_theme.palette
            center = self.mapToScene(self.viewport().rect().center())
            cx, cy = center.x(), center.y()
            painter.save()
            painter.setPen(QPen(QColor(p.text_secondary)))
            f = painter.font()
            f.setPointSize(15)
            f.setBold(True)
            painter.setFont(f)
            painter.drawText(
                QRectF(cx - 240, cy - 30, 480, 30),
                Qt.AlignCenter, "Drag a result block onto the canvas to begin")
            f.setPointSize(11)
            f.setBold(False)
            painter.setFont(f)
            painter.setPen(QPen(QColor(p.text_muted)))
            painter.drawText(
                QRectF(cx - 240, cy + 4, 480, 24),
                Qt.AlignCenter,
                "Choose a visualization from the panel on the left, then connect a sample")
            painter.restore()
        except Exception:
            _itk_log.debug("canvas empty hint skipped")

    def _drag_node_type(self, event):
        """Return the node type carried by a drag/drop event, or None.

        Reads it from the mime data when possible, and falls back to the
        module-level holder set by the palette. The mime-data access is
        guarded because PySide6 can hand back a wrapper of the wrong type
        here; letting that raise inside the event handler leaves Qt's drag
        state half-initialised ("drag leave received before drag enter").

        Returns:
            str | None: The dragged node type, or None if not a node drag.
        """
        md = event.mimeData()
        has_text = getattr(md, "hasText", None)
        if callable(has_text):
            try:
                if has_text():
                    text = md.text()
                    if text:
                        return text
            except (AttributeError, RuntimeError):
                _itk_log.exception("Handled exception in _drag_node_type")
        return _PENDING_DRAG_NODE_TYPE

    def dragEnterEvent(self, event):
        if self._drag_node_type(event):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if self._drag_node_type(event):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        ntype = self._drag_node_type(event)
        if not ntype:
            event.ignore()
            return
        sp = self.mapToScene(event.pos())
        gs = DS.GRID_SIZE
        snapped = QPointF(round(sp.x() / gs) * gs, round(sp.y() / gs) * gs)

        factory = _NODE_FACTORIES.get(ntype)
        if factory:
            wf = factory(self.parent_window)
            self.scene.add_node(wf, snapped)
            if ntype == "particle_classifier":
                # Fresh node just dragged in by the user (never fires for
                # project-load deserialization or node duplication, which
                # don't go through this drop handler) -- design §10.
                # Deferred to the next event-loop turn: this dropEvent runs
                # INSIDE the palette drag source's QDrag.exec_() nested loop
                # (mouse still grabbed by the drag), and opening a modal
                # there is the same "modal launched while another loop owns
                # the input grab" hazard that broke the color picker's
                # click handling earlier. Firing after the drop unwinds and
                # releases the grab avoids it.
                QTimer.singleShot(
                    0, lambda: maybe_show_classifier_onboarding(
                        self.parent_window))
            event.acceptProposedAction()
        else:
            event.ignore()

    def keyPressEvent(self, event):
        self.scene.keyPressEvent(event)
        super().keyPressEvent(event)


ParticleFilterNodeItem = build_particle_filter_node_item()
ParticleClassifierNodeItem = build_particle_classifier_node_item()


_NODE_FACTORIES = {
    "sample_selector":              SampleSelectorNode,
    "multiple_sample_selector":     MultipleSampleSelectorNode,
    "batch_sample_selector":        BatchSampleSelectorNode,
    "particle_filter":              ParticleFilterNode,
    "temp_pass_through":            TempPassThroughNode,
    "particle_classifier":          ParticleClassifierNode,
    "histogram_plot":               HistogramPlotNode,
    "element_bar_chart_plot":       ElementBarChartPlotNode,
    "correlation_plot":             CorrelationPlotNode,
    "box_plot":                     BoxPlotNode,
    "molar_ratio_plot":             MolarRatioPlotNode,
    "pie_chart_plot":               PieChartPlotNode,
    "element_composition_plot":     ElementCompositionPlotNode,
    "heatmap_plot":                 HeatmapPlotNode,
    "isotopic_ratio_plot":          IsotopicRatioPlotNode,
    "triangle_plot":                TrianglePlotNode,
    "single_multiple_element_plot": SingleMultipleElementPlotNode,
    "clustering_plot":              ClusteringPlotNode,
    "ai_assistant":                 AIAssistantNode,
    "correlation_matrix":           CorrelationMatrixNode,
    "concentration_comparison":     ConcentrationComparisonNode,
    "network_diagram":              NetworkDiagramNode,
    "figure_builder":               FigureBuilderNode,
}

_NODE_ITEM_MAP = {
    "sample_selector":              SampleSelectorNodeItem,
    "multiple_sample_selector":     MultipleSampleSelectorNodeItem,
    "batch_sample_selector":        BatchSampleSelectorNodeItem,
    "particle_filter":              ParticleFilterNodeItem,
    "particle_classifier":          ParticleClassifierNodeItem,
    "histogram_plot":               HistogramPlotNodeItem,
    "element_bar_chart_plot":       ElementBarChartPlotNodeItem,
    "correlation_plot":             CorrelationPlotNodeItem,
    "box_plot":                     BoxPlotNodeItem,
    "molar_ratio_plot":             MolarRatioPlotNodeItem,
    "pie_chart_plot":               PieChartPlotNodeItem,
    "element_composition_plot":     ElementCompositionPlotNodeItem,
    "heatmap_plot":                 HeatmapPlotNodeItem,
    "isotopic_ratio_plot":          IsotopicRatioPlotNodeItem,
    "triangle_plot":                TrianglePlotNodeItem,
    "single_multiple_element_plot": SingleMultipleElementPlotNodeItem,
    "clustering_plot":              ClusteringPlotNodeItem,
    "ai_assistant":                 AIAssistantNodeItem,
    "correlation_matrix":           CorrelationMatrixNodeItem,
    "concentration_comparison":     ConcentrationComparisonNodeItem,
    "network_diagram":              NetworkDiagramNodeItem,
    "figure_builder":               FigureBuilderNodeItem,
}

#: Every Visualization-category node type (mirrors the palette's
#: "VISUALIZATION" group in NodePalette._setup — category membership has
#: no runtime field on the node classes themselves, so this list is the
#: source of truth for "is this a viz node" checks, e.g. classifier
#: downstream-connectivity validation).
_VIZ_NODE_TYPES = frozenset({
    "histogram_plot", "element_bar_chart_plot", "box_plot",
    "correlation_plot", "pie_chart_plot", "element_composition_plot",
    "heatmap_plot", "molar_ratio_plot", "isotopic_ratio_plot",
    "triangle_plot", "single_multiple_element_plot", "clustering_plot",
    "correlation_matrix", "concentration_comparison", "network_diagram",
    "figure_builder",
})


def validate_classifier_link(src_node, snk_node):
    """Check a proposed link against Particle Classifier connectivity rules.

    Design §2: upstream limited to Particle Filter / Single Sample /
    Multiple Sample; downstream limited to Visualization-category nodes,
    excluding only AI Data Assistant (permanently, unrelated reason --
    feeding classifier-relabeled particles into a general-purpose LLM
    assistant isn't a supported use case). ``WIP_EXCLUDED_DOWNSTREAM_TYPES``
    was emptied 2026-08-24 (see ``tools/particle_classifier_node.py`` and
    the classifier review notes' "Classifier -> viz plotting correctness"
    section) -- connectivity is unblocked for every Visualization node even
    though several of them aren't yet scientifically meaningful on
    classifier output; the ``snk_type in WIP_EXCLUDED_DOWNSTREAM_TYPES``
    branch below stays in place as dead code for whenever a specific type
    needs re-excluding. Only fires when one endpoint of the link actually
    is a Particle Classifier node — every other link pair in the app is
    unaffected.

    Args:
        src_node: The link's source ``WorkflowNode``.
        snk_node: The link's sink ``WorkflowNode``.

    Returns:
        str | None: A human-readable refusal reason, or None if the link
            is permitted (including when neither endpoint is a classifier).
    """
    if getattr(snk_node, 'node_type', None) == "particle_classifier":
        if not is_allowed_upstream(getattr(src_node, 'node_type', None)):
            return (
                "Particle Classifier can only accept input from a "
                "Particle Filter, Single Sample, or Multiple Sample node.")
    if getattr(src_node, 'node_type', None) == "particle_classifier":
        snk_type = getattr(snk_node, 'node_type', None)
        if not is_allowed_downstream(snk_type, _VIZ_NODE_TYPES):
            if snk_type in WIP_EXCLUDED_DOWNSTREAM_TYPES:
                title = getattr(snk_node, 'title', None) or "This chart type"
                return (
                    f"Particle Classifier → {title}: this is still a "
                    f"work in progress and is temporarily disabled.")
            if snk_type in EXCLUDED_DOWNSTREAM_TYPES:
                return (
                    "Particle Classifier cannot connect to AI Data "
                    "Assistant nodes.")
            return (
                "Particle Classifier can only connect to Visualization "
                "nodes.")
    return None


class CanvasResultsDialog(QDialog):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent = parent
        self.setWindowTitle("IsotopeTrack — Workflow Builder")
        self.setMinimumSize(1300, 780)
        self.setObjectName("canvasResultsDialog")
        window_glass.attach(self, self._on_glass_active)
        self._apply_chrome_theme()
        _app_theme.themeChanged.connect(self._apply_chrome_theme)
        self._build()
        self._apply_chrome_theme()
        try:
            from tools.memory_probe import watch_canvas
            watch_canvas(self)
        except Exception:
            _itk_log.exception("Could not start the canvas memory readings")
        ual = _ual()
        if ual:
            ual.log_action('NEW_WINDOW', 'Opened Workflow Builder canvas',
                           {'dialog': 'CanvasResultsDialog'})

    def refresh_data(self, changed_samples=None):
        """Update the nodes that use samples whose results changed.

        The canvas window is kept between Results clicks, and its nodes only
        receive data when they are linked. After detection, the linear-range
        filter or a calibration changes the particles, the sample, Multi-Sample
        and Batch nodes that use the changed samples recalculate in the
        background and pass their new data on to the nodes they feed.

        Args:
            changed_samples (set | None): Changed sample names; every sample
                when None.
        """
        try:
            self.canvas.scene.refresh_sources(changed_samples, self._show_refresh_progress)
        except RuntimeError:
            _itk_log.exception("Could not refresh the canvas after the results changed")

    def _show_refresh_progress(self, remaining, total):
        """Show in the status bar how many nodes are still updating.

        Args:
            remaining (int): Nodes still calculating.
            total (int): Nodes being updated.
        """
        if total == 0:
            self.status_label.setText("No node uses the changed samples")
        elif remaining:
            self.status_label.setText(f"Updating nodes… {total - remaining}/{total}")
        else:
            self.status_label.setText(f"Updated {total} node(s)")

    def _apply_chrome_theme(self):
        """Re-style the dialog chrome and its header controls for the current theme.

        The header buttons and title carry their own stylesheets, so they are
        re-applied here too; otherwise they keep the colours of the theme
        that was active when the window opened.
        """
        try:
            self.setStyleSheet(_canvas_chrome_style(getattr(self, '_glass_active', False)))
            for btn in getattr(self, '_tool_buttons', []):
                btn.setStyleSheet(self._tool_btn_style())
            for btn, icon in getattr(self, '_zoom_icons', []):
                btn.setIcon(qta.icon(icon, color=_app_theme.palette.text_primary))
            arr = getattr(self, '_arrange_btn', None)
            if arr is not None:
                arr.setStyleSheet(self._tool_btn_style() + "QPushButton { font-size: 12px; padding: 0 10px; }")
                arr.setIcon(qta.icon('fa6s.wand-magic-sparkles', color=_app_theme.palette.text_primary))
            pbtn = getattr(self, '_palette_btn', None)
            if pbtn is not None:
                pbtn.setIcon(qta.icon('mdi6.dock-left', color=_app_theme.palette.text_primary))
                pbtn.setStyleSheet(
                    "QPushButton { border: none; border-radius: 6px; padding: 4px;"
                    " background: transparent; }"
                    f"QPushButton:hover {{ background: {_app_theme.palette.bg_hover}; }}")
            logo = getattr(self, '_logo', None)
            if logo is not None:
                logo.setStyleSheet(self._logo_style())
            sep = getattr(self, '_header_sep', None)
            if sep is not None:
                sep.setStyleSheet(f"background: {_app_theme.palette.border}; margin: 8px 12px;")
        except RuntimeError:
            pass

    @staticmethod
    def _logo_style():
        return (f"color: {_app_theme.palette.text_primary};"
                f" font-size: 16px; font-weight: 700;"
                f" font-family: '{DS.FONT_FAMILY}';")

    def _on_glass_active(self, inset):
        """Frosted backdrop is on: let the palette column run up under the window buttons.

        The node-list toggle moves into the title row, just right of the window buttons.
        """
        self._palette_top.setFixedHeight(inset)
        self.palette.set_glass(True)
        if inset:
            size = self._palette_btn.width()
            x, y = 78, max(0, (inset - size) // 2)
            geo = window_glass.window_buttons_geometry(self)
            if geo is not None:
                x = int(round(geo[0] + 12))
                y = max(0, int(round(geo[1] - size / 2)))
            self._palette_btn.setParent(self)
            self._palette_btn.move(x, y)
            self._palette_btn.show()
            self._palette_btn.raise_()
        self._apply_chrome_theme()

    _PALETTE_MIN = 150
    _PALETTE_BREATHING = 24
    _PALETTE_CLOSE_PULL = 40
    _INSIGHTS_MAX = 640
    _PALETTE_DEFAULT = 240
    _PALETTE_KEY = "ui/canvas_palette_width"

    def _palette_max_width(self):
        """Widest useful node list: every name visible, nothing more."""
        return max(self._PALETTE_MIN,
                   self.palette.required_width() + self._palette_grip.width() + self._PALETTE_BREATHING)

    def _set_palette_width(self, width):
        """Resize the node list, kept between the minimum and the all-names-visible width."""
        width = int(max(self._PALETTE_MIN, min(width, self._palette_max_width())))
        self._palette_frame.setFixedWidth(width)
        return width

    def _restore_palette_width(self):
        """Apply the width chosen last time, once the buttons know their size."""
        from PySide6.QtCore import QSettings
        try:
            saved = int(QSettings("IsotopeTrack", "IsotopeTrack").value(
                self._PALETTE_KEY, self._PALETTE_DEFAULT))
        except (TypeError, ValueError):
            saved = self._PALETTE_DEFAULT
        self._set_palette_width(saved)

    def _save_palette_width(self):
        """Remember the node list width for the next time the canvas opens."""
        from PySide6.QtCore import QSettings
        QSettings("IsotopeTrack", "IsotopeTrack").setValue(
            self._PALETTE_KEY, self._palette_frame.width())

    def _on_insights_dragged(self, _pos, _index):
        """Dragging the Insights edge past its minimum closes it, like its button."""
        panel = self.insights_panel
        if panel.isVisible() and self._insights_splitter.sizes()[-1] == 0:
            self._insights_btn.click()

    def _toggle_palette(self):
        """Show or hide the node list; nodes stay reachable from the right-click menu."""
        from PySide6.QtCore import QSettings
        visible = not self._palette_frame.isVisible()
        self._palette_frame.setVisible(visible)
        self._palette_btn.raise_()
        QSettings("IsotopeTrack", "IsotopeTrack").setValue("ui/canvas_palette_visible", visible)

    def _restore_panels(self):
        """Reopen the node list and Insights as they were left last time."""
        from PySide6.QtCore import QSettings
        settings = QSettings("IsotopeTrack", "IsotopeTrack")

        def _flag(key, default):
            return str(settings.value(key, default)).lower() not in ("false", "0")

        self._restore_palette_width()
        if not _flag("ui/canvas_palette_visible", True):
            self._palette_frame.setVisible(False)
        try:
            width = int(settings.value("ui/canvas_insights_width", 0))
        except (TypeError, ValueError):
            width = 0
        if width:
            self._insights_prev_w = width
        if _flag("ui/canvas_insights_visible", False) and not self.insights_panel.isVisible():
            self._insights_btn.click()

    def _save_insights_state(self):
        """Remember whether Insights is open and how wide it is."""
        from PySide6.QtCore import QSettings
        settings = QSettings("IsotopeTrack", "IsotopeTrack")
        panel = self.insights_panel
        settings.setValue("ui/canvas_insights_visible", panel.isVisible())
        if panel.isVisible():
            width = self._insights_splitter.sizes()[-1]
            if width >= panel.MIN_WIDTH:
                settings.setValue("ui/canvas_insights_width", width)

    def _build(self):
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        pf = QFrame()
        pf.setObjectName("chromePalette")
        self._palette_frame = pf
        frame_row = QHBoxLayout(pf)
        frame_row.setContentsMargins(0, 0, 0, 0)
        frame_row.setSpacing(0)
        column = QWidget()
        pl = QVBoxLayout(column)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.setSpacing(0)
        self._palette_top = QWidget()
        self._palette_top.setFixedHeight(0)
        pl.addWidget(self._palette_top)
        self.palette = NodePalette(self.parent)
        pl.addWidget(self.palette)
        frame_row.addWidget(column, 1)
        self._palette_grip = _PaletteGrip(self)
        frame_row.addWidget(self._palette_grip)
        outer.addWidget(pf)
        QTimer.singleShot(0, self._restore_panels)
        self._set_palette_width(self._PALETTE_DEFAULT)

        main = QWidget()
        main.setObjectName("chromeMain")
        outer.addWidget(main, 1)
        root = QVBoxLayout(main)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
    
        # ── header bar ─────────────────────────────────────────────────────
        hdr = QFrame()
        hdr.setObjectName("chromeHeader")
        hdr.setFixedHeight(52)
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(16, 0, 16, 0)
    
        self._palette_btn = QPushButton()
        self._palette_btn.setObjectName("paletteToggle")
        self._palette_btn.setFixedSize(28, 28)
        self._palette_btn.setIconSize(QSize(20, 20))
        self._palette_btn.setToolTip("Show or hide the node list")
        self._palette_btn.clicked.connect(self._toggle_palette)
        hl.addWidget(self._palette_btn)
        hl.addStretch()
    
        def _zoom_out():
            self.canvas.set_zoom(self.canvas._zoom / 1.2)
        def _zoom_in():
            self.canvas.set_zoom(self.canvas._zoom * 1.2)
        def _fit():
            self.canvas.fit_content()
    
        zm = QPushButton()
        zm.setIcon(qta.icon('fa6s.minus', color=_app_theme.palette.text_primary))
        zm.setToolTip("Zoom out (Cmd/Ctrl + scroll, or pinch)")
        zm.setFixedSize(30, 30)
        zm.setStyleSheet(self._tool_btn_style())
        zm.clicked.connect(_zoom_out)
        hl.addWidget(zm)
    
        self.zoom_label = QLabel("100%")
        self.zoom_label.setFixedWidth(50)
        self.zoom_label.setAlignment(Qt.AlignCenter)
        hl.addWidget(self.zoom_label)
    
        zp = QPushButton()
        zp.setIcon(qta.icon('fa6s.plus', color=_app_theme.palette.text_primary))
        zp.setToolTip("Zoom in (Cmd/Ctrl + scroll, or pinch)")
        zp.setFixedSize(30, 30)
        zp.setStyleSheet(self._tool_btn_style())
        zp.clicked.connect(_zoom_in)
        hl.addWidget(zp)
    
        fit = QPushButton("Fit")
        fit.setFixedSize(40, 30)
        fit.setStyleSheet(self._tool_btn_style())
        fit.clicked.connect(_fit)
        hl.addWidget(fit)

        def _arrange():
            """Tidy the canvas, then frame the result once the nodes have settled."""
            if self.canvas.scene.arrange_nodes():
                QTimer.singleShot(360, self.canvas.fit_content)

        arr = QPushButton(" Arrange")
        arr.setObjectName("canvasArrange")
        arr.setIcon(qta.icon('fa6s.wand-magic-sparkles', color=_app_theme.palette.text_primary))
        arr.setFixedHeight(30)
        arr.setMinimumWidth(92)
        arr.setToolTip("Tidy the canvas into columns by data flow (Ctrl+L).\nCtrl+Z puts every node back.")
        arr.setStyleSheet(self._tool_btn_style() + "QPushButton { font-size: 12px; padding: 0 10px; }")
        arr.clicked.connect(_arrange)
        hl.addWidget(arr)
        self._arrange_btn = arr
    
        sep = QFrame()
        sep.setFixedWidth(1)
        self._header_sep = sep
        sep.setStyleSheet(f"background: {_app_theme.palette.border}; margin: 8px 12px;")
        hl.addWidget(sep)
        self._tool_buttons = [zm, zp, fit]
        self._zoom_icons = [(zm, 'fa6s.minus'), (zp, 'fa6s.plus')]
    
  
        self._insights_btn = None  
    
        def _clear_and_log():
            """Clear the canvas and record how much was removed."""
            node_count = len(self.canvas.scene.workflow_nodes)
            link_count = len(self.canvas.scene.workflow_links)
            self.clear_canvas()
            ual = _ual()
            if ual:
                ual.log_action('CLICK', 'Cleared canvas',
                               {'nodes_removed': node_count,
                                'links_removed': link_count})

        def _close_and_log():
            """Record the canvas size, then close the Workflow Builder."""
            ual = _ual()
            if ual:
                ual.log_action('CLICK', 'Closed Workflow Builder',
                               {'nodes': len(self.canvas.scene.workflow_nodes),
                                'links': len(self.canvas.scene.workflow_links)})
            self.close()
    
        clr = QPushButton("Clear All")
        clr.setStyleSheet(f"""
            QPushButton {{
                background: transparent; color: {DS.ERROR};
                border: 1px solid {DS.ERROR}; border-radius: 6px;
                padding: 5px 14px; font-weight: 600; font-size: 11px;
            }}
            QPushButton:hover {{ background: {DS.ERROR_BG}; }}
        """)
        clr.clicked.connect(_clear_and_log)
    
        back = QPushButton("✕  Close")
        back.setStyleSheet(f"""
            QPushButton {{
                background: {DS.ACCENT}; color: white;
                border: none; border-radius: 6px;
                padding: 6px 16px; font-weight: 600; font-size: 11px;
            }}
            QPushButton:hover {{ background: {DS.ACCENT_HOVER}; }}
        """)
        back.clicked.connect(_close_and_log)

        self._insights_placeholder = QPushButton("✦  Insights")
        self._insights_placeholder.setFixedHeight(30)
        self._insights_placeholder.setStyleSheet(self._tool_btn_style())
        hl.addWidget(self._insights_placeholder)  
    
        hl.addWidget(clr)
        hl.addWidget(back)
    
        root.addWidget(hdr)
    
        # ── body splitter ──────────────────────────────────────────────────
        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(1)

        self.canvas = EnhancedCanvasView(self.parent)
        self.canvas.zoom_changed.connect(
            lambda z: self.zoom_label.setText(f"{int(z * 100)}%"))
    
        splitter.addWidget(self.canvas)

        self.insights_panel = integrate_insights_panel(self, splitter)
        splitter.setSizes([860, 0])
    
        real_btn = make_insights_toggle_button(self, splitter)
        hl.replaceWidget(self._insights_placeholder, real_btn)
        self._insights_placeholder.deleteLater()
        self._insights_btn = real_btn

        splitter.setObjectName("canvasSplitter")
        splitter.setHandleWidth(6)
        splitter.setCollapsible(splitter.indexOf(self.canvas), False)
        splitter.setCollapsible(splitter.indexOf(self.insights_panel), True)
        self.insights_panel.setMaximumWidth(self._INSIGHTS_MAX)
        self._insights_splitter = splitter
        splitter.splitterMoved.connect(self._on_insights_dragged)
        splitter.splitterMoved.connect(lambda *_: self._save_insights_state())
        real_btn.clicked.connect(lambda *_: QTimer.singleShot(0, self._save_insights_state))
        # ──────────────────────────────────────────────────────────────────
    
        root.addWidget(splitter)
    
        sb = QFrame()
        sb.setObjectName("chromeStatus")
        sb.setFixedHeight(28)
        sbl = QHBoxLayout(sb)
        sbl.setContentsMargins(12, 0, 12, 0)
    
        self.status_label = QLabel("Ready")
        sbl.addWidget(self.status_label)
        sbl.addStretch()
    
        self.sel_label = QLabel("")
        sbl.addWidget(self.sel_label)
    
        self.canvas.scene.node_selection_changed.connect(self._update_sel)
        root.addWidget(sb)
        

    def _update_sel(self, count):
        if count:
            self.sel_label.setText(f"{count} node{'s' if count > 1 else ''} selected")
        else:
            self.sel_label.setText("")

    @staticmethod
    def _tool_btn_style():
        p = _app_theme.palette
        return f"""
            QPushButton {{
                background: {p.bg_tertiary};
                color: {p.text_primary};
                border: 1px solid {p.border};
                border-radius: 6px;
                font-size: 14px; font-weight: 700;
            }}
            QPushButton:hover {{
                background: {p.accent_soft};
                border-color: {p.accent};
            }}
        """

    def clear_canvas(self):
        self.canvas.scene.clear_workflow()
        self.status_label.setText("Canvas cleared")


def show_canvas_results(parent_window):
    dialog = CanvasResultsDialog(parent_window)
    dialog.exec_()
    release_window(dialog)