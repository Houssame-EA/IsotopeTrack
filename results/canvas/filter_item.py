"""What is drawn of the Particle Filter."""

import logging

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import (
    QGraphicsItem,
)

from results.canvas.node_card import (
    CardText,
    HoverCardMixin,
    count_text,
    different_parts,
)
from results.canvas.node_item import NodeItem, StatusNodeMixin
from results.canvas.style import DS
from tools.particle_filter import active_axes, summarize_config
from tools.theme import theme as _app_theme

_itk_log = logging.getLogger("IsotopeTrack.results.canvas.filter_item")

MOST_RULES = 3
"""How many different filters the card of the node writes."""


class ParticleFilterNodeItem(HoverCardMixin, NodeItem, StatusNodeMixin):
    """Funnel icon node item for the Particle Filter."""

    CARD_COLOR = DS.TEAL

    def __init__(self, wf, pw=None):
        super().__init__(wf)
        self.parent_window = pw
        wf.configuration_changed.connect(self.update)
        wf.configuration_changed.connect(self._trigger)
        self._start_card()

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

    def card_text(self):
        """What is filtered in each sample, and what no longer fits the data."""
        wf = self.workflow_node
        incoming = list(getattr(wf, '_incoming_names', []) or [])
        chosen = wf.selected_sources
        count = ("" if not incoming else count_text(len(incoming), 'sample') if chosen is None
                 else f"{len(chosen)} of {count_text(len(incoming), 'sample')}")
        rules = {}
        for name, cfg in wf.sample_filters.items():
            if active_axes(cfg):
                rules.setdefault(summarize_config(cfg), []).append(name)
        lines = [f"{rule}  ({different_parts(names)[0] if len(names) == 1 else len(names)})" if len(rules) > 1 else rule
                 for rule, names in rules.items()]
        gone = wf.stale_labels()
        return CardText("Particle Filter", count,
                        [*lines[:MOST_RULES], *([f"+{len(lines) - MOST_RULES} more"] if len(lines) > MOST_RULES else [])]
                        or ["No filter yet"],
                        f"Gone from the data: {', '.join(map(str, gone))}" if gone else "")
