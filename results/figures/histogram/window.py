"""The window of the Histogram figure."""

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd
import pyqtgraph as pg
from PySide6.QtCore import Qt

from results.canvas.node import deep_copy_config
from results.figures.base import axes, marks
from results.figures.base.bins import shared_edges
from results.figures.base.grounds import ink_on
from results.figures.base.histograms import add_bars, add_curve
from results.figures.base.layouts import ONE_ROW, OVERLAID, layout_of
from results.figures.base.legends import LINE, Entry
from results.figures.base.names import Renderer, chosen_number, isotope_name
from results.figures.base.palette import isotope_colors
from results.figures.base.particles import by_sample
from results.figures.base.per_ml import per_ml_active, per_ml_factor
from results.figures.base.plot_window import ISOTOPES, SAMPLES, PlotWindow
from results.figures.base.quantities import axis_label
from results.figures.base.typed_texts import (
    combined_key,
    element_key,
    sample_key,
    show_axis_labels,
    show_title,
)
from results.figures.base.values import by_mass
from results.figures.histogram import limits
from results.figures.histogram.data import GEOMETRIC_WIDTH, groups_of
from results.figures.histogram.node import HistogramPlotNode
from results.figures.histogram.settings import HistogramSettings
from utils.notation import kind_of_name
from utils.unit import units
from widget.windows import delete_on_close

TOGGLES = (
    ("show_curve", "Density Curve"),
    ("show_stats", "Statistics"),
    ("show_values", "Values on Bars"),
    ("show_box", "Figure Box (frame)"),
    ("ticks_inside", "Ticks Inside"),
    "Stat Lines",
    ("show_median_line", "Median Line"),
    ("show_mean_line", "Mean Line"),
    ("show_mode_marker", "Mode Marker"),
    ("auto_det_limits", "Detection Limits"),
)

ALL_SAMPLES = "#4B5563"
"""Colour of the detection limits of a plot with several samples."""

MOST_LABELS = 4
"""Most detection limits that have a text in a plot that stands next to others."""

DIGITS = {"Mass": 2, "Moles": 4, "Diameter": 1}
"""Digits after the point in the statistics of a kind of data."""


@dataclass(frozen=True)
class Series:
    """Values whose bars have one colour: those of an isotope in a sample, or all those of a sample.

    Attributes:
        key (str): The isotope or the sample.
        name (str): What it is called in the figure, as HTML.
        color (str): Its colour.
        values (numpy.ndarray): The values.
        factor (float): What one particle counts for.
        hidden (bool): Whether the user has hidden it with a click on the legend.
    """

    key: str
    name: str
    color: str
    values: np.ndarray
    factor: float = 1.0
    hidden: bool = False


