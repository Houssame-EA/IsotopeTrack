"""The square card of a warning, and the small button of each kind of warning."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from tools.theme import theme
from ui.warnings.sketch import Sketch, SketchView, blue
from ui.widgets.glass_card import GlassCard

WIDTH = 356
"""Width of the card."""

INSIDE = WIDTH - 32
"""Width of what is in it."""


def percent(change):
    """A change as a text, such as ``"−34 %"``.

    Args:
        change (float): −0.34 for 34 % less.
    """
    return f"{'−' if change < 0 else '+'}{abs(change) * 100:.0f} %"


def some(count, word):
    """A number with its word, such as ``"1 isotope"`` or ``"1,200 isotopes"``.

    Args:
        count (int): How many.
        word (str): For one of them.
    """
    return f"{count:,} {word}{'' if count == 1 else 's'}"


@dataclass(frozen=True)
class Message:
    """What a card says about one problem.

    Attributes:
        key (object): Tells it from the others, so that the card stays on it.
        isotope (str): Such as ``"⁵⁶Fe"``.
        place (str): Where the problem is, such as ``"in Sample 1"``.
        value (str): The one number that matters, such as ``"−35 %"``.
        sketch (Sketch): A small drawing of it.
        ends (tuple[str, str]): What is at the left and the right of the drawing.
        fact (str): When, or above what, in a few words.
        advice (str): What helps, or what was done.
        solved (bool): Nothing is left to do.
        calm (bool): It only tells something; the other warnings of its kind decide whether all is done.
        more (str): A longer text for the mouse over the fact.
        show (callable | None): Shows it in the window.
        action (str): The button that does what is advised.
        action_tip (str): A longer text for the mouse over it.
        act (callable | None): Does it; takes what was typed.
        entry (str | None): What to type, None when there is nothing.
        typed (str): What stands there at first.
    """

    key: object
    isotope: str
    place: str
    value: str
    sketch: Sketch
    ends: tuple
    fact: str
    advice: str
    solved: bool = False
    calm: bool = False
    more: str = ""
    show: Callable | None = field(default=None, compare=False)
    action: str = ""
    action_tip: str = ""
    act: Callable | None = field(default=None, compare=False)
    entry: str | None = None
    typed: str = ""


def draw_sign(painter, side):
    """Draw a triangle with an exclamation mark, in blue lines.

    Args:
        painter (QPainter): What to draw with.
        side (int): Its width and height.
    """
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(blue()), side * 0.095, Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    shape = QPainterPath(QPointF(side * 0.5, side * 0.1))
    shape.lineTo(side * 0.94, side * 0.88)
    shape.lineTo(side * 0.06, side * 0.88)
    shape.closeSubpath()
    painter.drawPath(shape)
    painter.drawLine(QPointF(side * 0.5, side * 0.40), QPointF(side * 0.5, side * 0.59))
    painter.drawPoint(QPointF(side * 0.5, side * 0.73))


class _Sign(QWidget):
    """The sign of the card."""

    def __init__(self, size=20):
        super().__init__()
        self.setFixedSize(size, size)

    def paintEvent(self, event):
        """Draw it."""
        draw_sign(QPainter(self), self.width())


class WarningCard(GlassCard):
    """Shows a :class:`Message`: which isotope, how much, a drawing, and what to do.

    Args:
        window (QWidget): Window that it belongs to.
        behind (QWidget | None): See :class:`ui.widgets.glass_card.GlassCard`.
    """

    show_wanted = Signal()
    action_wanted = Signal(str)
    close_wanted = Signal()
    step_wanted = Signal(int)

    def __init__(self, window, behind=None):
        super().__init__(window, behind)
        self.setObjectName("warningCard")
        self.setFixedWidth(WIDTH)
        self.title, self.page = self._label("cardTitle"), self._label("cardQuiet")
        self.back, self.forward, self.close_button = (
            self._small(text, tip) for text, tip in
            (("‹", "The one before"), ("›", "The next one"), ("✕", "Hide. The button at the top brings it back")))
        self.back.clicked.connect(lambda: self.step_wanted.emit(-1))
        self.forward.clicked.connect(lambda: self.step_wanted.emit(1))
        self.close_button.clicked.connect(self.close_wanted)
        self.isotope, self.beside, self.below, self.value, self.begin, self.end, self.fact, self.advice = (
            self._label(name) for name in ("cardIsotope", "cardQuiet", "cardBelow", "cardValue",
                                           "cardEnd", "cardEnd", "cardFact", "cardAdvice"))
        self.advice.setWordWrap(True)
        self.sketch = SketchView()
        self.show_button, self.action_button = self._button("Show"), self._button("")
        self.show_button.setObjectName("cardMain")
        self.entry = QLineEdit()
        self.entry.setFixedSize(92, 30)
        self.show_button.clicked.connect(self.show_wanted)
        self.action_button.clicked.connect(lambda: self.action_wanted.emit(self.entry.text()))
        self.entry.returnPressed.connect(lambda: self.action_wanted.emit(self.entry.text()))
        self.entry.textChanged.connect(lambda: self.changed())
        self._arrange()
        self.apply_theme()

    @staticmethod
    def _label(name):
        label = QLabel()
        label.setObjectName(name)
        return label

    @staticmethod
    def _button(text):
        button = QPushButton(text)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFixedHeight(30)
        return button

    @staticmethod
    def _small(text, tip):
        button = QToolButton()
        button.setText(text)
        button.setToolTip(tip)
        button.setFixedSize(22, 22)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        return button

    def _arrange(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 14, 16)
        layout.setSpacing(0)
        rows = (
            ((_Sign(), 8, self.title, None, self.back, self.page, self.forward, 4, self.close_button), 6),
            ((self.isotope, 6, self.beside, None, self.value, 4), 0),
            ((self.below, None), 6),
            ((self.sketch,), 0),
            ((self.begin, None, self.end, 4), 8),
            ((self.fact, None), 6),
            (((self.advice, 1),), 12),
            ((self.show_button, 8, self.entry, 4, self.action_button, None), 0),
        )
        for parts, below in rows:
            row = QHBoxLayout()
            row.setSpacing(0)
            for part in parts:
                if part is None:
                    row.addStretch()
                elif isinstance(part, int):
                    row.addSpacing(part)
                elif isinstance(part, tuple):
                    row.addWidget(*part)
                else:
                    row.addWidget(part)
            layout.addLayout(row)
            layout.addSpacing(below)

    def show_message(self, title, message, page, pages):
        """Show another message.

        Args:
            title (str): The kind of warning.
            message (Message): What to say.
            page (int): Its number, from 0.
            pages (int): How many there are.
        """
        self.title.setText(title)
        self.isotope.setText(message.isotope)
        self._name_place(message.place)
        self.value.setText(message.value)
        self.value.setProperty("long", len(message.value) > 9)
        self.value.style().polish(self.value)
        self.sketch.show_sketch(message.sketch)
        for label, text in zip((self.begin, self.end), message.ends):
            label.setText(text)
        self.fact.setText(QFontMetrics(self._font(13, True)).elidedText(
            message.fact, Qt.TextElideMode.ElideRight, INSIDE))
        self.fact.setToolTip(message.more or message.fact)
        self.advice.setText(message.advice)
        self.advice.ensurePolished()
        self.advice.setFixedHeight(self.advice.heightForWidth(INSIDE))
        self.show_button.setVisible(message.show is not None)
        self.action_button.setVisible(message.act is not None)
        self.action_button.setText(message.action)
        self.action_button.setToolTip(message.action_tip)
        self.entry.setVisible(message.entry is not None)
        if message.entry is not None:
            self.entry.setPlaceholderText(message.entry)
            self.entry.setText(message.typed)
        self.page.setText(f"{page + 1} of {pages}")
        for part in (self.page, self.back, self.forward):
            part.setVisible(pages > 1)
        self.ensurePolished()
        self.layout().activate()
        self.adjustSize()
        self.changed()
        self.look_behind_soon()

    def _name_place(self, text):
        """Show the place beside the isotope, or in a line of its own when it is long."""
        fits = QFontMetrics(self._font(13)).horizontalAdvance(text) < INSIDE / 2
        self.beside.setText(text if fits else "")
        self.below.setText("" if fits else QFontMetrics(self._font(12)).elidedText(
            text, Qt.TextElideMode.ElideMiddle, INSIDE))
        self.below.setVisible(not fits)
        for label in (self.beside, self.below):
            label.setToolTip(text)

    def _font(self, pixels, bold=False):
        font = QFont(self.font())
        font.setPixelSize(pixels)
        font.setBold(bold)
        return font

    def apply_theme(self):
        """Use the colours of the current theme."""
        super().apply_theme()
        p, color, own = theme.palette, blue(), "QFrame#warningCard > QLabel"
        quiet = "rgba(255,255,255,28)" if theme.is_dark else "rgba(0,0,0,18)"
        over = "rgba(255,255,255,48)" if theme.is_dark else "rgba(0,0,0,32)"
        self.setStyleSheet(f"""
            QFrame#warningCard {{ background: transparent; border: none; }}
            {own} {{ color: {p.text_primary}; background: transparent; font-size: 13px; }}
            {own}#cardTitle {{ font-size: 16px; font-weight: 700; }}
            {own}#cardIsotope {{ font-size: 15px; font-weight: 700; }}
            {own}#cardQuiet {{ color: {p.text_secondary}; }}
            {own}#cardBelow {{ color: {p.text_secondary}; font-size: 12px; }}
            {own}#cardValue {{ color: {color}; font-size: 22px; font-weight: 700; }}
            {own}#cardValue[long="true"] {{ font-size: 16px; }}
            {own}#cardEnd {{ color: {p.text_secondary}; font-size: 11px; }}
            {own}#cardFact {{ color: {color}; font-weight: 600; }}
            QPushButton {{ color: {p.text_primary}; background: {quiet}; border: none; border-radius: 15px;
                padding: 0 13px; font-size: 13px; font-weight: 600; }}
            QPushButton:hover {{ background: {over}; }}
            QPushButton#cardMain {{ color: white; background: {p.accent}; }}
            QPushButton#cardMain:hover {{ background: {QColor(p.accent).lighter(112).name()}; }}
            QLineEdit {{ color: {p.text_primary}; background: {p.bg_primary}; border: 1px solid {p.border};
                border-radius: 15px; padding: 0 12px; font-size: 13px; }}
            QLineEdit:focus {{ border-color: {color}; }}
            QToolButton {{ color: {p.text_secondary}; background: transparent; border: none;
                border-radius: 11px; font-size: 14px; }}
            QToolButton:hover {{ background: {quiet}; color: {p.text_primary}; }}
        """)
        self.changed()


class WarningButton(QPushButton):
    """The button of a kind of warning. It stays as long as there is something to say."""

    def __init__(self):
        super().__init__()
        self.setObjectName("warningButton")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(28)
        self._open = False
        self.hide()
        self.apply_theme()

    def say(self, text, tip, is_open):
        """Show another text.

        Args:
            text (str): What there is.
            tip (str): A longer text for the mouse over it.
            is_open (bool): Whether the card shows it now.
        """
        self.setText(text)
        self.setToolTip(tip)
        if is_open != self._open:
            self._open = is_open
            self.apply_theme()

    def apply_theme(self):
        """Use the colours of the current theme."""
        picture = QPixmap(48, 48)
        picture.fill(Qt.GlobalColor.transparent)
        painter = QPainter(picture)
        draw_sign(painter, 48)
        painter.end()
        self.setIcon(QIcon(picture))
        color = QColor(blue())
        soft = f"rgba({color.red()},{color.green()},{color.blue()},"
        self.setStyleSheet(
            f"QPushButton {{ color: {blue()}; background: {soft}{72 if self._open else 32});"
            f" border: 1px solid {soft}{200 if self._open else 90});"
            " border-radius: 14px; padding: 0 12px; font-size: 12px; font-weight: 600; }"
            f" QPushButton:hover {{ background: {soft}64); }}")
