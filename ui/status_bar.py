"""The status bar of the main window: what the app does, and how far it is."""
from __future__ import annotations

import shiboken6
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QSizePolicy,
    QStatusBar,
    QWidget,
)

from app.window_attributes import forward_attributes
from tools.theme import progress_bar_qss, theme

install_window_attributes = forward_attributes("status_bar", {
    "status_label": "label",
    "progress_bar": "bar",
})
"""Class decorator: the widgets of the status bar that the main window shows by name."""


class StatusBar(QStatusBar):
    """A line of text, and a progress bar while something is going on.

    Work that ends after its window was closed changes nothing any more.
    """

    def __init__(self, window):
        """Build the status bar.

        Args:
            window (MainWindow): Window that the bar is part of.
        """
        super().__init__(window)
        self.label = QLabel("Ready")
        self.label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.bar = QProgressBar()
        self.bar.setFixedSize(400, 16)
        self.bar.hide()
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(5, 2, 5, 2)
        layout.setSpacing(10)
        layout.addWidget(self.label, 1)
        layout.addWidget(self.bar)
        self.addPermanentWidget(row, 1)

    def apply_theme(self):
        """Use the colours of the current theme."""
        self.bar.setStyleSheet(progress_bar_qss(theme.palette))

    def set_text(self, text):
        """Show another text.

        Args:
            text (str): What the app does now, or what it has done.
        """
        if shiboken6.isValid(self.label):
            self.label.setText(text)

    def set_progress(self, value=None, visible=None):
        """Change the progress bar.

        Args:
            value (int | None): Percent, None to leave it.
            visible (bool | None): Whether the bar shows, None to leave it.
        """
        if not shiboken6.isValid(self.bar):
            return
        if visible is not None:
            self.bar.setVisible(visible)
        if value is not None:
            self.bar.setValue(value)