class HistogramWindow(PlotWindow):
    """A histogram of each isotope, or of each sample in one plot for all of them."""

    TITLE = "Particle Data Histogram Analysis"
    EXPORT_NAME = "histogram"

    def _begin(self):
        self._found, self._limits = {}, {}

    # ── The settings and the menu ──────────────────────────────────────

    def _settings_window(self, scope):
        config = {**self.node.config, "show_median_line": self._value("show_median_line")}
        return HistogramSettings(config, self.node.input_data, self, scope)

    def _value(self, key):
        """A setting; a histogram of one isotope alone has a line at its median unless the user turns it off."""
        value = super()._value(key)
        return value or (super()._value("show_median") and self._one_series()) if key == "show_median_line" else value

    def _set(self, key, value):
        if key == "show_median_line":
            self.node.config["show_median"] = value
        super()._set(key, value)

    def _one_series(self):
        """Whether every plot shows one isotope."""
        return not self._together() and all(len(values) == 1 for values in self._found.values())

    def _together(self):
        """Whether one plot shows all samples."""
        return self._is_multi() and layout_of(self.node.config) == OVERLAID

    def _fill_menu(self, menu, place):
        unavailable = {} if self._one_series() else {
            "show_curve": ("Density Curve (requires single series per panel)",
                           "Density curve requires a single series per panel")}
        self._add_toggles(menu.addMenu("Quick Toggles"), TOGGLES, unavailable)
        self._add_label_modes(menu)
        self._add_plot_action(menu, *self._shown_at(place))
        self._add_show_all(menu)

    def _add_plot_action(self, menu, plot, sample):
        """Add what the plot that was clicked offers: a window with a histogram for each isotope of its sample."""
        if len(self._found.get(sample, ())) > 1:
            menu.addAction("Decompose by isotope...").triggered.connect(lambda *_: self._decompose(sample))
        else:
            self._disable(menu.addAction("Decompose by isotope... (unavailable)"),
                          "Right-click the histogram of a sample with at least two isotopes.")

    def _decompose(self, sample):
        """Show a histogram for each isotope of a sample in a window with settings of its own."""
        node = HistogramPlotNode(self.parent_window)
        node.config = deep_copy_config(self.node.config)
        node.input_data = sample_alone(self.node.input_data, sample)
        window = DecompositionWindow(node, self)
        delete_on_close(window)
        window.show()

    # ── The drawing ────────────────────────────────────────────────────

    def _draw(self, config):
        found = self._found = self.node.extract_plot_data()
        if not found:
            self._show_message("No particle data available\nConnect to Sample Selector\nand run particle detection")
            return
        self._limits = self.node.extract_limits()
        if self._together():
            self._add_plot(lambda plot, top: self._draw_samples(plot, top, found))
        elif self._is_multi():
            self._add_plots(found, lambda plot, top, name: self._draw_sample(plot, top, name, found[name]),
                            one_row=layout_of(config) == ONE_ROW)
            self._add_isotope_legend(found)
        else:
            name = next(iter(found))
            self._add_plot(lambda plot, top: self._draw_sample(plot, top, name, found[name]), name)
        self._write_info(found)

    def _add_isotope_legend(self, found):
        """Add one legend for the plots of all samples."""
        names = by_mass(self.node.input_data, {name for values in found.values() for name in values})
        entries = [Entry(one.name, one.color, one.key, hidden=one.hidden)
                   for one in self._isotope_series(next(iter(found)), dict.fromkeys(names, ()))]
        if any(len(limits) > MOST_LABELS for limits in self._limits.values()):
            ink = ink_on(self.node.config, ALL_SAMPLES).name()
            entries.append(Entry("Detection limit", ink, shape=LINE, style="dash"))
        self._add_legend(entries, lambda name: self._hide_or_show(ISOTOPES, name))

    def _write_info(self, found):
        """Write how many values the figure shows."""
        groups = dict.fromkeys(groups_of(self.node.config).values())
        self._show_about(found, f"{len(set().union(*found.values()))} isotopes",
                         f"{sum(len(values) for mine in found.values() for values in mine.values()):,} values",
                         f"Groups: {', '.join(groups)}" if groups else "")

    def _per_ml(self):
        """Whether the bars show particles per mL."""
        return per_ml_active(self.node.config, self.node.input_data)

    def _factor(self, sample):
        """What one particle of a sample counts for."""
        return per_ml_factor(self.node.input_data, sample) if self._per_ml() else 1.0

    def _isotope_series(self, sample, values):
        """The values of each isotope of a sample.

        Args:
            sample (str): The sample.
            values (dict): Isotope → its values.

        Returns:
            list[Series]: One for each isotope.
        """
        config = self.node.config
        colors = {**isotope_colors(values, self.node.input_data, config),
                  **{group["name"]: group["color"] for group in self._value("element_groups")
                     if group.get("color") and group["name"] not in self._value("element_colors")}}
        return [Series(name, isotope_name(name, config, Renderer.HTML), colors[name], mine, self._factor(sample),
                       name in self.hidden[ISOTOPES]) for name, mine in values.items()]

    def _draw_sample(self, plot, top, sample, values):
        """Draw a histogram of each isotope of a sample."""
        several = self._is_multi()
        series = self._isotope_series(sample, values)
        self._draw_series(plot, top, series, ISOTOPES, self._limits.get(sample, {}),
                          sample_key(sample) if several else combined_key(False),
                          self._shown_name(sample) if several else "")

    def _draw_samples(self, plot, top, found):
        """Draw a histogram of each sample, with the values of all its isotopes."""
        hidden = self.hidden[ISOTOPES]
        series = [Series(sample, self._shown_name(sample), self._sample_color(sample),
                         np.concatenate([mine for name, mine in values.items() if name not in hidden] or [np.empty(0)]),
                         self._factor(sample), sample in self.hidden[SAMPLES]) for sample, values in found.items()]
        shown = {name for sample, values in found.items() if sample not in self.hidden[SAMPLES] for name in values}
        highest = limits.highest_limits(self._limits)
        self._draw_series(plot, top, series, SAMPLES,
                          {name: highest[name] for name in shown - hidden if name in highest}, combined_key(True))

    def _draw_series(self, plot, top, series, kind, limits_shown, key, title=""):
        """Draw the histograms of a plot.

        Args:
            plot (pg.PlotItem): The plot.
            top (bool): Whether it is the plot with the legend and the texts.
            series (list[Series]): What has bars of its own.
            kind (str): What the series are, ``ISOTOPES`` or ``SAMPLES``.
            limits_shown (dict): Isotope → its detection limit.
            key (str): The key of the plot, see
                :mod:`~results.figures.base.typed_texts`.
            title (str): The title of the plot.
        """
        config, log = self.node.config, self._value("log_x")
        shown = [replace(one, values=np.log10(one.values) if log else one.values)
                 for one in series if not one.hidden and len(one.values)]
        edges = self._edges([one.values for one in shown], log)
        for one in shown:
            add_bars(plot, one.values, edges, config, one.color,
                     ("sample" if kind == SAMPLES else "element", one.key), factor=one.factor, gap=0.05)
        if shown:
            self._draw_marks(plot, top, shown, edges, log)
        drawn = self._draw_limits(plot, limits_shown, {one.key: one for one in series}, log)
        self._draw_axes(plot, top, [one.values for one in series if not one.hidden], drawn, key, title)
        if top and not title and (len(series) > 1 or kind == SAMPLES):
            self._add_legend_at(plot, [Entry(one.name, one.color, one.key, hidden=one.hidden) for one in series],
                                lambda name: self._hide_or_show(kind, name))
        if top and not shown:
            marks.add_note(plot, f"No visible {kind}", config)
        if top and self._value("show_stats"):
            marks.add_text_box(plot, self._statistics([one for one in series if not one.hidden]), config)

    def _edges(self, values, log):
        """The edges of the bins, which are the same for all series of a plot."""
        if self._value("bin_mode") == "geometric":
            return shared_edges(values, GEOMETRIC_WIDTH, log, geometric=True)
        width = units.setting_for(self._value("bin_width"), self._value("data_type_display"))
        return shared_edges(values, width, log, geometric=False)

    def _draw_marks(self, plot, top, shown, edges, log):
        """Draw the curve, and the statistics of all values together."""
        config = self.node.config
        everything = np.concatenate([one.values for one in shown])
        if len(shown) == 1 and self._value("show_curve") and self._one_series():
            problem = add_curve(plot, everything, edges, config, shown[0].factor)
            if problem and top:
                marks.add_note(plot, f"No density curve: {problem}", config)
        real = 10.0 ** everything if log else everything
        marks.add_band(plot, real, config, log)
        marks.add_statistics(plot, real, {**config, "show_median_line": self._value("show_median_line")}, log,
                             np.histogram_bin_edges(everything, 50), self._value("data_type_display"))

    def _draw_limits(self, plot, found, series, log):
        """Draw a line at the detection limit of each isotope, from the lowest.

        Args:
            plot (pg.PlotItem): The plot.
            found (dict): Isotope → its limit.
            series (dict): Isotope → its series, for the colour and for whether
                it is hidden. An isotope without one gets the colour for all samples.
            log (bool): Whether the x axis is logarithmic.

        Returns:
            list[float]: The limits that are shown.
        """
        config, unit = self.node.config, limits.unit_of(self._value("data_type_display"))
        together, drawn = self._together(), []
        with_text = together or not self._is_multi() or len(found) <= MOST_LABELS
        step = min(0.07, 0.72 / max(len(found), 1))
        for isotope, limit in sorted(found.items(), key=lambda item: item[1]):
            one = series.get(isotope)
            if not together and (one is None or one.hidden):
                continue
            name = isotope_name(isotope, config, Renderer.HTML)
            ink = ink_on(self.node.config, ALL_SAMPLES) if together else one.color
            pen = pg.mkPen(ink, width=2, style=Qt.PenStyle.DashLine)
            number = chosen_number(limit, kind_of_name(self._value("data_type_display")), f"{limit:.3g}", Renderer.HTML)
            text = f"DL {name} · {number} {unit}" if with_text else ""
            line = marks.add_line(plot, marks.on_axis(limit, log), text, config, pen, 0.76 - step * len(drawn))
            line.setZValue(50 - len(drawn))
            drawn.append(limit)
        return drawn

    def _draw_axes(self, plot, top, values, drawn, key, title):
        """Name the axes and set how far they go."""
        config, log, per_ml = self.node.config, self._value("log_x"), self._per_ml()
        kind = self._value("data_type_display")
        show_axis_labels(plot, config, key, axis_label(kind), "Particles/mL" if per_ml else "Number of Particles")
        if top:
            show_title(plot, config, key, title)
        if self._value("auto_x"):
            ends = limits.x_range(np.concatenate(values or [np.empty(0)]), drawn, log)
            if ends:
                plot.setXRange(*(marks.on_axis(end, log) for end in ends), padding=0)
        else:
            typed = {**config, **{end: units.setting_for(self._value(end), kind) for end in ("x_min", "x_max")}}
            axes.set_range(plot, typed, "x", axes.powers_of_ten if log else axes.as_it_is)
        log_y = self._value("log_y")
        axes.set_range(plot, config, "y", axes.numbers_of_particles if log_y else axes.as_it_is)
        axes.finish(plot, config, log, log_y, powers=per_ml)

    def _statistics(self, series):
        """The lines of the box with the statistics: one for each series."""
        kind = self._value("data_type_display")
        digits = next((digits for word, digits in DIGITS.items() if word in kind), 1)
        unit = "" if kind == "Counts" else f" {limits.unit_of(kind)}"
        names = {**self.node.config.get("element_name_mappings", {}), **self._value("sample_name_mappings")}

        def write(value):
            """A value as it stands in the box."""
            return chosen_number(value, kind_of_name(kind), f"{value:.{digits}f}", Renderer.HTML)

        return [f"{names.get(one.key, one.key)}: n={len(one.values)}, μ={write(np.mean(one.values))}{unit}, "
                f"med={write(np.median(one.values))}{unit}" for one in series if len(one.values)]

    # ── The export ─────────────────────────────────────────────────────

    def _export_table(self):
        """A row for every value."""
        config, kind = self.node.config, self._value("data_type_display")
        rows = []
        for sample, values in self._found.items():
            for name, mine in values.items():
                rows.append(pd.DataFrame({
                    **({"Sample": self._shown_name(sample)} if self._is_multi() else {}), "Element/Group": name,
                    "Display Name": (config.get("element_name_mappings") or {}).get(name) or name, kind: mine}))
        return pd.concat(rows, ignore_index=True) if rows else None



