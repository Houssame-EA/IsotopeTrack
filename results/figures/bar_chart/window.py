"""The window of the Element Bar Chart figure."""

import numpy as np
import pandas as pd

from results.figures.bar_chart.data import (
    BY_SAMPLE,
    GROUPED,
    STACKED,
    layout_of,
)
from results.figures.bar_chart.settings import BarChartSettings
from results.figures.base import axes, marks
from results.figures.base.bars import BarNumbers, add_bars, number_text
from results.figures.base.histograms import on_count_axis
from results.figures.base.layouts import ONE_ROW, SUBPLOTS
from results.figures.base.legends import Entry
from results.figures.base.names import Renderer, isotope_name
from results.figures.base.order import SORTINGS, in_order
from results.figures.base.palette import isotope_colors
from results.figures.base.particles import by_sample
from results.figures.base.per_ml import per_ml_active, per_ml_factor
from results.figures.base.plot_window import (
    ISOTOPES,
    LEAST_NAME,
    SAMPLES,
    PlotWindow,
)
from results.figures.base.typed_texts import (
    combined_key,
    sample_key,
    show_axis_labels,
    show_title,
)
from results.figures.base.values import by_mass

TOGGLES = (
    ("show_values", "Show Values on Bars"),
    ("show_box", "Figure Box (frame)"),
    ("ticks_inside", "Ticks Inside"),
    ("show_det_limit", "Detection Limit Line"),
)

ALONE, TOGETHER = 0.7, 0.8
"""Width of a bar that stands alone at its name, and of all bars that stand there together."""

LEAST_BAR = 9
"""Smallest width of one of several bars, in pixels."""

KEYS = {GROUPED: "grouped", STACKED: "stacked", BY_SAMPLE: "by_sample"}
"""How the title of a plot with all samples is kept in the project files."""


