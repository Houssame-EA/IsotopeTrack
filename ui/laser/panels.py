"""The images of the chosen isotopes beside each other, each with its own colour bar."""
from __future__ import annotations

import math

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QGridLayout, QWidget

from ui.laser.picture import LargeImage

MOST_PANELS = 12
"""So many images are shown beside each other."""

SHAPE = 1.9
"""Width over height that a panel should have."""

BESIDE = 0.55
"""How much wider than its image a panel with the real shape is, for the colour bar and the numbers, over its height."""


def shape_of(shown):
    """Width over height that a panel needs for an image.

    Args:
        shown (ui.laser.shown.Shown): The image.
    """
    if not shown.square or not shown.spacing:
        return SHAPE
    return min(max(0.75 * shown.width / shown.height, 0.3), 4.0) + BESIDE


def columns_for(count, width, height, shape=SHAPE):
    """In how many columns some panels have the best shape.

    Args:
        count (int): Number of panels.
        width, height (float): The room for all.
        shape (float): Width over height that is the best for a panel.

    Returns:
        int: Number of columns.
    """
    def away(columns):
        return abs(math.log(width / columns / (height / math.ceil(count / columns)) / shape))
    return min(range(1, count + 1), key=away)


class ImagePanels(QWidget):
    """One large image, or a panel for each chosen isotope. All have the same axes and the same region.

    Attributes:
        first (LargeImage): The first panel, which is always there.
    """

    pointed = Signal(str)
    """What is under the mouse."""

    region_changed = Signal()
    """The region is somewhere else, or it came or went."""

    picked = Signal(int)
    """A panel was clicked: its number."""

    def __init__(self, parent=None):
        """Make the first panel."""
        super().__init__(parent)
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(4)
        self._panels, self._shown = [], []
        self._add()
        self.first = self._panels[0]

    def _add(self):
        panel, number = LargeImage(), len(self._panels)
        panel.pointed.connect(self.pointed)
        panel.region_changed.connect(lambda: self._region_moved(panel))
        panel.clicked.connect(lambda: self.picked.emit(number))
        if self._panels:
            panel.follow(self._panels[0])
        self._panels.append(panel)

    @property
    def panels(self):
        """list[LargeImage]: Those that are shown."""
        return self._panels[:max(1, len(self._shown))]

    @property
    def region(self):
        """tuple[slice, slice] | None: Rows and pixels in the region; None without one."""
        return self.first.region

    def set_region(self, wanted):
        """Show the region in all panels, or take it away.

        Args:
            wanted (bool): Whether there is one.
        """
        for panel in self._panels[1:]:
            panel.take_region(self.first, wanted)
        self.first.set_region(wanted)

    def place_region(self, rows, columns):
        """Put the region on some pixels, see :meth:`ui.laser.picture.LargeImage.place_region`."""
        self.first.place_region(rows, columns)

    def _region_moved(self, moved):
        """Put the region at the same place in the other panels."""
        for panel in self._panels:
            if panel is not moved:
                panel.take_region(moved, moved.region is not None)
        self.region_changed.emit()

    def apply_theme(self):
        """Use the colours of the theme."""
        for panel in self._panels:
            panel.apply_theme()

    def show_images(self, shown, active=0):
        """Draw images.

        Args:
            shown (list[ui.laser.shown.Shown]): One for each panel, at most :data:`MOST_PANELS`.
            active (int): The panel whose colours and scale the user changes.
        """
        while len(self._panels) < len(shown):
            self._add()
        self._shown = shown
        self._arrange()
        columns, many = self._columns, len(shown) > 1
        for number, (panel, one) in enumerate(zip(self._panels, shown)):
            panel.show_image(one, title=one.title if many else "", active=many and number == active,
                             left=number % columns == 0, bottom=number + columns >= len(shown))
            if number:
                panel.take_region(self.first, self.region is not None)

    def _best_columns(self):
        return columns_for(len(self._shown), max(1, self.width()), max(1, self.height()), shape_of(self._shown[0]))

    def _arrange(self):
        """Give each panel its place in the grid."""
        count = max(1, len(self._shown))
        self._columns = self._best_columns()
        rows = math.ceil(count / self._columns)
        for number, panel in enumerate(self._panels):
            if number < count:
                self._grid.addWidget(panel, number // self._columns, number % self._columns)
            panel.setVisible(number < count)
        for place in range(max(self._grid.columnCount(), self._grid.rowCount())):
            self._grid.setColumnStretch(place, int(place < self._columns))
            self._grid.setRowStretch(place, int(place < rows))

    def resizeEvent(self, event):
        """Use other columns when the shape of the room asks for them."""
        super().resizeEvent(event)
        if len(self._shown) > 1 and self._best_columns() != self._columns:
            self.show_images(self._shown, next((n for n, panel in enumerate(self._panels) if panel.is_active), 0))
