"""Widgets that do not change when the user scrolls the page they are on."""
from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QSpinBox


class _NoWheel:
    """Leaves the mouse wheel to the page."""

    def wheelEvent(self, event):
        """Let the page scroll.

        Args:
            event (QWheelEvent): The turn of the wheel.
        """
        event.ignore()


class NoWheelSpinBox(_NoWheel, QDoubleSpinBox):
    """A box for a number with decimals."""


class NoWheelIntSpinBox(_NoWheel, QSpinBox):
    """A box for a whole number."""


class NoWheelComboBox(_NoWheel, QComboBox):
    """A list of choices."""
