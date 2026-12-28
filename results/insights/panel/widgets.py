"""The small parts of the panel that are drawn: isotope tiles, the round arrow, the dots of the strength."""

from __future__ import annotations

import logging

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QActionGroup,
    QColor,
    QFont,
    QFontMetrics,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import QAbstractButton, QPushButton, QSizePolicy, QWidget

from core.model.elements import category_of
from results.insights.isotope_names import mass_symbol
from results.insights.panel.describe import strength_label
from tools.theme import theme as _theme
from widget.colors import CATEGORY_COLORS

_itk_log = logging.getLogger("IsotopeTrack.results.insights")


class IsotopeTile(QWidget):
    """A small periodic-table tile: mass number above the element symbol, in the colour of its kind."""

    def __init__(self, label: str, parent=None):
        """Create a tile for an isotope label such as ``"56Fe"``."""
        super().__init__(parent)
        mass, symbol = mass_symbol(label)
        self._mass = str(mass) if mass else ""
        self._symbol = symbol or label
        self._color = CATEGORY_COLORS.get(category_of(self._symbol), CATEGORY_COLORS["other"])[0]
        self.setToolTip(label)
        self.setFixedSize(32 if len(self._symbol) <= 2 else 38, 34)

    def paintEvent(self, event):
        """Draw the tile, a tint on the background of the card."""
        p = _theme.palette
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        tint = QColor(self._color)
        tint.setAlphaF(0.24 if _theme.is_dark else 0.13)
        painter.setPen(Qt.NoPen)
        painter.setBrush(tint)
        painter.drawRoundedRect(rect, 5, 5)
        painter.setBrush(QColor(self._color))
        painter.drawRoundedRect(QRectF(rect.left() + 5, rect.bottom() - 3, rect.width() - 10, 2), 1, 1)
        font = QFont(self.font())
        font.setPixelSize(9)
        painter.setFont(font)
        painter.setPen(QColor(p.text_secondary))
        painter.drawText(rect.adjusted(5, 2, 0, 0), Qt.AlignLeft | Qt.AlignTop, self._mass)
        font.setPixelSize(14)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(p.text_primary))
        painter.drawText(rect.adjusted(0, 8, 0, -1), Qt.AlignCenter, self._symbol)


def draw_chevron(painter, x: float, y: float, color: str, opened: bool, size: float = 3.5):
    """Draw a small arrow: down for what is open, to the right for what is folded.

    Args:
        painter: An active ``QPainter``.
        x: Its centre.
        y: Its centre.
        color: Colour of the line.
        opened: Whether it points down.
        size: Half of its longer side, in pixels.
    """
    ends = ((-size, -size / 2), (0, size / 2), (size, -size / 2)) if opened else (
        (-size / 2, -size), (size / 2, 0), (-size / 2, size))
    painter.setPen(QPen(QColor(color), 1.6, c=Qt.RoundCap, j=Qt.RoundJoin))
    painter.setBrush(Qt.NoBrush)
    painter.drawPolyline([QPointF(x + dx, y + dy) for dx, dy in ends])


class _LitButton(QAbstractButton):
    """A button that is drawn again when the mouse comes or goes."""

    def enterEvent(self, event):
        """Light up under the mouse."""
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        """Back to the quiet colour."""
        self.update()
        super().leaveEvent(event)


class DetailsButton(_LitButton):
    """The word "Details" with an arrow, which opens and folds the details of a card."""

    def __init__(self, parent=None):
        """Create the button, folded."""
        super().__init__(parent)
        self.setText("Details")
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("The numbers behind the finding, what it means and how to check it")
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

    def _font(self):
        font = QFont(self.font())
        font.setPixelSize(11)
        return font

    def sizeHint(self):
        """Room for the word and the arrow."""
        width = QFontMetrics(self._font()).horizontalAdvance(self.text())
        return QSize(width + 18, 24)

    def paintEvent(self, event):
        """Draw the word in the colour of a link."""
        p = _theme.palette
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        color = p.accent if self.underMouse() or self.hasFocus() else p.text_secondary
        painter.setFont(self._font())
        painter.setPen(QColor(color))
        painter.drawText(self.rect(), Qt.AlignLeft | Qt.AlignVCenter, self.text())
        draw_chevron(painter, self.width() - 7, self.height() / 2 + 0.5, color, self.isChecked())


