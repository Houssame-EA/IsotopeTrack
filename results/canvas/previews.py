"""The small pictures of the figures of a node, shown while the mouse is on it."""

import math

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QParallelAnimationGroup,
    QPauseAnimation,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSequentialAnimationGroup,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsObject,
    QGraphicsScene,
    QGraphicsView,
    QWidget,
)

from results.canvas.style import DS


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
