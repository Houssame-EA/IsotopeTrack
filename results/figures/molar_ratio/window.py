"""The window of the Molar Ratio figure."""

import numpy as np
import pyqtgraph as pg
from PySide6.QtGui import QColor

from results.figures.base import axes, marks
from results.figures.base.bins import shared_edges
from results.figures.base.histograms import add_bars, add_curve
from results.figures.base.layouts import ONE_ROW, OVERLAID, layout_of
from results.figures.base.legends import Entry
from results.figures.base.names import Renderer, isotope_name
from results.figures.base.per_ml import per_ml_active, per_ml_factor
from results.figures.base.particles import about_removed
from results.figures.base.plot_window import SAMPLES, PlotWindow
from results.figures.base.typed_texts import (
    combined_key,
    sample_key,
    show_axis_labels,
    show_title,
)
from results.figures.molar_ratio.settings import MolarRatioSettings

TOGGLES = (
    ("show_curve", "Density Curve"),
    ("show_values", "Values on Bars"),
    ("show_stats", "Statistics Box"),
    ("show_ref_line", "Reference Line"),
    ("show_median_line", "Median Line"),
    ("show_mean_line", "Mean Line"),
    ("show_mode_marker", "Mode Marker"),
    ("show_box", "Figure Box (frame)"),
    ("ticks_inside", "Ticks Inside"),
)

ONLY_SAMPLE = "single_sample"
"""The name under which the colour of the only sample is kept."""


