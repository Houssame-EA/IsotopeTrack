"""The card that says what is in a node, shown while the mouse is on it."""

from __future__ import annotations

from dataclasses import dataclass, field

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QApplication, QWidget

from core.model import Isotope
from tools.theme import theme as _app_theme

WIDTH = 320
"""How wide a card is, at most."""

MOST_CHIPS = 12
"""How many samples or elements a card names before it says how many more there are."""

LONGEST_CHIP = 270
"""How wide the name of a sample gets before its middle is left out."""

WAIT = 350
"""How long the mouse rests on a node before the card is shown, in milliseconds."""

PAD, GAP = 14, 6
CHIP_HEIGHT, CHIP_PAD = 21, 8


@dataclass
class CardText:
    """What a card says.

    Attributes:
        title (str): The name of the node.
        summary (str): The most important numbers, in one line.
        parts (list): ``(heading, names)`` for each list of samples, elements or filters.
        warning (str): What the user has to look at.
        hint (str): What the user can do.
    """

    title: str
    summary: str = ""
    parts: list = field(default_factory=list)
    warning: str = ""
    hint: str = "Double-click to change"


def elements_of(labels):
    """Isotopes put together by element: ``["107Ag", "109Ag", "197Au"]`` is ``["Ag 107, 109", "Au 197"]``.

    Args:
        labels (Iterable[str]): The isotopes.
    """
    masses = {}
    for label in labels:
        try:
            isotope = Isotope.named(str(label))
        except ValueError:
            masses.setdefault(str(label), [])
            continue
        masses.setdefault(isotope.element, []).append(isotope.name.removesuffix(isotope.element))
    return [f"{symbol} {', '.join(found)}".strip() for symbol, found in masses.items()]


def element_part(isotopes):
    """The part of a card with the elements that a node sends on: a list with one ``(heading, names)``, or an empty one.

    Args:
        isotopes (list | None): The isotopes that the node keeps, as names or as dicts with a ``label``.
    """
    labels = [str(i["label"]) if isinstance(i, dict) else str(i) for i in isotopes or []]
    names = elements_of(labels)
    return [(f"{count_text(len(names), 'element')}, {count_text(len(labels), 'isotope')}", names)] if names else []


def count_text(number, one, many=None):
    """A number with its word: ``1 sample``, ``2,500 particles``."""
    return f"{number:,} {one if number == 1 else many or one + 's'}"


def particles_in(window, samples):
    """How many particles the samples have, or 0 when the window does not hold them.

    Args:
        window: The main window.
        samples (Iterable[str]): Names of samples.
    """
    held = getattr(window, "sample_particle_data", None) or {}
    try:
        return sum(len(held.get(name) or ()) for name in samples)
    except (AttributeError, TypeError):
        return 0


