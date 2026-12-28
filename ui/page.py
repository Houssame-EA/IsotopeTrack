"""The panels of the main window below each other."""
from __future__ import annotations

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QFrame, QScrollArea, QVBoxLayout, QWidget

SPACING = 6
"""Between two panels, in pixels."""

PLOT_SHARE = 0.6
"""What the plot gets of the height that no panel needs."""


class Page(QScrollArea):
    """The plot with the panels below it. It scrolls when the window is too low for all of them.

    What a hidden panel leaves free goes to the open panels that can use it, and stays empty when there is none.
    The plot keeps its height, so that it does not jump when a panel is hidden.
    """

    def __init__(self, plot, *panels):
        """Put the panels in their places.

        Args:
            plot (QWidget): The plot.
            *panels (QWidget): Those below it, from top to bottom, which can be hidden. Each has ``folded``,
                ``open_room`` (the least height when it is open) and ``gets_room`` (whether it can use more).
        """
        super().__init__()
        self._plot, self._panels = plot, panels
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        page = QWidget()
        self._layout = QVBoxLayout(page)
        self._layout.setSpacing(SPACING)
        self._layout.addWidget(plot, 3)
        for panel in panels:
            self._layout.addWidget(panel, int(panel.gets_room))
        self._empty = QWidget()
        self._layout.addWidget(self._empty)
        self.setWidget(page)
        page.installEventFilter(self)
        self._share()

    def eventFilter(self, watched, event):
        """Share the height again when a panel needs another one."""
        if event.type() == QEvent.Type.LayoutRequest and watched is self.widget():
            self._share()
        return super().eventFilter(watched, event)

    def resizeEvent(self, event):
        """Share the new height."""
        super().resizeEvent(event)
        self._share()

    def _share(self):
        """Keep the plot as high as when every panel is open, and leave the rest to the open panels."""
        margins = self._layout.contentsMargins()
        plot = self._layout.itemAt(0).minimumSize().height()
        needed = sum(panel.open_room if panel.folded else panel.minimumSizeHint().height() for panel in self._panels)
        left = (self.viewport().height() - margins.top() - margins.bottom()
                - SPACING * (self._layout.count() - 1) - plot - needed)
        height = plot + int(PLOT_SHARE * max(0, left))
        if self._plot.maximumHeight() != height:
            self._plot.setMaximumHeight(height)
        used = any(panel.gets_room and not panel.folded for panel in self._panels)
        self._layout.setStretchFactor(self._empty, 0 if used else 1)
