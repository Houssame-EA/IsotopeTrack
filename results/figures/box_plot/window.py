"""The window of the Box Plot figure."""

import math
from dataclasses import replace

import numpy as np

from results.figures.base import axes, marks
from results.figures.base.legends import Entry
from results.figures.base.names import Renderer, chosen_number, isotope_name
from results.figures.base.order import SORTINGS, in_order
from results.figures.base.palette import isotope_colors
from results.figures.base.plot_window import LEAST_NAME, SAMPLES, PlotWindow
from results.figures.base.quantities import axis_label
from results.figures.base.typed_texts import (
    combined_key,
    element_key,
    sample_key,
    show_axis_labels,
    show_title,
)
from results.figures.base.values import by_mass
from results.figures.box_plot.data import (
    BY_ISOTOPE,
    BY_SAMPLE,
    SIDE_BY_SIDE,
    layout_of,
    samples_in_order,
    shown_values,
)
from results.figures.box_plot.settings import BoxPlotSettings
from results.figures.box_plot.shapes import BAR, SHAPES, Values, draw_shapes
from utils.notation import kind_of_name

TOGGLES = (
    ("show_mean", "Show Mean"),
    ("show_median", "Show Median"),
    ("show_outliers", "Show Outliers"),
    ("show_stats", "Show Statistics"),
    ("show_box", "Figure Box (frame)"),
    ("ticks_inside", "Ticks Inside"),
    ("show_det_limit", "Detection Limit Line"),
)

GROUP = 0.86
"""Part of the room of an isotope that the boxes of its samples take."""

LEAST_BOX = 9
"""Smallest width for a box of one of several samples, in pixels."""

DIGITS = {"Mass": 2, "Moles": 4}
"""Digits after the point in the statistics of a kind of data; one for the others."""


