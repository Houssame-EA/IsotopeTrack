"""A line in the chat with a picture, a text and buttons."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from results.ai.theme import Theme, fs


def picture(name, color):
    """A small picture for a line."""
    import qtawesome as qta
    return qta.icon(name, color=color).pixmap(QSize(14, 14))


class Line(QFrame):
    """A line with a picture, a text and buttons.

    Args:
        text (str): Rich text; anything from outside must be escaped.
        icon (str): Name of the picture.
        color (str): Its colour, a name of :class:`results.ai.theme.Theme`.
        buttons (Iterable[tuple[str, Callable, bool]]): Text, what a click does, and whether it is the main one.
    """

    def __init__(self, text, icon, color, buttons=()):
        super().__init__()
        self.setObjectName("aiRow")
        self._look = icon, color
        around = QVBoxLayout(self)
        around.setContentsMargins(0, 3, 0, 3)
        self._card = QFrame()
        self._card.setObjectName("aiLine")
        around.addWidget(self._card)
        row = QHBoxLayout(self._card)
        row.setContentsMargins(12, 8, 12, 8)
        row.setSpacing(8)
        self._icon = QLabel()
        row.addWidget(self._icon)
        self.label = QLabel()
        self.label.setWordWrap(True)
        self.label.setTextFormat(Qt.TextFormat.RichText)
        self.label.setText(text)
        row.addWidget(self.label, 1)
        self.buttons = {}
        for words, slot, main in buttons:
            button = QPushButton(words)
            button.setObjectName("fbPrimary" if main else "aiSmall")
            button.setAutoDefault(False)
            button.setMinimumWidth(64)
            button.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            button.clicked.connect(slot)
            row.addWidget(button)
            self.buttons[words] = button
        self.apply_theme()

    def say(self, text, icon="", color=""):
        """Show another text, and another picture when one is given."""
        self.label.setText(text)
        self._look = icon or self._look[0], color or self._look[1]
        self.apply_theme()

    def apply_theme(self):
        """Restyle for the current theme."""
        icon, color = self._look
        self._icon.setPixmap(picture(icon, Theme.c(color)))
        self._icon.setStyleSheet("background:transparent;border:none;")
        self.label.setStyleSheet(f"color:{Theme.c('text')};font-size:{fs(-2)}px;background:transparent;border:none;")
        self._card.setStyleSheet(f"QFrame#aiLine{{background:{Theme.c('surface')};border:1px solid {Theme.c('border_light')};border-radius:8px;}}")
