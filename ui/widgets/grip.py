"""The short line below the plot of the main window, which makes the plot higher or lower."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from tools.theme import theme

LINE = 44, 4
"""Width and height of the line, in pixels."""


class Grip(QWidget):
    """A line that the user drags up or down. A double click asks for the automatic height."""

    grabbed = Signal()
    """The user pressed on it."""

    dragged = Signal(int)
    """How far it is below the place where it was pressed, in pixels."""

    released = Signal()
    """The user let it go."""

    reset = Signal()
    """The automatic height is wanted."""

    def __init__(self, parent=None):
        """Make the line.

        Args:
            parent (QWidget | None): Parent widget.
        """
        super().__init__(parent)
        self._start = None
        self.setCursor(Qt.CursorShape.SplitVCursor)
        self.setToolTip("Drag to make the plot higher or lower.\nDouble-click for the automatic height.")
        self.setAccessibleName("Height of the plot")

    def enterEvent(self, event):
        """Show that it can be dragged."""
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        """Go back to the quiet colour."""
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        """Begin to drag with the left button."""
        if event.button() == Qt.MouseButton.LeftButton:
            self._start = event.globalPosition().y()
            self.grabbed.emit()

    def mouseMoveEvent(self, event):
        """Tell how far the mouse is from where it began."""
        if self._start is not None:
            self.dragged.emit(round(event.globalPosition().y() - self._start))

    def mouseReleaseEvent(self, event):
        """End the drag."""
        if self._start is not None and event.button() == Qt.MouseButton.LeftButton:
            self._start = None
            self.released.emit()
            self.update()

    def mouseDoubleClickEvent(self, event):
        """Ask for the automatic height."""
        if event.button() == Qt.MouseButton.LeftButton:
            self._start = None
            self.reset.emit()

    def paintEvent(self, _event):
        """Draw the line in the middle."""
        p, painter = theme.palette, QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p.accent if self._start is not None or self.underMouse() else p.border))
        width, height = LINE
        painter.drawRoundedRect(QRectF((self.width() - width) / 2, (self.height() - height) / 2, width, height), 2, 2)