class BarChartWindow(PlotWindow):
    """Bars with the number of particles for each isotope and sample."""

    TITLE = "Element Particle Count Bar Chart"
    EXPORT_NAME = "bar_chart"

    def _begin(self):
        self._found = {}

    # ── The settings and the menu ──────────────────────────────────────

    def _settings_window(self, scope):
        return BarChartSettings(self.node.config, self.node.input_data, self, scope)

    def _background(self):
        """The colour behind the plots; projects of version 1.15 keep it with the font."""
        older = self.node.config.get("plot_format_settings") or {}
        return self.node.config.get("bg_color") or older.get("bg_color") or super()._background()

    def _fill_menu(self, menu, place):
        self._add_toggles(menu.addMenu("Quick Toggles"), TOGGLES)
        self._add_label_modes(menu)
        self._add_choices(menu.addMenu("Sort Bars"), "sort_bars", SORTINGS)
        self._add_plot_export(menu, place)
        self._add_show_all(menu)

    # ── The drawing ────────────────────────────────────────────────────

    def _draw(self, config):
        found = self.node.extract_plot_data()
        if not found:
            self._show_message("No particle data available\nConnect to Sample Selector\nand run particle detection")
            return
        self._found = {sample: found[sample] for sample in self._in_order(found)}
        layout = layout_of(config) if self._is_multi() else None
        if layout in (SUBPLOTS, ONE_ROW):
            self._draw_subplots(layout == ONE_ROW)
        else:
            {None: self._draw_only_sample, GROUPED: self._draw_grouped, STACKED: self._draw_stacked,
             BY_SAMPLE: self._draw_by_sample}[layout]()
        self._write_info()

    def _write_info(self):
        """Write what the figure shows, and what it leaves out."""
        everything = {isotope for numbers in self._found.values() for isotope in numbers}
        together = self._is_multi() and layout_of(self.node.config) in KEYS
        shown = set(self._isotopes_together()) if together else {
            isotope for sample in self._found for isotope in self._isotopes_of(sample)}
        few = len(everything - shown)
        particles = sum(len(mine) for mine in by_sample(self.node.input_data).values())
        self._show_about(self._found, f"{len(shown)} isotopes", f"{particles:,} particles",
                         f"{few} isotopes left out: fewer than {self._value('min_particle_count')} particles" if few else "")

    def _isotopes_of(self, sample):
        """The isotopes of a sample that are shown, in the order that the user chose."""
        numbers = {isotope: number for isotope, number in self._found[sample].items()
                   if number >= self._value("min_particle_count")}
        return in_order(by_mass(self.node.input_data, numbers), self._value("sort_bars"), numbers.get)

    def _isotopes_together(self):
        """The isotopes of a plot with all samples, in the order that the user chose."""
        totals = {}
        for numbers in self._found.values():
            for isotope, number in numbers.items():
                totals[isotope] = totals.get(isotope, 0) + number
        totals = {isotope: total for isotope, total in totals.items() if total >= self._value("min_particle_count")}
        return in_order(by_mass(self.node.input_data, totals), self._value("sort_bars"), totals.get)

    def _names_of(self, isotopes):
        """What the isotopes are called in the figure."""
        return [isotope_name(isotope, self.node.config, Renderer.HTML) for isotope in isotopes]

    def _per_ml(self):
        """Whether the bars show particles per mL."""
        return per_ml_active(self.node.config, self.node.input_data)

    def _numbers(self, sample, isotopes):
        """The number of particles of a sample with each isotope, or particles per mL."""
        factor = per_ml_factor(self.node.input_data, sample) if self._per_ml() else 1.0
        return np.array([self._found[sample].get(isotope, 0) * factor for isotope in isotopes], dtype=float)

    def _draw_only_sample(self):
        """Draw a bar for each isotope of the only sample."""
        sample = next(iter(self._found))
        order = self._isotopes_of(sample)
        colors = isotope_colors(order, self.node.input_data, self.node.config)

        def draw(plot, top):
            numbers = self._numbers(sample, order)
            for place, isotope in enumerate(order):
                add_bars(plot, [place], on_count_axis(numbers[[place]], self.node.config), ALONE, colors[isotope],
                         ("element", isotope))
            self._finish(plot, top, combined_key(False), range(len(order)), numbers, 1.0, len(order))

        self._add_plot(draw, names=self._names_of(order))
        self._need_width(LEAST_NAME * len(order))

    def _draw_subplots(self, one_row):
        """Draw a plot for each sample, with a bar for each isotope."""
        orders = {sample: self._isotopes_of(sample) for sample in self._found}

        def draw(plot, top, sample):
            numbers, places = self._numbers(sample, orders[sample]), range(len(orders[sample]))
            add_bars(plot, places, on_count_axis(numbers, self.node.config), ALONE, self._sample_color(sample),
                     ("sample", sample))
            self._finish(plot, top, sample_key(sample), places, numbers, 1.0, len(places), self._shown_name(sample))

        self._add_plots(orders, draw, one_row, one_scale=True, below=lambda sample: self._names_of(orders[sample]))

    def _draw_grouped(self):
        """Draw the bars of all samples next to each other, for each isotope."""
        self._draw_beside(self._isotopes_together(), list(self._found), SAMPLES, combined_key(True, KEYS[GROUPED]))

    def _draw_by_sample(self):
        """Draw the bars of all isotopes next to each other, for each sample."""
        self._draw_beside(self._isotopes_together(), list(self._found), ISOTOPES, combined_key(True, KEYS[BY_SAMPLE]))

    def _draw_beside(self, isotopes, samples, kind, key):
        """Draw bars next to each other, in one colour for each sample or for each isotope.

        Args:
            isotopes (list[str]): The isotopes.
            samples (list[str]): The samples.
            kind (str): What has a colour, ``SAMPLES`` or ``ISOTOPES``. The
                others have a name at the x axis.
            key (str): The key of the plot.
        """
        entries = self._entries(samples if kind == SAMPLES else isotopes, kind)
        shown = [entry for entry in entries if not entry.hidden]
        table = np.array([self._numbers(sample, isotopes) for sample in samples]).reshape(len(samples), len(isotopes))
        width = TOGETHER / max(1, len(shown))
        names = self._names_of(isotopes) if kind == SAMPLES else [self._shown_name(sample) for sample in samples]
        role, order = ("sample", samples) if kind == SAMPLES else ("element", isotopes)

        def draw(plot, top):
            places, numbers = [np.empty(0)], [np.empty(0)]
            for number, entry in enumerate(shown):
                row = order.index(entry.key)
                mine = table[row] if kind == SAMPLES else table[:, row]
                places.append(np.arange(len(names)) + (number - len(shown) / 2 + 0.5) * width)
                numbers.append(mine)
                add_bars(plot, places[-1], on_count_axis(mine, self.node.config), width, entry.color, (role, entry.key))
            self._finish(plot, top, key, np.concatenate(places), np.concatenate(numbers), width, len(names),
                         below="Isotopes" if kind == SAMPLES else "Samples", hidden=kind if not shown else "")

        self._add_plot(draw, names=names)
        self._need_width(max(LEAST_NAME * len(names), LEAST_BAR * len(names) * (len(shown) + 1)))
        self._add_legend(entries, lambda name: self._hide_or_show(kind, name))

    def _entries(self, names, kind):
        """The entries of the legend for samples or isotopes."""
        if kind == SAMPLES:
            return [Entry(self._shown_name(sample), self._sample_color(sample), sample,
                          hidden=sample in self.hidden[SAMPLES]) for sample in names]
        colors = isotope_colors(names, self.node.input_data, self.node.config)
        return [Entry(name, colors[isotope], isotope, hidden=isotope in self.hidden[ISOTOPES])
                for isotope, name in zip(names, self._names_of(names))]

    def _draw_stacked(self):
        """Draw the bars of all samples on each other, for each isotope, with the total above them."""
        isotopes, entries = self._isotopes_together(), self._entries(list(self._found), SAMPLES)
        shown = [entry for entry in entries if not entry.hidden]

        def draw(plot, top):
            total = np.zeros(len(isotopes))
            for entry in shown:
                numbers = self._numbers(entry.key, isotopes)
                below, above = (on_count_axis(height, self.node.config) for height in (total, total + numbers))
                add_bars(plot, range(len(isotopes)), above - below, ALONE, entry.color, ("sample", entry.key), below)
                total = total + numbers
            self._finish(plot, top, combined_key(True, KEYS[STACKED]), range(len(isotopes)), total, 1.0, len(isotopes),
                         hidden="" if shown else SAMPLES)

        self._add_plot(draw, names=self._names_of(isotopes))
        self._need_width(LEAST_NAME * len(isotopes))
        self._add_legend(entries, lambda name: self._hide_or_show(SAMPLES, name))

    def _finish(self, plot, top, key, places, numbers, width, names, title="", below="Isotopes", hidden=""):
        """Write the numbers above the bars and the names at the axes, and set how far the axes go.

        Args:
            plot (pg.PlotItem): The plot.
            top (bool): Whether it is the plot with the title and the texts.
            key (str): The key of the plot, see
                :mod:`~results.figures.base.typed_texts`.
            places (Iterable[float]): The middle of each bar.
            numbers (numpy.ndarray): What each bar shows.
            width (float): The room for each number on the x axis.
            names (int): How many names the x axis has.
            title (str): The title of the plot.
            below (str): What stands below the names.
            hidden (str): What the user has hidden all of, or empty.
        """
        config, log, per_ml = self.node.config, self._value("log_y"), self._per_ml()
        there = numbers > 0
        if self._value("show_values") and there.any():
            plot.addItem(BarNumbers(np.asarray(places, dtype=float)[there], on_count_axis(numbers[there], config),
                                    [number_text(number, per_ml) for number in numbers[there]], width, config))
        place = axes.numbers_of_particles if log else axes.as_it_is
        marks.add_limit(plot, config, place)
        show_axis_labels(plot, config, key, below, "Particles/mL" if per_ml else "Number of Particles")
        if top:
            show_title(plot, config, key, title)
            if hidden:
                marks.add_note(plot, f"No visible {hidden}. Click one in the legend to show it again.", config)
        plot.getViewBox().setLimits(yMin=0)
        plot.setXRange(-0.6, max(names, 1) - 0.4, padding=0)
        axes.set_range(plot, config, "y", place)
        axes.finish(plot, config, log_y=log, powers=per_ml)

    # ── The export ─────────────────────────────────────────────────────

    def _export_table(self):
        """A row for each isotope in each sample, without those that are hidden."""
        rows = [{**({"Sample": self._shown_name(sample)} if self._is_multi() else {}), "Element": isotope,
                 "Particle Count": number}
                for sample, numbers in self._found.items() if sample not in self.hidden[SAMPLES]
                for isotope, number in numbers.items() if isotope not in self.hidden[ISOTOPES]]
        return pd.DataFrame(rows) if rows else None
