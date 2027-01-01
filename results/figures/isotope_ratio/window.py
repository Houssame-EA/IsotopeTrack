"""The window of the Isotope Ratio figure."""

import numpy as np
import pandas as pd
import pyqtgraph as pg

from results.figure_builder.core.isotopes import counting_envelope
from results.figures.base import axes, marks
from results.figures.base.layouts import ONE_ROW, OVERLAID, layout_of
from results.figures.base.legends import DOT, LINE, Entry, add_legend
from results.figures.base.names import Renderer, isotope_name
from results.figures.base.particles import about_removed, by_sample
from results.figures.base.plot_window import SAMPLES, PlotWindow
from results.figures.base.quantities import axis_label, field_of
from results.figures.base.scatters import (
    ONLY_SAMPLE,
    ColorScale,
    about_colors,
    add_points,
)
from results.figures.base.typed_texts import (
    combined_key,
    sample_key,
    show_axis_labels,
    show_title,
)
from results.figures.base.values import table_of_values
from results.figures.isotope_ratio.correction import (
    factor_of,
    is_corrected,
    settings_for,
)
from results.figures.isotope_ratio.data import mode_of
from results.figures.isotope_ratio.settings import (
    CORRECTION,
    IsotopeRatioSettings,
)

TOGGLES = (
    ("show_confidence_intervals", "Poisson 95% CI"),
    ("show_box", "Figure Box (frame)"),
    ("ticks_inside", "Ticks Inside"),
    "Reference Lines",
    ("show_natural_line", "Natural Abundance Line"),
    ("show_standard_line", "Standard Ratio Line"),
    ("show_mean_line", "Mean Ratio Line"),
    ("show_median_line", "Median Ratio Line"),
    ("show_mode_line", "Mode Ratio Line"),
    ("show_det_limit", "Detection Limit Line"),
)

LINES = {
    "natural": ("Natural", "#0F766E", "dash"),
    "standard": ("Standard", "#B45309", "dash"),
    "mean": ("Mean", "#DC2626", "solid"),
    "median": ("Median", "#2563EB", "dash"),
    "mode": ("Mode", "#7C3AED", "dot"),
}
"""The reference lines: their name, colour and style."""


