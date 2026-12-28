"""The preview of the figure: zoom, moving it, and what the mouse does."""

from __future__ import annotations

import logging

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QLabel, QSizePolicy

from results.figure_builder.core import engine as E
from results.figure_builder.core.expressions import ParticleTable
from results.figure_builder.ui import look

_itk_log = logging.getLogger("IsotopeTrack.results.figure_builder")


class PreviewLabel(QLabel):
    """Shows the rendered figure scaled to fit and turns mouse input into figure gestures.

    Coordinates are figure fractions with the origin at the top-left.
    ``drag_resolver(fx, fy)`` (set by the window) says what a drag starting at a
    point does: it returns ``(mode, box)`` or None.

    The preview can be magnified to look at details, without changing the
    figure: a mouse wheel, a trackpad pinch or Cmd/Ctrl + scroll zooms
    around the pointer, a trackpad swipe, a middle-button drag or
    Space + drag moves around, and :meth:`set_zoom` sets the level, 1 being
    the whole figure fitted to the window.

    Signals:
        resized(): the widget changed size.
        clicked(float, float): left click (no drag).
        double_clicked(float, float): double click.
        context_requested(float, float, QPoint): right click, with the global position.
        hovered(float, float, QPoint): mouse moved without a button (fx < 0 when it left).
        drag_finished(str, float, float, float, float): mode, start and end of a drag.
        zoom_changed(float): the magnification changed.
    """

    ZOOM_MIN = 1.0
    ZOOM_MAX = 8.0
    ZOOM_STEP = 1.25

    zoom_changed = Signal(float)
    resized = Signal()
    clicked = Signal(float, float)
    double_clicked = Signal(float, float)
    context_requested = Signal(float, float, QPoint)
    hovered = Signal(float, float, QPoint)
    drag_finished = Signal(str, float, float, float, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(320, 240)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self._pixmap = None
        self._shown = None
        self._selection = None
        self._press = None
        self._drag = None
        self._current = None
        self.drag_resolver = None
        self._zoom = 1.0
        self._offset = QPointF(0.0, 0.0)
        self._pan = None
        self._space = False
        self.setFocusPolicy(Qt.StrongFocus)

    def set_figure_pixmap(self, pm: QPixmap):
        """Store and display a freshly rendered pixmap."""
        self._pixmap = pm
        self._rescale()

    def zoom(self) -> float:
        """The magnification: 1 shows the whole figure fitted to the window."""
        return self._zoom

    def set_zoom(self, value: float, anchor: QPointF | None = None):
        """Magnify the preview, keeping the point under *anchor* in place.

        Args:
            value: The new magnification, kept between :attr:`ZOOM_MIN` and
                :attr:`ZOOM_MAX`.
            anchor: Widget position that stays put, the centre when omitted.
        """
        value = max(self.ZOOM_MIN, min(self.ZOOM_MAX, float(value)))
        if abs(value - self._zoom) < 1e-6:
            return
        if anchor is None:
            anchor = QPointF(self.width() / 2, self.height() / 2)
        g = self._geometry()
        frac = None
        if g is not None:
            frac = ((anchor.x() - g[0]) / max(1.0, g[2]), (anchor.y() - g[1]) / max(1.0, g[3]))
        self._zoom = value
        fit = self._fit_size()
        if frac is not None and fit is not None:
            w, h = fit[0] * value, fit[1] * value
            self._offset = QPointF(anchor.x() - frac[0] * w - (self.width() - w) / 2,
                                   anchor.y() - frac[1] * h - (self.height() - h) / 2)
        self._clamp_offset()
        self._rescale()
        self.zoom_changed.emit(self._zoom)

    def zoom_in(self):
        """Magnify one step around the centre."""
        self.set_zoom(self._zoom * self.ZOOM_STEP)

    def zoom_out(self):
        """Step back towards the whole figure."""
        self.set_zoom(self._zoom / self.ZOOM_STEP)

    def zoom_fit(self):
        """Show the whole figure again."""
        self._offset = QPointF(0.0, 0.0)
        if self._zoom != 1.0:
            self.set_zoom(1.0)
        else:
            self._rescale()

    def pan_by(self, dx: float, dy: float):
        """Move the magnified figure by *dx*, *dy* pixels."""
        self._offset = QPointF(self._offset.x() + dx, self._offset.y() + dy)
        self._clamp_offset()
        self._rescale()

    def _fit_size(self):
        """Size, in pixels, of the whole figure fitted to the widget."""
        if self._pixmap is None or self._pixmap.isNull():
            return None
        aspect = self._pixmap.width() / max(1, self._pixmap.height())
        w, h = float(self.width()), float(self.height())
        if w / max(1.0, h) > aspect:
            return h * aspect, h
        return w, w / aspect

    def _clamp_offset(self):
        """Keep the magnified figure covering the window, and centred when it fits."""
        fit = self._fit_size()
        if fit is None:
            self._offset = QPointF(0.0, 0.0)
            return
        w, h = fit[0] * self._zoom, fit[1] * self._zoom
        mx = max(0.0, (w - self.width()) / 2)
        my = max(0.0, (h - self.height()) / 2)
        self._offset = QPointF(max(-mx, min(mx, self._offset.x())),
                               max(-my, min(my, self._offset.y())))

    @staticmethod
    def _is_trackpad(event) -> bool:
        """Whether a wheel event comes from a trackpad swipe rather than a mouse wheel."""
        try:
            if event.phase() != Qt.NoScrollPhase:
                return True
        except Exception:
            pass
        return not event.pixelDelta().isNull()

    def wheelEvent(self, ev):
        """Swipe on a trackpad to move around; a mouse wheel or Cmd/Ctrl + scroll zooms."""
        zoom_key = bool(ev.modifiers() & (Qt.ControlModifier | Qt.MetaModifier))
        if self._is_trackpad(ev) and not zoom_key:
            d = ev.pixelDelta()
            self.pan_by(d.x(), d.y())
            ev.accept()
            return
        dy = ev.angleDelta().y() or ev.pixelDelta().y()
        if dy:
            self.set_zoom(self._zoom * 1.15 ** max(-3.0, min(3.0, dy / 120.0)), ev.position())
        ev.accept()

    def event(self, ev):
        """Zoom on a trackpad pinch."""
        if ev.type() == QEvent.NativeGesture:
            try:
                if ev.gestureType() == Qt.ZoomNativeGesture:
                    self.set_zoom(self._zoom * (1.0 + float(ev.value())), ev.position())
                    return True
            except Exception:
                _itk_log.exception('Pinch zoom failed')
        return super().event(ev)

    def keyPressEvent(self, ev):
        """Hold Space to move around by dragging."""
        if ev.key() == Qt.Key_Space and not ev.isAutoRepeat():
            self._space = True
            if self._zoom > 1.0:
                self.setCursor(Qt.OpenHandCursor)
            return
        super().keyPressEvent(ev)

    def keyReleaseEvent(self, ev):
        """Release Space to stop moving around."""
        if ev.key() == Qt.Key_Space and not ev.isAutoRepeat():
            self._space = False
            self.unsetCursor()
            return
        super().keyReleaseEvent(ev)

    def set_selection(self, rect):
        """Outline ``rect`` (figure fractions, top-left origin), or nothing when None."""
        self._selection = rect
        self.update()

    def _rescale(self):
        if self._pixmap is None:
            return
        if self._zoom <= 1.0:
            dpr = self.devicePixelRatioF()
            target = QSize(int(self.width() * dpr), int(self.height() * dpr))
            pm = self._pixmap.scaled(target, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            pm.setDevicePixelRatio(dpr)
            self._shown = pm
        else:
            self._shown = None
        self.update()

    def _geometry(self):
        """Where the figure is drawn: ``(left, top, width, height)`` in widget pixels."""
        fit = self._fit_size()
        if fit is None:
            return None
        w, h = fit[0] * self._zoom, fit[1] * self._zoom
        return ((self.width() - w) / 2 + self._offset.x(),
                (self.height() - h) / 2 + self._offset.y(), w, h)

    def _to_fraction(self, pos, clamp=False):
        g = self._geometry()
        if g is None:
            return None
        x0, y0, w, h = g
        fx = (pos.x() - x0) / max(1.0, w)
        fy = (pos.y() - y0) / max(1.0, h)
        if clamp:
            return min(1.0, max(0.0, fx)), min(1.0, max(0.0, fy))
        if 0 <= fx <= 1 and 0 <= fy <= 1:
            return fx, fy
        return None

    def _frac_rect(self, box):
        x0, y0, w, h = self._geometry()
        return QRectF(x0 + box[0] * w, y0 + box[1] * h, (box[2] - box[0]) * w, (box[3] - box[1]) * h)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._clamp_offset()
        self._rescale()
        self.resized.emit()

    def paintEvent(self, ev):
        super().paintEvent(ev)
        g = self._geometry()
        if g is None:
            return
        x0, y0, w, h = g
        accent = QColor(look.palette().accent)
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        qp.setRenderHint(QPainter.SmoothPixmapTransform)
        if self._shown is not None:
            qp.drawPixmap(QPointF(x0, y0), self._shown)
        else:
            qp.drawPixmap(QRectF(x0, y0, w, h), self._pixmap, QRectF(self._pixmap.rect()))
        if self._selection and self._drag is None:
            x, y, rw, rh = self._selection
            qp.setPen(QPen(accent, 1.4, Qt.DashLine))
            qp.setBrush(Qt.NoBrush)
            qp.drawRect(QRectF(x0 + x * w + 1, y0 + y * h + 1, rw * w - 2, rh * h - 2))
        if self._drag is not None and self._current is not None:
            mode, box = self._drag
            (sx, sy), (cx, cy) = self._press, self._current
            fill = QColor(accent)
            fill.setAlpha(40)
            qp.setPen(QPen(accent, 1.6, Qt.DashLine))
            qp.setBrush(fill)
            if mode == 'zoom':
                qp.drawRect(self._frac_rect((min(sx, cx), min(sy, cy), max(sx, cx), max(sy, cy))))
            elif mode == 'shade_x' and box is not None:
                qp.setBrush(QColor(156, 163, 175, 90))
                qp.drawRect(self._frac_rect((min(sx, cx), box[1], max(sx, cx), box[3])))
            elif mode == 'shade_y' and box is not None:
                qp.setBrush(QColor(156, 163, 175, 90))
                qp.drawRect(self._frac_rect((box[0], min(sy, cy), box[2], max(sy, cy))))
            elif mode == 'resize':
                qp.drawRect(self._frac_rect((box[0], box[1], max(box[0] + 0.05, cx), max(box[1] + 0.05, cy))))
            elif box is not None:
                dx, dy = cx - sx, cy - sy
                qp.drawRect(self._frac_rect((box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy)))
        qp.end()

    def mousePressEvent(self, ev):
        self.setFocus()
        if ev.button() == Qt.MiddleButton or (ev.button() == Qt.LeftButton and self._space):
            self._pan = ev.position()
            self.setCursor(Qt.ClosedHandCursor)
            return
        pt = self._to_fraction(ev.position())
        if pt is None:
            return super().mousePressEvent(ev)
        if ev.button() == Qt.LeftButton:
            self._press = pt
            self._current = pt
            self._drag = None
            mods = ev.modifiers()
            flags = {'shift': bool(mods & Qt.ShiftModifier),
                     'ctrl': bool(mods & (Qt.ControlModifier | Qt.MetaModifier))}
            self._pending = self.drag_resolver(pt[0], pt[1], flags) if self.drag_resolver else None
        elif ev.button() == Qt.RightButton:
            self.context_requested.emit(pt[0], pt[1], ev.globalPosition().toPoint())

    def mouseMoveEvent(self, ev):
        if self._pan is not None:
            d = ev.position() - self._pan
            self._pan = ev.position()
            self.pan_by(d.x(), d.y())
            return
        if self._press is not None and ev.buttons() & Qt.LeftButton:
            pt = self._to_fraction(ev.position(), clamp=True)
            self._current = pt
            g = self._geometry()
            moved = g is not None and (abs(pt[0] - self._press[0]) * g[2] > 4
                                       or abs(pt[1] - self._press[1]) * g[3] > 4)
            if self._drag is None and moved and getattr(self, '_pending', None):
                self._drag = self._pending
                self.setCursor(Qt.ClosedHandCursor if self._drag[0] in ('legend', 'note', 'move', 'cbar')
                               else Qt.CrossCursor)
            if self._drag is not None:
                self.update()
            return
        pt = self._to_fraction(ev.position())
        if pt is None:
            self.hovered.emit(-1.0, -1.0, ev.globalPosition().toPoint())
        else:
            self.hovered.emit(pt[0], pt[1], ev.globalPosition().toPoint())

    def mouseReleaseEvent(self, ev):
        if self._pan is not None:
            self._pan = None
            if self._space and self._zoom > 1.0:
                self.setCursor(Qt.OpenHandCursor)
            else:
                self.unsetCursor()
            return
        if ev.button() != Qt.LeftButton or self._press is None:
            return super().mouseReleaseEvent(ev)
        start = self._press
        end = self._to_fraction(ev.position(), clamp=True) or start
        drag = self._drag
        self._press = None
        self._drag = None
        self._pending = None
        self.unsetCursor()
        self.update()
        if drag is not None:
            self.drag_finished.emit(drag[0], start[0], start[1], end[0], end[1])
        else:
            self.clicked.emit(*start)

    def mouseDoubleClickEvent(self, ev):
        pt = self._to_fraction(ev.position())
        if pt is not None and ev.button() == Qt.LeftButton:
            self.double_clicked.emit(*pt)

    def leaveEvent(self, ev):
        super().leaveEvent(ev)
        self.hovered.emit(-1.0, -1.0, QPoint())


def render_to_pixmap(spec: dict, table: ParticleTable, dpi: float):
    """Render ``spec`` off-screen and return ``(QPixmap, RenderReport, Figure)``."""
    fig = Figure()
    FigureCanvasAgg(fig)
    fig.set_dpi(dpi)
    report = E.render(fig, spec, table)
    return picture_of(fig, dpi), report, fig


def picture_of(fig, dpi: float) -> QPixmap:
    """The figure as it is, as a picture.

    Args:
        fig (matplotlib.figure.Figure): A figure on an Agg canvas.
        dpi: Pixels per inch.
    """
    fig.set_dpi(dpi)
    canvas = fig.canvas
    canvas.draw()
    buf = np.asarray(canvas.buffer_rgba())
    h, w, _ = buf.shape
    img = QImage(buf.tobytes(), w, h, 4 * w, QImage.Format_RGBA8888).copy()
    return QPixmap.fromImage(img)
