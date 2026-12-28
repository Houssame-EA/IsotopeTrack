"""A card of frosted glass that slides in over a window."""
from __future__ import annotations

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QPoint,
    QPropertyAnimation,
    QRect,
    Qt,
    QTimer,
)
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QPixmap, QRegion
from PySide6.QtWidgets import QFrame, QGraphicsEffect, QWidget

from tools.theme import theme

SLIDE_MS = 320
"""How long a card takes to come in."""

SEE_THROUGH = {"light": 0.34, "dark": 0.40}
"""How much of what is behind shows through the card."""

SHADOW = 26
SHADOW_DOWN = 8
"""Pixels that the shadow is wide, and how far it lies below the card."""

CHANGING = frozenset((
    QEvent.Type.Enter, QEvent.Type.Leave, QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease,
    QEvent.Type.FocusIn, QEvent.Type.FocusOut, QEvent.Type.KeyPress, QEvent.Type.KeyRelease,
    QEvent.Type.EnabledChange, QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.Hide,
    QEvent.Type.StyleChange, QEvent.Type.FontChange, QEvent.Type.PaletteChange))
"""What can happen to a part of a card that makes it look different."""

COARSER = 18
"""The picture behind is made this many times smaller and larger again, which blurs it."""


class _Shadow(QGraphicsEffect):
    """A soft shadow below a card.

    The card is kept as one picture with its shadow, until something in it
    changes. The plot behind it can so be zoomed and moved without drawing the
    card and its shadow again each time.

    Args:
        radius (int): Radius of the corners of the card.
        card (GlassCard): The card.
    """

    def __init__(self, radius, card):
        super().__init__(card)
        self._radius, self._picture = radius, None

    def boundingRectFor(self, rect):
        """The card with the room for its shadow."""
        return rect.adjusted(-SHADOW, -SHADOW, SHADOW, SHADOW + SHADOW_DOWN)

    def forget(self):
        """Forget the picture, because something in the card has changed."""
        self._picture = None

    def sourceChanged(self, flags):
        """Forget the picture when the card gets another size."""
        self.forget()
        super().sourceChanged(flags)

    def draw(self, painter):
        """Draw the picture, made again when it is needed."""
        sharp = painter.device().devicePixelRatioF()
        if self._picture is None or self._picture.devicePixelRatio() != sharp:
            face = self.sourcePixmap(Qt.CoordinateSystem.LogicalCoordinates, None,
                                     QGraphicsEffect.PixmapPadMode.NoPad)
            self._picture = self._with_shadow(face, sharp)
        painter.drawPixmap(self.boundingRect().topLeft(), self._picture)

    def _with_shadow(self, face, sharp):
        """The card over a dark shape with its form, which is blurred by making it small and large again."""
        place, card = self.boundingRect(), self.sourceBoundingRect()
        smooth, any_shape = Qt.TransformationMode.SmoothTransformation, Qt.AspectRatioMode.IgnoreAspectRatio
        size = place.size().toSize()
        soft = QImage(size, QImage.Format.Format_ARGB32_Premultiplied)
        soft.fill(Qt.GlobalColor.transparent)
        painter = QPainter(soft)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 120 if theme.is_dark else 55))
        painter.drawRoundedRect(card.translated(-place.topLeft()).translated(0, SHADOW_DOWN).adjusted(4, 4, -4, -4),
                                self._radius, self._radius)
        painter.end()
        for part in (4, 8, 16):
            soft = soft.scaled(size / part, any_shape, smooth)
            soft = soft.scaled(size, any_shape, smooth)
        picture = QPixmap(size * sharp)
        picture.setDevicePixelRatio(sharp)
        picture.fill(Qt.GlobalColor.transparent)
        painter = QPainter(picture)
        painter.drawImage(0, 0, soft)
        painter.drawPixmap(card.topLeft() - place.topLeft(), face)
        painter.end()
        return picture


