"""The small card that says what is in a node, shown while the mouse is on it."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from PySide6.QtCore import QPoint, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QApplication, QWidget

from core.model import Isotope
from results.figure_builder.core.ordering import natural_key
from tools.theme import theme as _app_theme

WIDTH = 230
"""How wide a card is, at most."""

FEW_ISOTOPES = 5
"""Up to this many, the isotopes are written with their masses; more of them as elements."""

WAIT = 350
"""How long the mouse rests on a node before the card is shown, in milliseconds."""

PAD, GAP, DOT = 10, 6, 8


@dataclass
class CardText:
    """What a card says, each part in one line.

    Attributes:
        title (str): The name of the node.
        count (str): How much is in it, written beside the title.
        lines (list): A text, or a list of names of which as many are written as there is room for.
        warning (str): What the user has to look at.
    """

    title: str
    count: str = ""
    lines: list = field(default_factory=list)
    warning: str = ""


def isotope_names(isotopes):
    """The isotopes that a node sends on, from light to heavy.

    Args:
        isotopes (list | None): The isotopes that the node keeps, as names or as dicts with a ``label``.

    Returns:
        list[str]: Such as ``["⁵⁶Fe", "¹⁹⁷Au"]``; with more than :data:`FEW_ISOTOPES` the elements, each once.
    """
    known, others = [], []
    for item in isotopes or []:
        label = str(item["label"]) if isinstance(item, dict) else str(item)
        try:
            known.append(Isotope.named(label))
        except ValueError:
            others.append(label)
    known.sort()
    few = len(known) + len(others) <= FEW_ISOTOPES
    return [*dict.fromkeys(isotope.superscript if few else isotope.element for isotope in known), *others]


def different_parts(names):
    """Only what is different in the names: ``["snow_30A_x", "snow_31A_x"]`` is ``["30A", "31A"]``, in natural order.

    Args:
        names (Iterable[str]): The names of samples or groups.
    """
    names = sorted(dict.fromkeys(map(str, names)), key=natural_key)
    parts = [re.split(r"(?<=[_\s])", name) for name in names]
    if len(names) < 2:
        return names
    first = last = 0
    shortest = min(map(len, parts))
    while first < shortest - 1 and len({part[first] for part in parts}) == 1:
        first += 1
    while last < shortest - first - 1 and len({part[-1 - last] for part in parts}) == 1:
        last += 1
    short = ["".join(part[first:len(part) - last]).strip("_ ") for part in parts]
    return short if all(short) and len(set(short)) == len(names) else names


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


def fitted(names, metrics, room, between=", "):
    """As many names as there is room for, and how many more there are: ``A6, A7, A8 +12``.

    Args:
        names (list[str]): The names.
        metrics (QFontMetrics): Of the font they are written in.
        room (int): The width, in pixels.
        between (str): Written between two names.
    """
    for shown in range(len(names), 0, -1):
        text = between.join(names[:shown]) + (f" +{len(names) - shown}" if shown < len(names) else "")
        if metrics.horizontalAdvance(text) <= room:
            return text
    more = f" +{len(names) - 1}" if len(names) > 1 else ""
    return metrics.elidedText(names[0], Qt.ElideMiddle, room - metrics.horizontalAdvance(more)) + more if names else ""


class NodeCard(QWidget):
    """Draws a :class:`CardText` in the colours of the app, light or dark."""

    def __init__(self, parent=None):
        super().__init__(parent, Qt.ToolTip | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self._text = CardText("")
        self._rows = []
        self._accent = "#2196F3"

    def set_text(self, text, accent):
        """Show other words.

        Args:
            text (CardText): What the card says.
            accent (str): The colour of the node.
        """
        self._text, self._accent = text, accent
        title, small = QFontMetrics(self._font(12, True)), QFontMetrics(self._font(11))
        room = WIDTH - 2 * PAD
        self._rows = [fitted(line, small, room, "  " if place else ", ") if isinstance(line, list)
                      else small.elidedText(line, Qt.ElideRight, room) for place, line in enumerate(text.lines) if line]
        if text.warning:
            self._rows.append(small.elidedText(text.warning, Qt.ElideRight, room))
        widths = [small.horizontalAdvance(row) for row in self._rows]
        widths.append(DOT + 6 + title.horizontalAdvance(text.title)
                      + (14 + small.horizontalAdvance(text.count) if text.count else 0))
        self.setFixedSize(QSize(max(widths) + 2 * PAD + 2,
                                2 * PAD - 4 + title.height() + len(self._rows) * (small.height() + 3)))
        self.update()

    def rows(self):
        """list[str]: The lines below the title, as they are written."""
        return list(self._rows)

    @staticmethod
    def _font(size, bold=False):
        font = QFont()
        font.setPixelSize(size)
        font.setWeight(QFont.DemiBold if bold else QFont.Normal)
        return font

    def paintEvent(self, event):
        """Draw the card."""
        colors, text = _app_theme.palette, self._text
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor(colors.border), 1))
        painter.setBrush(QColor(colors.bg_secondary))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 8, 8)
        title, small = QFontMetrics(self._font(12, True)), QFontMetrics(self._font(11))
        base = PAD - 2 + title.ascent()
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(self._accent))
        painter.drawEllipse(QRectF(PAD, base - DOT, DOT, DOT))
        painter.setFont(self._font(12, True))
        painter.setPen(QColor(colors.text_primary))
        painter.drawText(PAD + DOT + 6, base, text.title)
        painter.setFont(self._font(11))
        painter.setPen(QColor(colors.text_muted))
        painter.drawText(self.width() - PAD - small.horizontalAdvance(text.count), base, text.count)
        for place, row in enumerate(self._rows):
            base += small.height() + 3
            last = place == len(self._rows) - 1
            painter.setPen(QColor(colors.danger if text.warning and last else
                                  colors.text_primary if place == 0 else colors.text_secondary))
            painter.drawText(PAD, base, row)
        painter.end()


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
