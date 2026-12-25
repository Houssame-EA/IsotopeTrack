"""The Count view: the mean signal of each isotope of the open sample, as bars."""
from __future__ import annotations

import weakref

import pyqtgraph as pg
from PySide6.QtGui import QFont

from app.results import mean_counts
from tools.theme import theme
from widget.colors import element_colors
from widget.custom_plot_widget import MzBarPlotWidget

NO_DATA = "No data — load a sample and select elements first"
BAR_WIDTH = 0.65
CAP = 0.12
"""Half the width of the line on top of an error bar."""


class CountPlot(MzBarPlotWidget):
    """One bar per isotope, with the standard deviation on top of it."""

    def __init__(self, window):
        """Build the plot, still empty.

        Args:
            window (MainWindow): Window that the plot is part of; held weakly.
        """
        super().__init__()
        self._window = weakref.ref(window)

    def refresh(self):
        """Show the open sample. A bar keeps the colour that the user gave it."""
        window = self._window()
        colors = {bar["label"]: bar["color"] for bar in self._bar_meta}
        self.clear()
        self.setBackground(theme.palette.plot_bg)
        if not window.current_sample or not window.data or not window.selected_isotopes:
            self._show_no_data()
            return
        counts = mean_counts(window, window.current_sample)
        self.set_bar_meta([
            self._add_bar(place, isotope, mean, spread,
                          colors.get(isotope.name, element_colors[place % len(element_colors)][0]))
            for place, (isotope, mean, spread) in enumerate(counts)])
        if counts:
            self._label([isotope.superscript for isotope, _, _ in counts])
            self.enableAutoRange()

    def _show_no_data(self):
        text = pg.TextItem(NO_DATA, color=theme.palette.text_secondary, anchor=(0.5, 0.5))
        self.addItem(text)
        text.setPos(0, 0)
        self.setXRange(-1, 1, padding=0.5)
        self.setYRange(-1, 1, padding=0.5)
        self.set_bar_meta([])

    def _add_bar(self, place, isotope, mean, spread, color):
        """Draw the bar of an isotope.

        Returns:
            dict: What the plot needs to let the user change the bar.
        """
        line = theme.palette.plot_fg
        bar = pg.BarGraphItem(x=[place], height=[mean], width=BAR_WIDTH, brush=pg.mkBrush(color),
                              pen=pg.mkPen(line, width=0.6))
        self.addItem(bar)
        top = mean + spread
        for x, y in (([place - CAP, place + CAP], [top, top]), ([place, place], [mean, top])):
            self.plot(x, y, pen=pg.mkPen(line, width=1.2))
        return {"x": float(place), "height": float(mean), "label": isotope.name, "color": color,
                "bar_item": bar}

    def _label(self, names):
        """Write the isotopes under their bars, and label the axes."""
        line = theme.palette.plot_fg
        font = QFont("Times New Roman", 11)
        font.setBold(True)
        self.getAxis("bottom").setTicks([list(enumerate(names))])
        self.getAxis("left").enableAutoSIPrefix(False)
        for name in ("bottom", "left"):
            axis = self.getAxis(name)
            axis.setStyle(tickFont=font, tickTextOffset=8, tickLength=8)
            axis.setTextPen(line)
            axis.setPen(line)
        self.setLabel("left", "Mean Signal", units="counts", color=line,
                      font="bold 16pt Times New Roman")
        self.setLabel("bottom", "Isotope", color=line, font="bold 16pt Times New Roman")
