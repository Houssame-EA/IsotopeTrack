"""Widgets that do not change when the user scrolls the page they are on."""
from __future__ import annotations

from PySide6.QtWidgets import QDoubleSpinBox


class NoWheelSpinBox(QDoubleSpinBox):
    """A number box that leaves the mouse wheel to the page."""

    def wheelEvent(self, event):
        """Let the page scroll.

        Args:
            event (QWheelEvent): The turn of the wheel.
        """
        event.ignore()
