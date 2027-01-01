"""The part of the canvas that is shown: zoom, scrolling and what is dropped on it."""

import logging

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPen, QShortcut, QWheelEvent
from PySide6.QtWidgets import QGraphicsView

from results.canvas.kinds import NODE_KINDS
from results.canvas.node_item import NodeItem
from results.canvas.notes import StickyNoteItem
from results.canvas.palette import DraggableNodeButton
from results.canvas.scene import CanvasScene
from results.canvas.style import DS
from tools.particle_classifier_node import maybe_show_classifier_onboarding
from tools.theme import theme as _app_theme

_itk_log = logging.getLogger("IsotopeTrack.results.canvas.view")


class CanvasView(QGraphicsView):

    zoom_changed = Signal(float)

    def __init__(self, parent_window=None):
        super().__init__()
        self.parent_window = parent_window
        self.scene = CanvasScene(parent_window)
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

    def showEvent(self, event):
        """Let the canvas move while it can be seen."""
        super().showEvent(event)
        self.scene.set_moving(True)

    def hideEvent(self, event):
        """Let it rest."""
        super().hideEvent(event)
        self.scene.set_moving(False)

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
                QRectF(cx - 400, cy - 30, 800, 30),
                Qt.AlignCenter, "Drag a result block onto the canvas to begin")
            f.setPointSize(11)
            f.setBold(False)
            painter.setFont(f)
            painter.setPen(QPen(QColor(p.text_muted)))
            painter.drawText(
                QRectF(cx - 400, cy + 4, 800, 24),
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
        return DraggableNodeButton.dragged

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

        factory = NODE_KINDS.get(ntype)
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