class BoxPlotWindow(PlotWindow):
    """Boxes, violins, dots or bars for the isotopes of one or several samples."""

    TITLE = "Particle Data Distribution Plot Analysis"
    MIN_SIZE = (1100, 750)
    EXPORT_NAME = "box_plot"

    def _begin(self):
        self._found, self._shown = {}, {}

    # ── The settings and the menu ──────────────────────────────────────

    def _settings_window(self, scope):
        return BoxPlotSettings(self.node.config, self.node.input_data, self, scope)

    def _layout(self):
        """How the samples are shown, or None for a single one."""
        return layout_of(self.node.config) if self._is_multi() else None

    def _fill_menu(self, menu, place):
        unavailable = {} if self._layout() != SIDE_BY_SIDE else {
            "show_stats": ("Show Statistics (only with subplots)", "Choose a display mode with subplots.")}
        self._add_toggles(menu.addMenu("Quick Toggles"), TOGGLES, unavailable)
        self._add_label_modes(menu)
        self._add_choices(menu.addMenu("Plot Shape"), "plot_shape", SHAPES.keys())
        self._add_choices(menu.addMenu("Sort Categories"), "sort_categories", SORTINGS)
        self._add_plot_export(menu, place)
        self._add_show_all(menu)

    # ── The drawing ────────────────────────────────────────────────────

    def _draw(self, config):
        found = self._found = self.node.extract_plot_data()
        if not found:
            self._show_message("No particle data available\nConnect to Sample Selector")
            return
        found = self._found = {sample: found[sample] for sample in self._in_order(found)}
        self._shown = {sample: self._shown_of(values) for sample, values in found.items()}
        draw = {None: self._draw_only_sample, SIDE_BY_SIDE: self._draw_side_by_side,
                BY_SAMPLE: self._draw_by_sample, BY_ISOTOPE: self._draw_by_isotope}
        draw[self._layout()]()
        self._show_about(found, f"{len(self._isotopes())} isotopes",
                         f"{sum(len(values) for mine in found.values() for values in mine.values()):,} values")

    def _shown_of(self, values):
        """What is shown of the values of a sample; isotopes with too few values are left out."""
        shown = {isotope: shown_values(mine, self.node.config) for isotope, mine in values.items()}
        return {isotope: mine for isotope, mine in shown.items() if mine is not None}

    def _isotopes(self):
        """The isotopes of all samples, by mass."""
        return by_mass(self.node.input_data, {isotope for values in self._found.values() for isotope in values})

    def _in_chosen_order(self, values):
        """The isotopes in the order that the user chose; ascending and descending go by the median."""
        return in_order(values, self._value("sort_categories"), lambda isotope: float(np.median(values[isotope])))

    def _names_of(self, isotopes):
        """What the isotopes are called in the figure."""
        return [isotope_name(isotope, self.node.config, Renderer.HTML) for isotope in isotopes]

    def _draw_only_sample(self):
        """Draw a box for each isotope of the only sample."""
        sample, values = next(iter(self._shown.items()))
        order = self._in_chosen_order(values)
        self._add_plot(lambda plot, top: self._draw_isotopes(plot, top, sample, order), names=self._names_of(order))
        self._need_width(LEAST_NAME * len(order))

    def _draw_by_sample(self):
        """Draw a plot for each sample, with a box for each isotope."""
        orders = {sample: self._in_chosen_order(values) for sample, values in self._shown.items()}
        self._add_plots(orders, lambda plot, top, sample: self._draw_isotopes(plot, top, sample, orders[sample]),
                        one_scale=True, below=lambda sample: self._names_of(orders[sample]))

    def _draw_isotopes(self, plot, top, sample, order):
        """Draw a box for each isotope of a sample.

        Args:
            plot (pg.PlotItem): The plot.
            top (bool): Whether it is the plot with the title and the texts.
            sample (str): The sample.
            order (list[str]): The isotopes from left to right.
        """
        colors = isotope_colors(order, self.node.input_data, self.node.config)
        boxes = [Values(place, self._value("plot_width"), self._shown[sample][isotope], colors[isotope],
                        ("element", isotope)) for place, isotope in enumerate(order)]
        several = self._is_multi()
        self._draw_boxes(plot, top, boxes, sample_key(sample) if several else combined_key(False),
                         self._shown_name(sample) if several else "", "Isotopes",
                         [(name, self._found[sample][isotope]) for name, isotope in zip(self._names_of(order), order)])

    def _draw_by_isotope(self):
        """Draw a plot for each isotope, with a box for each sample."""
        names = {sample: self._shown_name(sample) for sample in self._found}
        orders = {isotope: samples_in_order({sample: self._shown[sample].get(isotope) for sample in names},
                                            self._value("sort_categories"), names) for isotope in self._isotopes()}

        def draw(plot, top, isotope):
            boxes = [Values(place, self._value("plot_width"), self._shown[sample][isotope],
                            self._sample_color(sample), ("sample", sample))
                     for place, sample in enumerate(orders[isotope]) if isotope in self._shown[sample]]
            self._draw_boxes(plot, top, boxes, element_key(isotope), self._names_of([isotope])[0], "Samples",
                             [(names[sample], self._found[sample][isotope])
                              for sample in orders[isotope] if isotope in self._shown[sample]], len(names))

        self._add_plots(orders, draw, below=lambda isotope: [names[sample] for sample in orders[isotope]])

    def _draw_side_by_side(self):
        """Draw one plot with a group of boxes for each isotope: one box for each sample."""
        visible = [sample for sample in self._found if sample not in self.hidden[SAMPLES]]
        together = {isotope: np.concatenate(mine) for isotope in self._isotopes()
                    if (mine := [self._shown[sample][isotope] for sample in visible if isotope in self._shown[sample]])}
        order = self._in_chosen_order(together)
        room = GROUP / max(1, len(visible))
        boxes = [Values(place + (number - (len(visible) - 1) / 2) * room,
                        room * min(1.0, self._value("plot_width")), self._shown[sample][isotope],
                        self._sample_color(sample), ("sample", sample))
                 for place, isotope in enumerate(order) for number, sample in enumerate(visible)
                 if isotope in self._shown[sample]]
        self._add_plot(lambda plot, top: self._draw_boxes(plot, top, boxes, combined_key(True), "", "Isotopes",
                                                          places=len(order)), names=self._names_of(order))
        self._need_width(max(LEAST_NAME * len(order), LEAST_BOX * len(order) * (len(visible) + 1)))
        self._add_legend([Entry(self._shown_name(sample), self._sample_color(sample), sample,
                                hidden=sample in self.hidden[SAMPLES]) for sample in self._found],
                         lambda sample: self._hide_or_show(SAMPLES, sample))

    def _draw_boxes(self, plot, top, boxes, key, title, below, statistics=None, places=None):
        """Draw the boxes of a plot, with the axes and what is drawn over them.

        Args:
            plot (pg.PlotItem): The plot.
            top (bool): Whether it is the plot with the title and the texts.
            boxes (list[Values]): The boxes.
            key (str): The key of the plot, see
                :mod:`~results.figures.base.typed_texts`.
            title (str): The title of the plot.
            below (str): What stands below the names at the x axis.
            statistics (list | None): The names in the box with the statistics,
                each with its values.
            places (int | None): How many names the x axis has, when it is not
                one for each box.
        """
        config, log = self.node.config, self._value("log_y")
        everything = np.concatenate([box.values for box in boxes] or [np.empty(0)])
        if boxes and self._value("plot_shape") == BAR:
            base = math.floor(everything.min()) if log else 0.0
            boxes = [replace(box, base=base) for box in boxes]
            plot.getViewBox().setLimits(yMin=base)
        draw_shapes(plot, boxes, config)
        self._draw_band(plot, everything, log)
        kind, place = self._value("data_type_display"), axes.powers_of_ten if log else axes.as_it_is
        marks.add_limit(plot, config, place, kind)
        show_axis_labels(plot, config, key, below, axis_label(kind))
        if top:
            show_title(plot, config, key, title)
            if not boxes:
                marks.add_note(plot, "No valid data", config)
            elif self._value("show_stats") and statistics:
                marks.add_text_box(plot, self._statistics(statistics), config)
        plot.setXRange(-0.6, max(places or len(boxes), 1) - 0.4, padding=0)
        axes.set_range(plot, config, "y", place)
        axes.finish(plot, config, log_y=log)

    def _draw_band(self, plot, values, log):
        """Shade the region that the user chose; the statistics are those of the values as they stand on the axis."""
        kind, config = self._value("shade_type"), self.node.config
        if kind == marks.TYPED:
            marks.add_band(plot, values, config, log, across=True)
        elif ends := marks.band_ends(values, kind):
            marks.shade(plot, ends, config, across=True)

    def _statistics(self, groups):
        """The lines of the box with the statistics: one for each name."""
        kind = self._value("data_type_display")
        digits = next((digits for word, digits in DIGITS.items() if word in kind), 1)
        lines = []
        for name, values in groups:
            mean, spread, low, median, high = (
                chosen_number(value, kind_of_name(kind), f"{value:.{digits}f}", Renderer.HTML)
                for value in (np.mean(values), np.std(values), *np.percentile(values, [25, 50, 75])))
            lines.append(f"{name}: {len(values)} particles, mean {mean} ± {spread}, median {median} "
                         f"(Q1 {low}, Q3 {high})")
        return lines
