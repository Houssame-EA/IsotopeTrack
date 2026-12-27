"""What an empty conversation shows: the connected data, and questions to begin with."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

WIDTH = 760
"""The page does not get wider than this."""


class QuestionCard(QFrame):
    """A question that is asked with a click."""

    clicked = Signal(str)

    def __init__(self, title, question):
        super().__init__()
        self.setObjectName("aiQuestion")
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(title)
        self.question = question
        inside = QVBoxLayout(self)
        inside.setContentsMargins(14, 10, 14, 11)
        inside.setSpacing(2)
        for text, look in ((title, "aiCardTitle"), (question, "aiNote")):
            told = QLabel(text)
            told.setObjectName(look)
            told.setWordWrap(True)
            told.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
            inside.addWidget(told)
        inside.addStretch()

    def mouseReleaseEvent(self, event):
        """Ask it."""
        super().mouseReleaseEvent(event)
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.question)

    def keyPressEvent(self, event):
        """Ask it with Enter or Space."""
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit(self.question)
        else:
            super().keyPressEvent(event)


class StartPage(QScrollArea):
    """The page of a conversation without messages.

    Attributes:
        asked (Signal): A question was chosen.
        model_wanted (Signal): The user wants to choose a model.
    """

    asked = Signal(str)
    model_wanted = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("aiPlain")
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        around = QWidget()
        around.setObjectName("aiPlain")
        row = QHBoxLayout(around)
        row.setContentsMargins(24, 24, 24, 24)
        page = QWidget()
        page.setObjectName("aiPlain")
        page.setMaximumWidth(WIDTH)
        page.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        row.addStretch(1)
        row.addWidget(page, 100)
        row.addStretch(1)
        column = QVBoxLayout(page)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        column.addStretch(2)
        self.icon = QLabel()
        self.title = QLabel("What do you want to know about your data?")
        self.title.setObjectName("aiHello")
        self.title.setWordWrap(True)
        self.about = QLabel()
        self.about.setObjectName("aiAbout")
        self.about.setWordWrap(True)
        for told in (self.icon, self.title, self.about):
            told.setAlignment(Qt.AlignmentFlag.AlignCenter)
            column.addWidget(told)
        self.model_button = QPushButton("Choose a model")
        self.model_button.setObjectName("fbPrimary")
        self.model_button.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.model_button.clicked.connect(self.model_wanted)
        column.addWidget(self.model_button, alignment=Qt.AlignmentFlag.AlignCenter)
        column.addSpacing(10)
        self._grid = QGridLayout()
        self._grid.setSpacing(10)
        self._grid.setColumnStretch(0, 1)
        self._grid.setColumnStretch(1, 1)
        column.addLayout(self._grid)
        column.addSpacing(6)
        self.local = QLabel("The model runs on your own computer. Your data stays here.")
        self.local.setObjectName("aiNote")
        self.local.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column.addWidget(self.local)
        column.addStretch(3)
        self.setWidget(around)
        self.cards = []

    def show_icon(self, icon):
        """Show another picture above the title, such as after the theme changed.

        Args:
            icon (QIcon): The picture.
        """
        self.icon.setPixmap(icon.pixmap(QSize(30, 30)))

    def show_data(self, about, questions, ready, local=True):
        """Show other data.

        Args:
            about (str): What is connected.
            questions (Iterable[tuple[str, str]]): Title and text of each.
            ready (bool): Whether a model can answer.
            local (bool): Whether the model runs on this computer, as far as it is known.
        """
        self.about.setText(about if ready else f"{about}\nStart Ollama or an MLX server, or choose a model first.")
        self.model_button.setVisible(not ready)
        self.local.setVisible(local)
        for card in self.cards:
            self._grid.removeWidget(card)
            card.hide()
            card.deleteLater()
        self.cards = [QuestionCard(title, question) for title, question in questions]
        for place, card in enumerate(self.cards):
            card.setEnabled(ready)
            card.setProperty("off", not ready)
            card.clicked.connect(self.asked)
            self._grid.addWidget(card, place // 2, place % 2)