class IsotopeRatioWindow(PlotWindow):
    """The ratio of two isotopes in each particle, against the amount of an isotope in it."""

    TITLE = "Isotopic Ratio Analysis"
    EXPORT_NAME = "isotopic_ratio"

    def _begin(self):
        self._found = {}

    # ── The settings and the menu ──────────────────────────────────────

    def _settings_window(self, scope):
        return IsotopeRatioSettings(self.node.config, self.node.input_data, self, scope,
                                    self._measured_isotopes(), self.node.windows())

    def _measured_isotopes(self):
        """All isotopes that are chosen in the main window."""
        from core.model import isotopes_of
        chosen = getattr(self.parent_window, "selected_isotopes", None)
        return [isotope.name for isotope in sorted(isotopes_of(chosen or {}), key=lambda isotope: isotope.mass)]

    def _settings_changed(self):
        """Keep the reference ratios for version 1.15, which reads them from the project."""
        for key, ratio in zip(("natural_ratio", "standard_ratio"), self.node.reference_ratios()):
            if ratio:
                self.node.config[key] = ratio

    def _fill_menu(self, menu, place):
        natural, standard = self.node.reference_ratios()
        unavailable = {}
        if natural is None:
            unavailable["show_natural_line"] = ("Natural Abundance Line (abundance not known)", "")
        if standard is None:
            unavailable["show_standard_line"] = (
                "Standard Ratio Line (needs a calibration of both isotopes)", "Calibrate the sensitivity first.")
        toggles = menu.addMenu("Quick Toggles")
        self._add_toggles(toggles, TOGGLES, unavailable)
        toggles.addSeparator()
        self._add_choices(toggles.addMenu("Horizontal Band"), "shade_type", marks.SAVED_BANDS)
        self._add_label_modes(menu)
        self._add_mouse_modes(menu, self._mouse_mode)
        menu.addSeparator()
        menu.addAction("Isotope correction...").triggered.connect(lambda *_: self._open_settings(CORRECTION))
        self._add_plot_export(menu, place)
        self._add_show_all(menu)

    # ── The drawing ────────────────────────────────────────────────────

    def _draw(self, config):
        found = self.node.extract_plot_data()
        if not found:
            self._found = {}
            self._show_message(self._why_empty())
            return
        found = self._found = {sample: found[sample] for sample in self._in_order(found)}
        together = not self._is_multi() or layout_of(config) == OVERLAID
        shown = {sample: ratios for sample, ratios in found.items()
                 if not (together and sample in self.hidden[SAMPLES])}
        scale = ColorScale([ratios.amounts for ratios in shown.values()]) if config.get("color_element") else None
        if together:
            self._add_plot(lambda plot, _: self._draw_ratios(plot, shown, scale, combined_key(self._is_multi())),
                           cut=False)
            self._add_legend(self._entries(shown), lambda sample: self._hide_or_show(SAMPLES, sample))
        else:
            self._add_plots(found, lambda plot, _, sample: self._draw_sample(plot, sample, scale),
                            one_row=layout_of(config) == ONE_ROW, one_scale=True, cut=False)
        if scale:
            self._add_color_bar(scale, self._name_with_data(config["color_element"]))
        self._show_about(found, f"Ratio {self._pair(' / ')}",
                         f"{sum(len(ratios.ratio) for ratios in found.values()):,} particles",
                         about_colors(scale, shown.values(), config.get("color_element")))

    def _why_empty(self):
        """What the user has to do to see something."""
        above, below = self._value("element1"), self._value("element2")
        if not self.node.input_data or not above or not below:
            return "No particle data available\nConnect to Sample Selector and Isotope Filter"
        if above == below:
            return "Choose different numerator and denominator isotopes."
        return (about_removed(self.node.input_data, (above, below))
                or "No valid isotope ratios after skipping zero or invalid values.")

    def _name(self, isotope):
        """An isotope as the user wants it written."""
        return isotope_name(isotope, self.node.config, Renderer.HTML)

    def _pair(self, between):
        """The two isotopes as the user wants them written."""
        return between.join(self._name(self._value(key)) for key in ("element1", "element2"))

    def _name_with_data(self, isotope):
        """An isotope with the kind of data that is shown of it."""
        return f"{self._name(isotope)} · {axis_label(self._value('data_type_display'))}"

    def _color_of(self, sample):
        """The colour of a sample, and what it is kept as."""
        if self._is_multi():
            return self._sample_color(sample), ("sample", sample)
        return self._value("single_sample_color"), ONLY_SAMPLE

    def _entries(self, shown):
        """The entries of the legend above the plot: the samples and the reference lines."""
        samples = [Entry(self._shown_name(sample), self._color_of(sample)[0], sample, DOT,
                         hidden=sample in self.hidden[SAMPLES]) for sample in self._found] if self._is_multi() else []
        return samples + self._line_entries(self._reference_lines(shown, None))

    @staticmethod
    def _line_entries(lines):
        """The entries of the legend for reference lines, with their ratios."""
        return [Entry(f"{LINES[kind][0]}: {ratio:.4f}", LINES[kind][1], shape=LINE, style=LINES[kind][2])
                for kind, ratio in lines.items()]

    def _draw_sample(self, plot, sample, scale):
        """Draw the ratios of one of several samples in a plot of its own."""
        shown = {sample: self._found[sample]}
        self._draw_ratios(plot, shown, scale, sample_key(sample), sample)
        entries = self._line_entries(self._reference_lines(shown, sample))
        if entries:
            add_legend(plot, self.node.config, entries)

    def _draw_ratios(self, plot, shown, scale, key, alone=None):
        """Draw the ratios of one or more samples.

        Args:
            plot (pg.PlotItem): The plot.
            shown (dict): Sample → its ratios.
            scale (ColorScale | None): The colours of the amounts of the third isotope.
            key (str): The key of the plot, see
                :mod:`~results.figures.base.typed_texts`.
            alone (str | None): The sample, when the plot is for one of several.
        """
        config, log_x = self.node.config, self._value("log_x")
        for sample, ratios in shown.items():
            color, kept_as = self._color_of(sample)
            add_points(plot, np.log10(ratios.x) if log_x else ratios.x, self._place(ratios.ratio), config, color,
                       self._value("marker_size"), ratios.amounts, scale, kept_as)
        for sample, ratios in shown.items():
            if self._value("show_confidence_intervals"):
                self._draw_expected(plot, ratios, self._color_of(sample)[0], log_x)
        everything = np.concatenate([ratios.ratio for ratios in shown.values()] or [np.empty(0)])
        for kind, ratio in self._reference_lines(shown, alone).items():
            _, color, style = LINES[kind]
            marks.add_line(plot, float(self._place(ratio)), "", config,
                           pg.mkPen(color, width=2, style=marks.LINE_STYLES[style]), across=True)
        ends = marks.band_ends(self._place(everything), self._value("shade_type"))
        if ends is not None:
            marks.shade(plot, ends, config, across=True)
        self._draw_axes(plot, key, alone)

    def _place(self, ratio):
        """Where a ratio stands on the y axis."""
        return np.log10(ratio) if self._value("log_y") else ratio

    def _draw_expected(self, plot, ratios, color, log_x):
        """Draw where 95 % of the ratios are expected from the counting statistics.

        The spread of a ratio R is √(R(1 + R) / N), with N the counts of the
        isotope below the line. It is that of the measured ratio; the correction
        moves it as much as it moves the ratios.
        """
        found = counting_envelope(ratios.x, ratios.counts, ratios.mean, 2.0, log_x)
        if found is None or ratios.mean <= 0:
            return
        x, *ends = found
        factors = ratios.factor[ratios.factor > 0]
        factor = float(np.mean(factors)) if len(factors) else 1.0
        pen = pg.mkPen(pg.mkColor(color).darker(130), width=1.5)
        for end in ends:
            with np.errstate(divide="ignore", invalid="ignore"):
                y = self._place(np.where(end > 0, end * factor, np.nan) if self._value("log_y") else end * factor)
            plot.addItem(pg.PlotDataItem(x=np.log10(x) if log_x else x, y=y, pen=pen, connect="finite"))

    def _reference_lines(self, shown, alone):
        """The ratios that have a line.

        Args:
            shown (dict): Sample → its ratios.
            alone (str | None): The sample, when the plot is for one of several.

        Returns:
            dict: What a line stands for → its ratio.
        """
        everything = np.concatenate([ratios.ratio for ratios in shown.values()] or [np.empty(0)])
        natural, standard = self.node.reference_ratios()
        if standard is not None:
            sample = alone if self._is_multi() else self.node.correction_key(None)
            standard *= factor_of(settings_for(self.node.config, sample))
        lines = {"natural": natural, "standard": standard}
        if len(everything):
            lines.update(mean=float(np.mean(everything)), median=float(np.median(everything)),
                         mode=mode_of(everything, self._value("log_y")) if self._value("show_mode_line") else None)
        return {kind: ratio for kind, ratio in lines.items()
                if ratio is not None and ratio > 0 and self._value(f"show_{kind}_line")}

    def _draw_axes(self, plot, key, alone):
        """Name the axes, draw the detection limit and set how far the axes go."""
        config, log_x, log_y = self.node.config, self._value("log_x"), self._value("log_y")
        places = {True: axes.powers_of_ten, False: axes.as_it_is}
        marks.add_limit(plot, config, places[bool(log_y)])
        across = self._value("x_axis_element") or self._value("element2")
        corrected = is_corrected(config, alone if self._is_multi() else self.node.correction_key(None))
        show_axis_labels(plot, config, key, self._name_with_data(across),
                         f"Ratio {self._pair('/')}{' (corrected)' if corrected else ''}")
        show_title(plot, config, key, self._shown_name(alone) if alone is not None else "")
        axes.set_range(plot, config, "x", places[bool(log_x)])
        axes.set_range(plot, config, "y", places[bool(log_y)])
        axes.finish(plot, config, log_x, log_y)

    # ── The export ─────────────────────────────────────────────────────

    def _export_table(self):
        """A row for each particle: its ratio, what stands on the x axis, and all its isotopes."""
        config, kind = self.node.config, self._value("data_type_display")
        pair = f"{self._value('element1')}/{self._value('element2')} (corrected)"
        across = f"{self._value('x_axis_element') or self._value('element2')} ({kind})"
        tables = []
        for sample, ratios in self._found.items():
            values = table_of_values(by_sample(self.node.input_data)[sample], field_of(config))
            values = values.iloc[ratios.rows].reset_index(drop=True).rename(columns=lambda name: f"{name} ({kind})")
            first = {"Sample": self._shown_name(sample)} if self._is_multi() else {}
            table = pd.DataFrame({**first, pair: ratios.ratio, across: ratios.x})
            tables.append(pd.concat([table, values.drop(columns=across, errors="ignore")], axis=1))
        return pd.concat(tables, ignore_index=True) if tables else None