class GlassCard(QFrame):
    """A rounded card through which the window behind it can be seen, blurred.

    It is a child of the window, next to the widget that fills it, of which it
    takes the picture. :meth:`appear` and :meth:`move_to` are what
    :class:`tools.toast.ToastManager` calls to place it.

    The card is drawn once and kept, see :class:`_Shadow`. After a text or a
    curve in it got another value, :meth:`changed` has to be called; the mouse
    and the keyboard are followed by the card itself.

    Args:
        window (QWidget): Window that the card belongs to.
        behind (QWidget | None): What fills the window, None for the central
            widget of a QMainWindow.
        radius (int): Radius of the corners.
    """

    def __init__(self, window, behind=None, radius=18):
        super().__init__(window)
        self._below = behind
        self._radius = radius
        self._behind = None
        self._slide = QPropertyAnimation(self, b"pos", self)
        self._slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._slide.finished.connect(self.look_behind)
        self._soon = QTimer(self)
        self._soon.setSingleShot(True)
        self._soon.setInterval(180)
        self._soon.timeout.connect(self.look_behind)
        self.setGraphicsEffect(_Shadow(radius, self))
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.hide()

    def changed(self):
        """Draw the card again, because something in it is different now."""
        self.graphicsEffect().forget()
        self.update()

    def childEvent(self, event):
        """Follow what happens to each part that is put in the card."""
        if event.added() and event.child().isWidgetType():
            event.child().installEventFilter(self)
        super().childEvent(event)

    def eventFilter(self, part, event):
        """Draw the card again when the mouse or the keyboard changes one of its parts."""
        if event.type() in CHANGING:
            self.changed()
        return False

    def appear(self, target):
        """Slide in from the right edge of the window.

        Args:
            target (QPoint): Where the card stops.
        """
        self.move(self.parentWidget().width() + 20, target.y())
        self.show()
        self.raise_()
        self._go(target, SLIDE_MS)

    def move_to(self, target):
        """Go to another place, such as when the window gets another size.

        Args:
            target (QPoint): The place.
        """
        if self.pos() != target:
            self._go(target, SLIDE_MS // 2)

    def _go(self, target, duration):
        self._slide.stop()
        self._slide.setDuration(duration)
        self._slide.setStartValue(self.pos())
        self._slide.setEndValue(QPoint(target))
        self._slide.start()

    def look_behind_soon(self, *_):
        """Take the picture of what is behind again, once it has stopped changing."""
        if self.isVisible():
            self._soon.start()

    def look_behind(self):
        """Take the picture of what is behind the card, and blur it."""
        if not self.isVisible():
            return
        below = self._below or self.parentWidget().centralWidget()
        if below is None:
            return
        smooth, any_shape = Qt.TransformationMode.SmoothTransformation, Qt.AspectRatioMode.IgnoreAspectRatio
        place = QRect(below.mapFrom(self.parentWidget(), self.pos()), self.size())
        inside = place.intersected(below.rect())
        picture = QImage(self.size(), QImage.Format.Format_RGB32)
        picture.fill(QColor(theme.palette.bg_primary))
        if not inside.isEmpty():
            painter = QPainter(picture)
            below.render(painter, inside.topLeft() - place.topLeft(), QRegion(inside),
                         QWidget.RenderFlag.DrawChildren)
            painter.end()
        small = picture.scaled(max(self.width() // COARSER, 1), max(self.height() // COARSER, 1), any_shape, smooth)
        self._behind = small.scaled(self.size() / 2, any_shape, smooth)
        self.changed()

    def paintEvent(self, event):
        """Draw the blurred picture, the colour of the glass over it and a thin edge."""
        palette = theme.palette
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        shape = QPainterPath()
        shape.addRoundedRect(self.rect().adjusted(1, 1, -1, -1), self._radius, self._radius)
        glass = QColor(palette.bg_secondary)
        painter.fillPath(shape, glass)
        if self._behind is not None:
            painter.save()
            painter.setClipPath(shape)
            painter.setOpacity(SEE_THROUGH["dark" if theme.is_dark else "light"])
            painter.drawImage(self.rect(), self._behind)
            painter.restore()
        edge = QColor(255, 255, 255, 45) if theme.is_dark else QColor(255, 255, 255, 220)
        painter.setPen(QPen(edge, 1.2))
        painter.drawPath(shape)

    def apply_theme(self):
        """Use the colours of the current theme."""
        self.look_behind_soon()
        self.changed()