class MolarRatioWindow(PlotWindow):
    """A histogram of the ratios of every sample, in one plot or in one for each."""

    TITLE = "Particle Data Molar Ratio Analysis"
    MIN_SIZE = (1100, 750)
    EXPORT_NAME = "molar_ratio_plot"

    def _settings_window(self, scope):
        return MolarRatioSettings(self.node.config, self.node.input_data, self, scope)

    def _fill_menu(self, menu, place):
        self._add_toggles(menu.addMenu("Quick Toggles"), TOGGLES)
        self._add_label_modes(menu)
        self._add_plot_export(menu, place)
        self._add_show_all(menu)

    def _draw(self, config):
        ratios = self.node.extract_plot_data()
        if not ratios:
            self._show_message(self._why_empty())
            return
        names, layout = self._in_order(ratios), layout_of(config)
        together = layout == OVERLAID or not self._is_multi()
        shown = [name for name in names if not (together and name in self.hidden[SAMPLES])]
        log = self._value("log_x")
        edges = shared_edges([np.log10(ratios[name]) if log else ratios[name] for name in shown],
                             self._value("bin_width"), log, self._value("bin_mode") == "geometric")
        if together:
            self._add_plot(lambda plot, top: self._draw_plot(
                plot, top, {name: ratios[name] for name in shown}, edges, names))
        else:
            self._add_plots(names, lambda plot, top, name: self._draw_plot(plot, top, {name: ratios[name]}, edges),
                            one_row=layout == ONE_ROW)
        self._show_about(ratios, f"Ratio {self._pair(' / ')}", f"{sum(map(len, ratios.values())):,} particles")

    def _why_empty(self):
        """What the user has to do to see something."""
        above, below = self._value("numerator_element"), self._value("denominator_element")
        if not self.node.input_data or not above or not below:
            return "No molar ratio data available\nSelect two elements and connect data"
        if above == below:
            return "Choose different numerator and denominator elements."
        return (about_removed(self.node.input_data, (above, below))
                or "No valid ratios after skipping zero or invalid values.")

    def _pair(self, between):
        """The two isotopes as the user wants them written."""
        return between.join(isotope_name(self._value(key), self.node.config, Renderer.HTML)
                            for key in ("numerator_element", "denominator_element"))

    def _draw_plot(self, plot, top, ratios, edges, names=()):
        """Draw the histogram of one or more samples.

        Args:
            plot (pg.PlotItem): The plot.
            top (bool): Whether it is the plot with the legend and the texts.
            ratios (dict): Name of a sample → its ratios.
            edges (numpy.ndarray | None): The edges of the bins.
            names (Iterable[str]): The samples in the legend, when the plot is
                for all of them.
        """
        config, log = self.node.config, self._value("log_x")
        per_ml = per_ml_active(config, self.node.input_data)
        for name, values in ratios.items():
            places = np.log10(values) if log else values
            factor = per_ml_factor(self.node.input_data, name) if per_ml else 1.0
            key, color = self._color_of(name)
            add_bars(plot, places, edges, config, color, ("sample", key), factor=factor, border=self._border(color))
            if self._value("show_curve"):
                add_curve(plot, places, edges, config, factor, points=200,
                          color=QColor(color).darker(160) if len(ratios) > 1 else None)
        if ratios:
            everything = np.concatenate(list(ratios.values()))
            marks.add_band(plot, everything, config, log)
            marks.add_statistics(plot, everything, config, log, edges)
        self._draw_reference(plot, config, log)
        if top and self._value("show_stats"):
            marks.add_text_box(plot, self._statistics(ratios), config)
        if top and names and self._is_multi():
            self._add_legend_at(plot, [Entry(self._shown_name(name), self._color_of(name)[1], name,
                                             hidden=name in self.hidden[SAMPLES]) for name in names],
                                lambda name: self._hide_or_show(SAMPLES, name))
        self._draw_axes(plot, top, None if names else next(iter(ratios)), log, per_ml)

    def _color_of(self, name):
        """The name under which the colour of a sample is kept, and the colour."""
        if self._is_multi():
            return name, self._sample_color(name)
        return ONLY_SAMPLE, self._value("sample_colors").get(ONLY_SAMPLE, "#663399")

    def _border(self, color):
        """The line around the bars."""
        if self._value("bin_borders"):
            return pg.mkPen(self._value("font_color"), width=1)
        return pg.mkPen(color, width=0)

    def _draw_reference(self, plot, config, log):
        """Draw the line at a ratio that the user typed."""
        value = float(self._value("ref_line_value"))
        if self._value("show_ref_line") and value > 0:
            text = self._value("ref_line_label").strip() or f"{self._pair(':')} = {value:g}"
            marks.add_line(plot, marks.on_axis(value, log), text, config, marks.pen_of(config, "ref_line"), 0.55)

    def _statistics(self, ratios):
        """The lines of the box with the statistics: of one sample, or one for each of several."""
        lines = [f"<b>Ratio {self._pair('/')}</b>"]
        for name, values in ratios.items():
            mean = f"{np.mean(values):.3f} ± {np.std(values):.3f}"
            if len(ratios) > 1:
                lines.append(f"{self._shown_name(name)}: {len(values)} particles, mean {mean}, "
                             f"median {np.median(values):.3f}")
                continue
            low, high = np.percentile(values, [25, 75])
            lines += [f"Particles: {len(values)}", f"Mean: {mean}", f"Median: {np.median(values):.3f}",
                      f"Q1: {low:.3f}, Q3: {high:.3f}"]
        return lines

    def _draw_axes(self, plot, top, name, log, per_ml):
        """Name the axes, and the sample when the plot is for one of several."""
        config, log_y = self.node.config, self._value("log_y")
        alone = name is not None and self._is_multi()
        key = sample_key(name) if alone else combined_key(self._is_multi())
        show_axis_labels(plot, config, key, self._pair("/"), "Particles/mL" if per_ml else "Number of Particles")
        if top:
            show_title(plot, config, key, self._shown_name(name) if alone else "")
        axes.set_range(plot, config, "x", axes.powers_of_ten if log else axes.as_it_is)
        axes.set_range(plot, config, "y", axes.numbers_of_particles if log_y else axes.as_it_is)
        axes.finish(plot, config, log, log_y, powers=per_ml)
