"""Questions that wait until the model has finished the one before."""
from __future__ import annotations

from dataclasses import dataclass, field

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
)

ASK, EXPLORE = "ask", "explore"

SHOWN = 4
"""More questions than this are only counted."""


@dataclass
class Waiting:
    """A question in the line.

    Attributes:
        text (str): The question.
        files (list[dict]): What is attached to it.
        kind (str): :data:`ASK` or :data:`EXPLORE`.
    """

    text: str
    files: list = field(default_factory=list)
    kind: str = ASK

    @property
    def title(self):
        """str: How it is shown, in one line."""
        text = " ".join((self.text or ", ".join(file["name"] for file in self.files)).split())
        return f"Explore: {text or 'the whole dataset'}" if self.kind == EXPLORE else text


class _Row(QFrame):
    def __init__(self, waiting, place, edit, remove):
        super().__init__()
        self.setObjectName("aiPlain")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        number = QLabel(f"{place}")
        number.setObjectName("aiHint")
        row.addWidget(number)
        self._title = waiting.title
        self.text = QLabel()
        self.text.setObjectName("aiWaiting")
        self.text.setToolTip(waiting.text)
        self.text.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        row.addWidget(self.text, 1)
        for sign, tip, action in (("Edit", "Put it back in the box below", edit), ("✕", "Take it out", remove)):
            button = QToolButton()
            button.setObjectName("aiRowTool")
            button.setText(sign)
            button.setToolTip(tip)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, action=action: action(waiting))
            row.addWidget(button)

    def resizeEvent(self, event):
        """End a long question with three points."""
        super().resizeEvent(event)
        self.text.setText(self.text.fontMetrics().elidedText(
            self._title, Qt.TextElideMode.ElideRight, max(40, self.text.width())))


class QueuePanel(QFrame):
    """The line of questions, above the box for a new one. Hidden while it is empty.

    Attributes:
        edited (Signal): A question goes back to the box.
        resumed (Signal): The line may go on after it was held.
    """

    edited = Signal(object)
    resumed = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("aiQueue")
        self.waiting, self.is_held = [], False
        inside = QVBoxLayout(self)
        inside.setContentsMargins(14, 8, 10, 8)
        inside.setSpacing(4)
        top = QHBoxLayout()
        self.title = QLabel()
        self.title.setObjectName("aiCardTitle")
        top.addWidget(self.title, 1)
        self.go_on = QPushButton("Continue")
        self.go_on.setObjectName("aiSmall")
        self.go_on.setToolTip("Ask the questions that wait")
        self.go_on.clicked.connect(self.resume)
        self.clear_button = QPushButton("Remove all")
        self.clear_button.setObjectName("aiSmall")
        self.clear_button.clicked.connect(self.clear)
        for button in (self.go_on, self.clear_button):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setAutoDefault(False)
            top.addWidget(button)
        inside.addLayout(top)
        self._rows = QVBoxLayout()
        self._rows.setSpacing(2)
        inside.addLayout(self._rows)
        self._show()

    def add(self, waiting):
        """Put a question at the end of the line.

        Args:
            waiting (Waiting): The question.
        """
        self.waiting.append(waiting)
        self._show()

    def take(self):
        """Take the next question out.

        Returns:
            Waiting | None: None when the line is empty or held.
        """
        if not self.waiting or self.is_held:
            return None
        first = self.waiting.pop(0)
        self._show()
        return first

    def hold(self):
        """Keep the questions, but do not ask them, such as after Stop or an error."""
        self.is_held = bool(self.waiting)
        self._show()

    def resume(self):
        """Go on with the line."""
        self.is_held = False
        self._show()
        self.resumed.emit()

    def clear(self):
        """Forget all questions."""
        self.waiting.clear()
        self.is_held = False
        self._show()

    def _remove(self, waiting):
        if waiting in self.waiting:
            self.waiting.remove(waiting)
        self.is_held = self.is_held and bool(self.waiting)
        self._show()

    def _edit(self, waiting):
        self._remove(waiting)
        self.edited.emit(waiting)

    def _show(self):
        while self._rows.count():
            gone = self._rows.takeAt(0).widget()
            gone.hide()
            gone.deleteLater()
        for place, waiting in enumerate(self.waiting[:SHOWN], 1):
            self._rows.addWidget(_Row(waiting, place, self._edit, self._remove))
        count = len(self.waiting)
        more = f", {count - SHOWN} not shown" if count > SHOWN else ""
        self.title.setText(f"{'Paused' if self.is_held else 'Next'}  ·  {count} question{'s' if count != 1 else ''}{more}")
        self.go_on.setVisible(self.is_held)
        self.setVisible(bool(count))