class SectionHeading(_LitButton):
    """The heading of a part of the list, with the number of findings; a click folds the part."""

    def __init__(self, title: str, count: int, warns: bool, folded: bool, parent=None):
        """Create the heading.

        Args:
            title: Name of the part.
            count: How many findings it has.
            warns: Whether they question the data, which gives the number another colour.
            folded: Whether the cards are hidden.
            parent: Optional parent widget.
        """
        super().__init__(parent)
        self.setObjectName("iSection")
        self.setText(title)
        self._count, self._warns = str(count), warns
        self.setCheckable(True)
        self.setChecked(folded)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Show or hide these findings")
        self.setFixedHeight(30)

    def sizeHint(self):
        """As wide as the list."""
        return QSize(200, 30)

    def paintEvent(self, event):
        """Draw the arrow, the title and the number."""
        p = _theme.palette
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        middle = self.height() / 2 + 2
        font = QFont(self.font())
        font.setPixelSize(12)
        font.setWeight(QFont.DemiBold)
        painter.setFont(font)
        draw_chevron(painter, 7, middle, p.accent if self.underMouse() else p.text_muted,
                     not self.isChecked())
        painter.setPen(QColor(p.accent if self.underMouse() else p.text_primary))
        painter.drawText(QRectF(18, 4, self.width() - 60, self.height() - 4),
                         Qt.AlignLeft | Qt.AlignVCenter, self.text())
        font.setPixelSize(10)
        painter.setFont(font)
        width = max(20.0, QFontMetrics(font).horizontalAdvance(self._count) + 12.0)
        pill = QRectF(self.width() - width - 2, middle - 8, width, 16)
        color = QColor(p.warning if self._warns else p.text_muted)
        tint = QColor(color)
        tint.setAlphaF(0.2)
        painter.setPen(Qt.NoPen)
        painter.setBrush(tint)
        painter.drawRoundedRect(pill, 8, 8)
        painter.setPen(QColor(p.text_secondary) if not self._warns else
                       color if _theme.is_dark else color.darker(150))
        painter.drawText(pill, Qt.AlignCenter, self._count)


class RefreshButton(QPushButton):
    """Square button drawing its own circular arrow.

    The arrow is painted rather than typed as a glyph, because the "↻"
    character is missing from some system fonts and then shows as a
    placeholder.
    """

    def __init__(self, parent=None):
        """Create the button without text; the arrow is drawn in :meth:`paintEvent`."""
        super().__init__("", parent)
        self.setAttribute(Qt.WA_Hover, True)

    def paintEvent(self, event):
        """Draw the frame from the style sheet, then the arrow in the theme colour."""
        super().paintEvent(event)
        p = _theme.palette
        if not self.isEnabled():
            colour = p.disabled
        elif self.underMouse():
            colour = p.text_primary
        else:
            colour = p.text_secondary
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        side = min(self.width(), self.height())
        r = side * 0.26
        cx, cy = self.width() / 2, self.height() / 2
        box = QRectF(cx - r, cy - r, 2 * r, 2 * r)
        pen = QPen(QColor(colour), max(1.6, side / 16))
        pen.setCapStyle(Qt.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawArc(box, 60 * 16, 290 * 16)
        tip = QPointF(cx + r * 0.5, cy - r * 0.866)
        head = r * 0.75
        arrow = QPainterPath()
        arrow.moveTo(tip + QPointF(-head * 0.95, -head * 0.55))
        arrow.lineTo(tip)
        arrow.lineTo(tip + QPointF(-head * 0.2, head * 1.05))
        painter.drawPath(arrow)
        painter.end()


class Strength(QWidget):
    """How strong a finding is: three dots and a word."""

    def __init__(self, confidence: float, parent=None):
        """Create the dots.

        Args:
            confidence: Ranking score of the finding, 0 to 1.
            parent: Optional parent widget.
        """
        super().__init__(parent)
        self.word, self._filled = strength_label(confidence)
        self.setToolTip(f"Ranking score {confidence:.2f}")
        font = QFont(self.font())
        font.setPixelSize(10)
        self.setFont(font)
        self.setFixedSize(QFontMetrics(font).horizontalAdvance(self.word) + 34, 14)

    def paintEvent(self, event):
        """Draw the filled dots in the accent colour of the theme."""
        p = _theme.palette
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        for i in range(3):
            painter.setBrush(QColor(p.accent if i < self._filled else p.border))
            painter.drawEllipse(i * 9, 4, 6, 6)
        painter.setPen(QColor(p.text_muted))
        painter.drawText(self.rect().adjusted(31, 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter, self.word)


def exclusive_group(menu):
    """The exclusive action group of *menu*, made once and reused on every refill.

    Clearing a menu deletes its actions but not a group that belongs to it,
    so a new group on each refill would leave the old ones behind.

    Args:
        menu: The menu whose checkable actions exclude each other.

    Returns:
        The menu's action group.
    """
    group = menu.findChild(QActionGroup)
    if group is None:
        group = QActionGroup(menu)
        group.setExclusive(True)
    return group


def discard(widget: QWidget):
    """Take a widget off the screen now and delete it once Qt is idle.

    ``deleteLater`` alone leaves the widget drawn where it was until the
    event loop gets round to deleting it, which after a menu click can be
    long enough for old cards to stay on screen next to the new ones.
    """
    widget.hide()
    widget.setParent(None)
    widget.deleteLater()


def log_click(description: str, context: dict | None = None):
    """Record a click in Insights in the user-action log.

    Every button and menu in the panel goes through here, so a session log
    shows what was pressed and in what order, like the rest of the app.

    Args:
        description: What the click did, e.g. ``"Insights: added plot"``.
        context: Extra fields stored with the entry.
    """
    try:
        from tools.logging_utils import logging_manager
        ual = logging_manager.get_user_action_logger()
    except Exception:
        _itk_log.debug("[Insights] user-action logger unavailable")
        return
    if ual is not None:
        ual.log_action("CLICK", description, context or {})
