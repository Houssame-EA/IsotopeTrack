"""The panels of the main window below each other."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QSettings
from PySide6.QtWidgets import QFrame, QScrollArea, QVBoxLayout, QWidget

from ui.widgets.foldable import QWIDGETSIZE_MAX
from ui.widgets.grip import Grip

SPACING = 6
"""Between two panels, in pixels."""

PLOT_SHARE = 0.6
"""What the plot gets of the height that no panel needs."""

LEAST, MOST = 320, 2400
"""How low and how high the user can make the plot, in pixels."""

GRIP = 14
"""Height of the place below the plot where the mouse can take it, in pixels."""

CHOSEN = "panels/plot_height"
"""Name of the height in the settings; 0 is the automatic one."""


def _settings():
    return QSettings("IsotopeTrack", "IsotopeTrack")


class Page(QScrollArea):
    """The plot with the panels below it. It scrolls when the window is too low for all of them.

    What a hidden panel leaves free goes to the open panels that can use it, and stays empty when there is none.
    The plot keeps its height, so that it does not jump when a panel is hidden. The user can drag the line below
    the plot to give it another height, which is kept for the next start.

    Attributes:
        chosen (int): The height that the user gave the plot, in pixels; 0 for the automatic one.
    """

    def __init__(self, plot, *panels):
        """Put the panels in their places.

        Args:
            plot (QWidget): The plot, with ``allow_low()`` for a height below its usual least one.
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
        self._grip, self._before, self._usual = Grip(page), 0, 0
        self._grip.grabbed.connect(self._grab)
        self._grip.dragged.connect(lambda way: self._choose(self._before + way))
        self._grip.released.connect(self._keep)
        self._grip.reset.connect(self.reset_height)
        self.chosen = 0
        for watched in (page, plot):
            watched.installEventFilter(self)
        kept = _settings().value(CHOSEN, 0, type=int)
        if kept:
            self._choose(kept)
        self._share()

    def _grab(self):
        self._before = self._plot.height()

    def _choose(self, height):
        """Give the plot a height that stays."""
        if not self.chosen:
            self._usual = self._plot.minimumSizeHint().height()
        self.chosen = min(max(LEAST, height), MOST)
        self._plot.allow_low(True)
        self._plot.setFixedHeight(self.chosen)
        self._share()

    def _keep(self):
        _settings().setValue(CHOSEN, self.chosen)

    def reset_height(self):
        """Go back to the automatic height."""
        self.chosen = 0
        self._plot.allow_low(False)
        self._plot.setMinimumHeight(0)
        self._plot.setMaximumHeight(QWIDGETSIZE_MAX)
        self._keep()
        self._share()

    def eventFilter(self, watched, event):
        """Share the height again when a panel needs another one, and keep the line below the plot."""
        if watched is self._plot:
            if event.type() in (QEvent.Type.Resize, QEvent.Type.Move):
                place = self._plot.geometry()
                self._grip.setGeometry(place.x(), place.bottom() + 1 + (SPACING - GRIP) // 2, place.width(), GRIP)
                self._grip.raise_()
        elif event.type() == QEvent.Type.LayoutRequest and watched is self.widget():
            self._share()
        return super().eventFilter(watched, event)

    def resizeEvent(self, event):
        """Share the new height."""
        super().resizeEvent(event)
        self._share()

    def _share(self):
        """Keep the plot as high as when every panel is open, and leave the rest to the open panels.

        It runs after each request for a new layout. Every change of the layout is such a request, so nothing is
        set that is the same already; otherwise this would never end.
        """
        if not self.chosen:
            margins = self._layout.contentsMargins()
            plot = max(self._usual, self._plot.minimumSizeHint().height())
            needed = sum(panel.open_room if panel.folded else panel.minimumSizeHint().height() for panel in self._panels)
            left = (self.viewport().height() - margins.top() - margins.bottom()
                    - SPACING * (self._layout.count() - 1) - plot - needed)
            height = plot + int(PLOT_SHARE * max(0, left))
            if self._plot.maximumHeight() != height:
                self._plot.setMaximumHeight(height)
        used = any(panel.gets_room and not panel.folded for panel in self._panels)
        place, stretch = self._layout.indexOf(self._empty), 0 if used else 1
        if self._layout.stretch(place) != stretch:
            self._layout.setStretch(place, stretch)
