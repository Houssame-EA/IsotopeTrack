"""Tell when the user clicks somewhere else in a window."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Signal


class ClickAway(QObject):
    """Hears the clicks in a window that are not on some of its parts.

    It listens to the window of the system, which only gets what the user does,
    and only while it is asked to.
    """

    clicked = Signal()
    """The user clicked somewhere else; whatever is there gets the click after that."""

    def __init__(self, widget, parts):
        """Do not listen yet.

        Args:
            widget (QWidget): Anything in the window; it takes this object with it.
            parts (callable): Gives the widgets that a click may be on.
        """
        super().__init__(widget)
        self._parts, self._handle = parts, None

    def listen(self, on):
        """Begin or stop to listen.

        Args:
            on (bool): False to stop.
        """
        handle = self.parent().window().windowHandle() if on else None
        if handle is self._handle:
            return
        if self._handle is not None:
            self._handle.removeEventFilter(self)
        self._handle = handle
        if handle is not None:
            handle.installEventFilter(self)

    def eventFilter(self, _handle, event):
        """Look at a click before the window gets it."""
        if event.type() == QEvent.Type.MouseButtonPress:
            place = event.globalPosition().toPoint()
            if not any(part.isVisible() and part.rect().contains(part.mapFromGlobal(place)) for part in self._parts()):
                self.clicked.emit()
        return False