class DecompositionWindow(HistogramWindow):
    """A histogram for each isotope of one sample, with settings of its own."""

    EXPORT_NAME = "histogram_decomposition"

    def _begin(self):
        super()._begin()
        self.setWindowTitle(f"Histogram decomposition \u2014 {self._shown_name(self.node.input_data['sample_name'])}")

    def _one_series(self):
        return True

    def _add_plot_action(self, menu, plot, isotope):
        """Add the export of the plot that was clicked."""
        self._add_subplot_export(menu, isotope and (lambda: self._export_plot(plot, f"histogram_{isotope}")),
                                 "Right-click a subplot panel to export only that panel.")

    def _draw(self, config):
        found = self._found = self.node.extract_plot_data()
        if not found:
            self._show_message("No plottable isotope data available")
            return
        (sample, values), = found.items()
        self._limits = self.node.extract_limits()
        series = {one.key: one for one in self._isotope_series(sample, values)}
        self._add_plots(series, lambda plot, top, isotope: self._draw_series(
            plot, top, [series[isotope]], ISOTOPES, self._limits.get(sample, {}), element_key(isotope),
            series[isotope].name))
        self._write_info(found)


def sample_alone(input_data, sample):
    """The particles of one sample, as a node gives them that has one sample.

    Args:
        input_data (dict): The particles of one or several samples.
        sample (str): The sample.
    """
    return {**input_data, "type": "sample_data", "sample_name": sample, "particle_data": by_sample(input_data)[sample]}
