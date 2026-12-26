"""What is drawn of the Particle Filter."""

import logging

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import (
    QApplication,
    QGraphicsItem,
)

from results.canvas.node_item import NodeItem, StatusNodeMixin
from results.canvas.style import DS
from results.canvas.tooltip import ModernNodeTooltip
from tools.particle_filter import active_axes, summarize_config
from tools.theme import theme as _app_theme

_itk_log = logging.getLogger("IsotopeTrack.results.canvas.filter_item")


class ParticleFilterNodeItem(NodeItem, StatusNodeMixin):
    """Funnel icon node item for the Particle Filter."""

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

    def itemChange(self, change, value):
        """Track scene membership so the node can pull via its links.

        Returns:
            object: Result of the base implementation.
        """
        if change == QGraphicsItem.ItemSceneHasChanged:
            self.workflow_node.scene_ref = value
        return super().itemChange(change, value)

    def paint(self, painter, option, widget=None):
        """Draw the teal funnel icon, status badge, stale warning ring
        and the live summary line.
        """
        wf = self.workflow_node
        stale = bool(wf.stale_labels())
        if stale:
            badge, bc = "⚠", DS.WARNING
        elif wf.is_active():
            badge, bc = "✓", DS.SUCCESS
        elif wf.input_data:
            badge, bc = "⟳", DS.PURPLE
        else:
            badge, bc = "", None
        if self._is_calc_busy():
            badge, bc = "⏳", DS.WARNING
        self.paint_icon_node(
            painter, (DS.TEAL, "#0D9488"),
            "fa6s.filter", "Filter",
            badge, bc,
        )
        cx = self.width / 2
        cy = self.icon_d / 2 + 4
        r = self.icon_d / 2
        if stale:
            painter.setPen(QPen(QColor(DS.WARNING), 2.5))
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(QPointF(cx, cy), r + 5, r + 5)
        summary = wf.summary_text()
        painter.setFont(DS.font(DS.FONT_TINY))
        color = DS.WARNING if stale else _app_theme.palette.text_muted
        painter.setPen(QPen(QColor(color)))
        painter.drawText(
            QRectF(-20, cy + r + 24, self.width + 40, 14),
            Qt.AlignHCenter | Qt.AlignTop, summary)

    def _trigger(self):
        """Run the node calculation in a background thread on change."""
        self._run_calculation_async()

    def configure_node(self):
        """Open the filter configuration dialog (double-click)."""
        if self.parent_window:
            self.workflow_node.configure(self.parent_window)

    def _build_tooltip_lines(self):
        """Compose the tooltip content.

        Returns:
            list: Lines describing the per-sample filter configuration.
        """
        wf = self.workflow_node
        lines = ["Particle Filter"]
        incoming = getattr(wf, '_incoming_names', []) or []
        if wf.selected_sources is not None:
            sel = ", ".join(wf.selected_sources) or "none"
            lines.append(f"Samples: {sel}"
                         + (f" (of {len(incoming)})" if incoming else ""))
        elif len(incoming) > 1:
            lines.append(f"Samples: all ({len(incoming)})")
        shown = 0
        for name, cfg in wf.sample_filters.items():
            if not active_axes(cfg):
                continue
            if shown >= 4:
                rest = sum(1 for c in wf.sample_filters.values()
                           if active_axes(c)) - shown
                lines.append(f"… and {rest} more filtered sample(s)")
                break
            lines.append(f"{name}: {summarize_config(cfg)}")
            shown += 1
        if len(lines) == 1:
            lines.append("No filter — transparent passthrough")
        if wf.stale_labels():
            lines.append("⚠ Stale (not in upstream data): "
                         + ", ".join(wf.stale_labels()))
        return lines

    def _show_tooltip(self):
        """Show the floating tooltip next to the cursor."""
        if not self.isUnderMouse() or self.hover_pos is None:
            return
        lines = self._build_tooltip_lines()
        self._tooltip_widget.set_content(lines, accent_color=DS.TEAL)
        pos = self.hover_pos
        tw = self._tooltip_widget
        x = pos.x() + 14
        y = pos.y() - tw.height() - 8
        screen = QApplication.primaryScreen().availableGeometry()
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
