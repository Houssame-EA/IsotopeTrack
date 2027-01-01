"""The links between the nodes, and the ports where they begin and end."""

import logging

import qtawesome as qta
from PySide6.QtCore import QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
)
from PySide6.QtWidgets import (
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsWidget,
    QMenu,
    QToolTip,
)

from results.canvas.style import DS, menu_style
from tools.theme import theme as _app_theme

_itk_log = logging.getLogger("IsotopeTrack.results.canvas.links")


class WorkflowLink(QObject):
    state_changed = Signal(int)

    def __init__(self, source_node, source_channel, sink_node, sink_channel):
        super().__init__()
        self.source_node = source_node
        self.source_channel = source_channel
        self.sink_node = sink_node
        self.sink_channel = sink_channel
        self.enabled = True

    def ends(self):
        """The two nodes and their channels: ``(source, channel, sink, channel)``."""
        return self.source_node, self.source_channel, self.sink_node, self.sink_channel

    def get_data(self):
        if hasattr(self.source_node, 'get_output_data'):
            return self.source_node.get_output_data()
        return None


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


class LinkCurveItem(QGraphicsWidget):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptedMouseButtons(Qt.NoButton)
        self.setAcceptHoverEvents(True)

        self.__curve_path = QPainterPath()
        self.__pen = QPen(QColor(DS.ACCENT), 2.5)
        self.__pen.setCapStyle(Qt.RoundCap)
        self.hover = False
        self._dots_at = 0.0
        self._bounds = None

    def move_dots(self, place):
        """Draw the dots at another place.

        Args:
            place (float): How far along the link the first one is, from 0 to 1.
        """
        self._dots_at = place
        if not self.__curve_path.isEmpty():
            self.update()

    def set_curve_path(self, path):
        if path != self.__curve_path:
            self.prepareGeometryChange()
            self.__curve_path, self._bounds = path, None
            self.update()

    def set_pen(self, pen):
        if pen != self.__pen:
            self.prepareGeometryChange()
            self.__pen, self._bounds = pen, None
            self.update()

    def boundingRect(self):
        if self.__curve_path.isEmpty():
            return QRectF()
        if self._bounds is None:
            stroke = QPainterPathStroker()
            stroke.setWidth(max(self.__pen.widthF() + 12, 18))
            self._bounds = stroke.createStroke(self.__curve_path).boundingRect()
        return self._bounds

    def paint(self, painter, option, widget=None):
        """Draw the link and three small dots that keep moving along it.

        The canvas moves them. They stop when the app is busy, so they double
        as a sign that the interface is still responding.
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
            t = (self._dots_at + i * 0.33) % 1.0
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
        self.setZValue(-1)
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

    def let_go(self):
        """Stop following both ends, before the link is taken from the canvas.

        A node that stays would otherwise go on moving the end of a link that
        is gone, and keep it in memory.
        """
        self.set_source_anchor(None)
        self.set_sink_anchor(None)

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
        menu.setStyleSheet(menu_style())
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
