"""The Count view: the mean signal of each isotope of the open sample, as bars."""
from __future__ import annotations

import weakref

import pyqtgraph as pg

from app.results import mean_counts
from tools.theme import theme
from widget.color_picker import pick_color_hex
from widget.colors import element_colors
from widget.custom_plot_widget import CustomPlotItem
from widget.plot_look import Dressed
from widget.plot_settings import open_plot_settings
from widget.plot_tools import add_view_all_button, part_at, place_view_all_button

NO_DATA = "No data — load a sample and select elements first"
BAR_WIDTH = 0.65
CAP = 0.12
"""Half the width of the line on top of an error bar."""


class CountPlot(Dressed, pg.PlotWidget):
    """One bar per isotope, with the standard deviation on top of it."""

    look_kind = "time"
    title_kind = "counts"
    usual = {"size": 16}
    tick_share = 11 / 16
    ticks_away = 8
    axis_names = {"left": ("Mean Signal", "counts"), "bottom": ("Isotope", None)}

    def __init__(self, window):
        """Build the plot, still empty.

        Args:
            window (MainWindow): Window that the plot is part of; held weakly.
        """
        plot = CustomPlotItem()
        super().__init__(plotItem=plot)
        plot.plot_widget = self
        self._window = weakref.ref(window)
        self._bar_meta = []
        self.getAxis("left").enableAutoSIPrefix(False)
        self._begin_look()
        self.wear_look()
        self._view_all_btn = add_view_all_button(self, lambda: self.getPlotItem().getViewBox().autoRange())

    def resizeEvent(self, event):
        """Keep the View All button in the corner."""
        super().resizeEvent(event)
        place_view_all_button(self, getattr(self, "_view_all_btn", None))

    def names_now(self):
        """The open sample, for a title that changes with it."""
        return {"sample": self._window().current_sample}

    def set_bar_meta(self, meta):
        """Keep where the bars are and which isotopes they show."""
        self._bar_meta = list(meta)

    def open_plot_settings(self):
        """Let the user change how the plot looks."""
        open_plot_settings(self)

    def mouseDoubleClickEvent(self, event):
        """Let the user change the colour of a bar, or what else is under the mouse."""
        event.accept()
        place = self.mapToScene(event.position().toPoint())
        view = self.getPlotItem().getViewBox()
        if not view.sceneBoundingRect().contains(place):
            open_plot_settings(self, part_at(self, place))
            return
        across = view.mapSceneToView(place).x()
        bar = next((bar for bar in self._bar_meta if abs(across - bar["x"]) <= BAR_WIDTH / 2), None)
        if bar is None:
            open_plot_settings(self, "background")
            return
        color = pick_color_hex(bar["color"], self, f"Color of {bar['label']}")
        if color:
            self.change_look({**self.changes, "bars": {**self.look["bars"], bar["label"]: color}}, keep=True)

    def wear_look(self):
        """Look as the user wants, also the bars and their error bars."""
        super().wear_look()
        own, line = self.look["bars"], self.text_style().color
        for place, bar in enumerate(self._bar_meta):
            bar["color"] = own.get(bar["label"], element_colors[place % len(element_colors)][0])
            bar["bar_item"].setOpts(brush=pg.mkBrush(bar["color"]), pen=pg.mkPen(line, width=0.6))
            for part in bar["spread"]:
                part.setPen(pg.mkPen(line, width=1.2))

    def refresh(self):
        """Show the open sample."""
        window = self._window()
        self.clear()
        if not window.current_sample or not window.data or not window.selected_isotopes:
            self._show_no_data()
            return
        counts = mean_counts(window, window.current_sample)
        self.set_bar_meta([self._add_bar(place, isotope, mean, spread)
                           for place, (isotope, mean, spread) in enumerate(counts)])
        if counts:
            self.getAxis("bottom").setTicks([[(place, isotope.superscript)
                                              for place, (isotope, _, _) in enumerate(counts)]])
            self.enableAutoRange()
        self.wear_look()

    def _show_no_data(self):
        text = pg.TextItem(NO_DATA, color=theme.palette.text_secondary, anchor=(0.5, 0.5))
        self.addItem(text)
        text.setPos(0, 0)
        self.setXRange(-1, 1, padding=0.5)
        self.setYRange(-1, 1, padding=0.5)
        self.set_bar_meta([])

    def _add_bar(self, place, isotope, mean, spread):
        """Draw the bar of an isotope, still without its colour.

        Returns:
            dict: What the plot needs to colour the bar, and to let the user do it.
        """
        bar = pg.BarGraphItem(x=[place], height=[mean], width=BAR_WIDTH)
        self.addItem(bar)
        top = mean + spread
        lines = [self.plot(x, y) for x, y in (([place - CAP, place + CAP], [top, top]),
                                              ([place, place], [mean, top]))]
        return {"x": float(place), "height": float(mean), "label": isotope.name, "bar_item": bar,
                "spread": lines}