class NodeCard(QWidget):
    """Draws a :class:`CardText` in the colours of the app, light or dark."""

    def __init__(self, parent=None):
        super().__init__(parent, Qt.ToolTip | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self._text = CardText("")
        self._accent = "#2196F3"

    def set_text(self, text, accent):
        """Show other words.

        Args:
            text (CardText): What the card says.
            accent (str): The colour of the node.
        """
        self._text, self._accent = text, accent
        width, height = self._lay_out(None)
        self.setFixedSize(QSize(width, height))
        self.update()

    @staticmethod
    def _font(size, bold=False):
        font = QFont()
        font.setPixelSize(size)
        font.setWeight(QFont.DemiBold if bold else QFont.Normal)
        return font

    def paintEvent(self, event):
        """Draw the card."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        colors = _app_theme.palette
        painter.setPen(QPen(QColor(colors.border), 1))
        painter.setBrush(QColor(colors.bg_secondary))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 9, 9)
        self._lay_out(painter)
        painter.end()

    def _lay_out(self, painter):
        """Place all texts, and draw them when there is a painter.

        Args:
            painter (QPainter | None): None to only measure.

        Returns:
            tuple[int, int]: The width and the height that the card needs.
        """
        text, colors = self._text, _app_theme.palette
        inside = WIDTH - 2 * PAD
        widest, y = 0, PAD - 2

        def write(words, size, color, bold=False, x=PAD, room=inside):
            """One text that goes on in the next line when it is long; the new y is returned."""
            nonlocal widest
            font = self._font(size, bold)
            area = QFontMetrics(font).boundingRect(QRect(0, 0, room, 2000), Qt.TextWordWrap, words)
            widest = max(widest, x - PAD + area.width() + 2)
            if painter is not None:
                painter.setFont(font)
                painter.setPen(QColor(color))
                painter.drawText(QRect(x, y, room, area.height() + 2), Qt.TextWordWrap, words)
            return y + area.height()

        if painter is not None:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(self._accent))
            painter.drawEllipse(PAD, y + 4, 9, 9)
        y = write(text.title, 13, colors.text_primary, True, PAD + 16, inside - 16) + 2
        if text.summary:
            y = write(text.summary, 12, colors.text_secondary)
        for heading, names in text.parts:
            y += 9
            y = write(heading, 11, colors.text_muted) + 4
            y, right = self._chips(painter, names, y, inside)
            widest = max(widest, right)
        if text.warning:
            y += 9
            y = write(text.warning, 12, colors.danger, True)
        if text.hint:
            y += 9
            y = write(text.hint, 11, colors.text_muted)
        return min(WIDTH, widest + 2 * PAD), y + PAD - 2

    def _chips(self, painter, names, y, inside):
        """Place small boxes with names, on as many lines as they need.

        Args:
            painter (QPainter | None): None to only measure.
            names (list[str]): What stands in the boxes.
            y (int): Where the first line starts.
            inside (int): The room for them.

        Returns:
            tuple[int, int]: Where the last line ends, and the widest line.
        """
        colors, font = _app_theme.palette, self._font(12)
        metrics = QFontMetrics(font)
        shown = list(names)
        if len(shown) > MOST_CHIPS:
            shown = [*shown[:MOST_CHIPS - 1], f"+{len(names) - MOST_CHIPS + 1} more"]
        x, right = 0, 0
        for place, name in enumerate(shown):
            words = metrics.elidedText(name, Qt.ElideMiddle, LONGEST_CHIP)
            width = metrics.horizontalAdvance(words) + 2 * CHIP_PAD
            if x and x + width > inside:
                x, y = 0, y + CHIP_HEIGHT + 4
            if painter is not None:
                more = len(names) > MOST_CHIPS and place == len(shown) - 1
                box = QRectF(PAD + x, y, width, CHIP_HEIGHT)
                painter.setPen(Qt.NoPen)
                painter.setBrush(Qt.NoBrush if more else QColor(colors.bg_primary if colors.name == "light"
                                                                else colors.border))
                painter.drawRoundedRect(box, 6, 6)
                painter.setFont(font)
                painter.setPen(QColor(colors.text_muted if more else colors.text_primary))
                painter.drawText(box, Qt.AlignCenter, words)
            x += width + 4
            right = max(right, x - 4)
        return y + CHIP_HEIGHT, right


class HoverCardMixin:
    """Shows the card of a node while the mouse rests on it.

    The class that uses it has ``card_text()`` and ``CARD_COLOR``, and calls :meth:`_start_card` when it is made.
    """

    CARD_COLOR = "#2196F3"

    def _start_card(self):
        self._card = None
        self._card_timer = QTimer()
        self._card_timer.setSingleShot(True)
        self._card_timer.setInterval(WAIT)
        self._card_timer.timeout.connect(self._show_card)
        self.setAcceptHoverEvents(True)

    def card(self):
        """The card with what is in the node now, made when it is first needed."""
        if self._card is None:
            self._card = NodeCard()
        self._card.set_text(self.card_text(), self.CARD_COLOR)
        return self._card

    def _show_card(self):
        """Show the card below the node, or above it when there is no room below."""
        views = self.scene().views() if self.scene() else []
        if not views or not self.isUnderMouse() or QApplication.mouseButtons() != Qt.NoButton:
            return
        view, box = views[0], self.sceneBoundingRect()
        node = view.mapFromScene(box).boundingRect()
        top = view.viewport().mapToGlobal(node.topLeft())
        card = self.card()
        middle = QPoint(top.x() + node.width() // 2, top.y() + node.height() // 2)
        screen = (QApplication.screenAt(middle) or QApplication.primaryScreen()).availableGeometry()
        x = max(screen.left() + GAP, min(middle.x() - card.width() // 2, screen.right() - card.width() - GAP))
        y = top.y() + node.height()
        if y + card.height() > screen.bottom():
            y = top.y() - card.height()
        card.move(x, y)
        card.show()
        card.raise_()

    def _hide_card(self):
        self._card_timer.stop()
        if self._card is not None:
            self._card.hide()

    def hoverEnterEvent(self, event):
        """The mouse comes: wait a moment, then show the card."""
        super().hoverEnterEvent(event)
        self._card_timer.start()

    def hoverLeaveEvent(self, event):
        """The mouse goes: hide the card."""
        self._hide_card()
        super().hoverLeaveEvent(event)

    def mousePressEvent(self, event):
        """The user moves or opens the node: the card would be in the way."""
        self._hide_card()
        super().mousePressEvent(event)
