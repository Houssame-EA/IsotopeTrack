"""The drawing area of the pyqtgraph figures."""

import pyqtgraph as pg
from PySide6.QtCore import QTimer

from results.figures.base.legends import LegendRow
from results.figures.base.plot_editing import EditablePlots
from results.figures.base.scatters import ColorBar


def _plots_in(item):
    """The plots in a cell of a drawing area: one, or those for the parts of its y axis."""
    if isinstance(item, pg.PlotItem):
        return [item]
    return [plot for plot in item.items if isinstance(plot, pg.PlotItem)]


class EnhancedGraphicsLayoutWidget(EditablePlots):
    """A drawing area with plots of the same size, whatever is written next to them.

    Attributes:
        least (tuple[int, int]): Smallest width and height of the data area of
            each of several plots, in pixels. The widget gets as large as that
            needs, and scrolls in the window of the figure.
    """

    def __init__(self, *args, **kwargs):
        self._evening = True
        super().__init__(*args, **kwargs)
        self._evening = False
        self.least = (0, 0)
        self._later = QTimer(self)
        self._later.setSingleShot(True)
        self._later.timeout.connect(self.even_out)

    def resizeEvent(self, event):
        """Fit the plots and the legend above them into the new size."""
        super().resizeEvent(event)
        self.even_out()

    def even_out_soon(self):
        """Call :meth:`even_out` once Qt has finished what it does now."""
        self._later.start(0)

    def even_out(self):
        """Give all plots data areas of the same size, whatever is written next to them.

        A plot can be several ones above each other, for the parts of its y
        axis. A legend above the plots gets the room that it needs.
        """
        if self._evening or self.closed:
            return
        self._evening = True
        try:
            for item in list(self.ci.items):
                if isinstance(item, LegendRow):
                    item.fit(self.width())
            cells = {cells[0]: item for item, cells in self.ci.items.items()
                     if isinstance(item, (pg.PlotItem, pg.GraphicsLayout))}
            self._line_up(cells)
            if len(cells) > 1:
                self.ci.layout.activate()
                self.setMinimumSize(self._share_room(cells, 1), self._share_room(cells, 0))
            self.ci.setGeometry(self.range)
            self._place_color_bar()
        finally:
            self._evening = False

    def _place_color_bar(self):
        """Let a colour bar begin and end where the plots do."""
        bar = next((item for item in self.ci.items if isinstance(item, ColorBar)), None)
        views = [plot.getViewBox() for plot in self.plots()]
        if bar is not None and views:
            self.ci.layout.activate()
            rooms = [view.mapRectToScene(view.rect()) for view in views]
            bar.place(min(room.top() for room in rooms), max(room.bottom() for room in rooms))

    @staticmethod
    def _line_up(cells):
        """Give the axes in a row the same height, and those in a column the same width.

        Args:
            cells (dict): ``(row, column)`` → the plot there.
        """
        for along, side in ((0, "bottom"), (1, "left")):
            lines = {}
            for cell, item in cells.items():
                lines.setdefault(cell[along], []).extend(
                    plot.getAxis(side) for plot in _plots_in(item) if plot.getAxis(side).isVisible())
            for axes in lines.values():
                for axis in axes if len(axes) > 1 else ():
                    axis.keep_room(max(axis.needed for axis in axes))

    def _share_room(self, cells, along):
        """Set the width of the columns or the height of the rows.

        Args:
            cells (dict): ``(row, column)`` → the plot there.
            along (int): 1 for the columns, 0 for the rows.

        Returns:
            int: The smallest width or height that the drawing area needs, in pixels.
        """
        layout = self.ci.layout
        beside = {}
        for cell, item in cells.items():
            views = [plot.getViewBox() for plot in _plots_in(item)]
            sizes = [(view.size().height(), view.size().width())[along] for view in views]
            whole = (item.size().height(), item.size().width())[along]
            used = whole - (sizes[0] if along else sum(sizes))
            beside[cell[along]] = max(used, beside.get(cell[along], 0))
        left, top, right, bottom = layout.getContentsMargins()
        if along:
            bars = sum(item.minimumWidth() for item in self.ci.items if isinstance(item, ColorBar))
            around = left + right + bars + layout.horizontalSpacing() * (layout.columnCount() - 1)
            resize, now = layout.setColumnFixedWidth, layout.columnPreferredWidth
        else:
            above = sum(item.minimumHeight() for item in self.ci.items if isinstance(item, LegendRow))
            around = top + bottom + above + layout.verticalSpacing() * (layout.rowCount() - 1)
            resize, now = layout.setRowFixedHeight, layout.rowPreferredHeight
        around += sum(beside.values())
        least = self.least[1 - along]
        data = max(20.0, least, ((self.height(), self.width())[along] - around) / len(beside))
        for place, used in beside.items():
            if abs(now(place) - data - used) > 0.5:
                resize(place, data + used)
        return int(around + least * len(beside)) + 1 if least else 0
