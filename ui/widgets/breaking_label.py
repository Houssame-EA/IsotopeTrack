"""A text that also goes on to the next line inside a long name, such as the name of a sample."""
from __future__ import annotations

import re

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QKeySequence, QTextDocument
from PySide6.QtWidgets import QLabel, QMenu

BREAK = "\u200b"
"""A space without a width: a line can end there, and nothing is seen."""

LONGEST = 12
"""Letters that stay together at least; only longer words are broken."""

_WORD = re.compile(rf"(<[^>]*>|&\w+;|&#\d+;)|[^\s<>&]{{{LONGEST + 1},}}")
_AFTER = re.compile(r"(?<=[_\-./\\+@])(?=[^_\-./\\+@])")


def breakable(text):
    """Let a line end inside the long words of a text.

    Args:
        text (str): The text, which can be HTML; its tags stay as they are.

    Returns:
        str: The text with :data:`BREAK` after signs such as ``_`` and ``-``,
        and inside parts that are still too long.
    """
    def broken(found):
        if found.group(1):
            return found.group(0)
        parts = _AFTER.split(found.group(0))
        return BREAK.join(part[start:start + LONGEST] for part in parts for start in range(0, len(part), LONGEST))

    return _WORD.sub(broken, text)


class BreakingLabel(QLabel):
    """A label with lines that also end inside long names, so that it is never wider than its place.

    What is copied from it is the text as it was given.
    """

    def __init__(self, text="", name="", parent=None):
        """Build the label.

        Args:
            text (str): The text, which can be HTML.
            name (str): Its object name, for the style sheet.
            parent (QWidget | None): Optional parent widget.
        """
        super().__init__(parent)
        self.setObjectName(name)
        self.setWordWrap(True)
        self.setText(text)

    def setText(self, text):
        """Show a text.

        Args:
            text (str): The text, which can be HTML.
        """
        super().setText(breakable(text))

    def text(self):
        """The text as it was given."""
        return super().text().replace(BREAK, "")

    def selectedText(self):
        """The part that the user marked, as it was given."""
        return super().selectedText().replace(BREAK, "")

    def select_all(self):
        """Mark the whole text."""
        written = QTextDocument()
        written.setHtml(super().text())
        self.setSelection(0, written.characterCount() - 1)

    def copy(self):
        """Copy the marked part."""
        QGuiApplication.clipboard().setText(self.selectedText())

    def keyPressEvent(self, event):
        """Copy with the usual keys."""
        if event.matches(QKeySequence.StandardKey.Copy) and self.hasSelectedText():
            self.copy()
            event.accept()
        else:
            super().keyPressEvent(event)

    def contextMenuEvent(self, event):
        """Offer to copy the marked part, or to mark everything."""
        if not self.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByMouse:
            super().contextMenuEvent(event)
            return
        menu = QMenu(self)
        copy = menu.addAction("Copy", self.copy)
        copy.setEnabled(self.hasSelectedText())
        menu.addAction("Select All", self.select_all)
        menu.exec(event.globalPos())
        menu.deleteLater()
