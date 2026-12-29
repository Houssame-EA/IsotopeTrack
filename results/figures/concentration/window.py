"""The window of the Concentration figure."""

import math
import re

import numpy as np
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter

from results.figures.base.color_bars import log_tick
from results.figures.base.fonts import text_style
from results.figures.base.matplotlib_window import MatplotlibWindow
from results.figures.base.names import (
    Renderer,
    chosen_number,
    count_of,
    format_element_label,
    get_display_name,
)
from results.figures.base.power_ticks import write_powers
from results.figures.concentration.settings import ConcentrationSettings
from utils.notation import kind_of_name
from utils.unit import units

TOGGLES = (
    ("log_scale", "Log Scale"),
    ("show_individual", "Show Individual Points"),
    ("show_mean_circle", "Show Mean Markers"),
    ("show_values", "Show Numeric Values"),
)

LANES = 0.84
"""Part of a row that the samples share; the rest separates the rows."""

SMALLEST_NAME = 4.5
"""The height that the name of a row needs, in points."""

CIRCLE_ROWS = 1.4
"""How many rows high the circle of an average may be."""

MANY_DOTS, LEAST_DOTS = 200_000, 200
"""With more particles than the first, every isotope of a sample shows only some, but not fewer than the second."""

VALUE_COLUMN = 6
"""Least width of the column with the averages of a sample, in letters."""


class ConcentrationWindow(MatplotlibWindow):
    """A row for every isotope, with the particles as dots and their average as a circle."""

    TITLE = "Concentration Comparison Plot"
    MIN_SIZE = (950, 700)
    FIGURE_SIZE = (12, 8)
    EXPORT_NAME = "concentration_comparison"

    def _settings_window(self, scope):
        return ConcentrationSettings(self.node.config, self.node.input_data, self, scope)

    def _fill_menu(self, menu, place):
        self._add_toggles(menu.addMenu("Quick Toggles"), TOGGLES)
        self._add_label_modes(menu)
        self._add_mouse_modes(menu, self.canvas.mouse_mode())

    def _draw(self, config):
        shown = self.node.extract_plot_data()
        if not shown:
            return False
        elements, groups = shown["elements"], shown["groups"]
        axes = self.figure.add_subplot(111)
        axes.set_facecolor("none")
        if self._value("log_scale"):
            axes.set_xscale("log")
        text = self._text(config, len(elements))
        kind = kind_of_name(shown["unit"])
        self._letters = max([VALUE_COLUMN] + [1 + len(re.sub(r"[${}^]", "", amount_text(average, kind).replace(
            r"\times", "×"))) for group in groups.values() for average in group["agg"].values()
                                             if average > 0])
        self._step = self._crowded(len(elements))
        self._circle_room = (CIRCLE_ROWS * 0.8 * self.figure.get_figheight() * 72 / (len(elements) + 1)) ** 2
        dots = sum(len(values) for group in groups.values() for values in group["values"].values())
        lanes = max(1, len(elements) * len(groups))
        self._most = None if dots <= MANY_DOTS else max(LEAST_DOTS, MANY_DOTS // lanes)
        self._dots, self._circles = [[] for _ in groups], [[] for _ in groups]
        for row, element in enumerate(reversed(elements)):
            self._draw_row(axes, row, element, groups, text, kind)
        self._draw_marks(axes, groups)
        self._draw_axes(axes, shown, text)
        self._draw_names(axes, groups, text)
        self._show_info(count_of(len(elements), "isotope"), count_of(len(groups), "sample"), shown["subtitle"],
                        f"at most {self._most:,} dots per isotope and sample" if self._most else "",
                        "choose fewer isotopes to see the averages" if self._step > 1 and self._value("show_values")
                        else "")
        return True

    def _text(self, config, rows):
        """How the texts look: small enough for the height of a row.

        Args:
            config (dict): The settings of the figure.
            rows (int): Number of rows.

        Returns:
            dict: Arguments for the texts of Matplotlib.
        """
        text, room = text_style(config), 0.8 * self.figure.get_figheight() * 72 / (rows + 1)
        return {**text, "fontsize": max(5, min(text["fontsize"], room))}

    def _crowded(self, rows):
        """How many rows share the height that a name needs; 1 when every row has enough."""
        room = 0.8 * self.figure.get_figheight() * 72 / (rows + 1)
        return max(1, math.ceil(SMALLEST_NAME / room))

    def _draw_row(self, axes, row, element, groups, text, kind):
        """Draw the particles of every sample that hold an isotope, and their average.

        Args:
            axes (matplotlib.axes.Axes): The plot.
            row (int): The place of the isotope, from the bottom.
            element (str): The isotope.
            groups (dict): Sample → its values and averages.
            text (dict): The style of the texts.
            kind (str | None): What the amounts are, for their decimals.
        """
        if row % 2:
            axes.axhspan(row - 0.5, row + 0.5, color="#808080", alpha=0.08, linewidth=0, zorder=0)
        lane = LANES / len(groups)
        spread = min(self._value("jitter"), 0.42 * lane)
        random = np.random.default_rng(row)
        for place, group in enumerate(groups.values()):
            height = row + LANES / 2 - (place + 0.5) * lane
            amounts, average = group["values"][element], group["agg"][element]
            if not amounts or average <= 0:
                continue
            if self._value("show_individual"):
                if self._most:
                    amounts = some_of(amounts, self._most, random)
                self._dots[place].append((amounts, height + random.uniform(-spread, spread, len(amounts))))
            self._circles[place].append((average, height))
            if self._value("show_values") and self._step == 1:
                axes.annotate(amount_text(average, kind), xy=(1.0, row), xycoords=("axes fraction", "data"),
                              xytext=(self._column(place, text), 0), textcoords="offset points",
                              va="center", ha="right", zorder=5, **text)

    def _draw_marks(self, axes, groups):
        """Draw the dots and the circles of every sample, all rows together, which is much faster than one by one."""
        whole = self._value("circle_size")
        size = min(whole, self._circle_room)
        for group, dots, circles in zip(groups.values(), self._dots, self._circles):
            if dots:
                axes.scatter(np.concatenate([x for x, _ in dots]), np.concatenate([y for _, y in dots]),
                             s=self._value("dot_size") ** 2, color=group["color"], alpha=self._value("dot_alpha"),
                             linewidths=0, zorder=2)
            if circles and self._value("show_mean_circle"):
                axes.scatter(*zip(*circles), s=size, facecolors="white", edgecolors=group["mean_color"],
                             linewidths=2.0 * min(1, math.sqrt(size / whole)) if whole > 0 else 0, zorder=4)

    def _column(self, place, text):
        """Where the averages of a sample end, in points to the right of the plot."""
        return (place + 1) * self._letters * 0.6 * text["fontsize"] + 6

    def _draw_axes(self, axes, shown, text):
        """Name the isotopes and the quantity."""
        elements = shown["elements"]
        mode, config = self._value("label_mode"), self.node.config
        names = [format_element_label(name, mode, Renderer.MATHTEXT, config) for name in reversed(elements)]
        axes.set_yticks(range(0, len(elements), self._step))
        axes.set_yticklabels(names[::self._step], **text)
        axes.set_ylim(-0.5, len(elements) - 0.5)
        axes.set_xlabel(units.relabel(shown["unit"]), **text)
        axes.tick_params(labelsize=text["fontsize"], colors=text["color"], labelfontfamily=text["fontfamily"])
        axes.tick_params(axis="y", length=0)
        if self._value("log_scale"):
            axes.xaxis.set_major_formatter(FuncFormatter(log_tick))
        else:
            write_powers(axes.xaxis)
        for number in axes.get_xticklabels():
            number.set(fontweight=text["fontweight"], fontstyle=text["fontstyle"])
        axes.grid(axis="x", color="#808080", alpha=0.3, linewidth=0.8, zorder=1)
        axes.set_axisbelow(True)

    def _draw_names(self, axes, groups, text):
        """Name the sample, or show the colour of each above the plot and above its averages."""
        config = self.node.config
        names = [get_display_name(name, config) for name in groups]
        if len(groups) == 1:
            axes.set_title(names[0], pad=10, **{**text, "fontsize": text["fontsize"] + 2})
            return
        marks = [Line2D([], [], linestyle="none", marker="o", markersize=8, markerfacecolor=group["color"],
                        markeredgecolor=group["mean_color"], markeredgewidth=1.5, label=name)
                 for name, group in zip(names, groups.values())]
        legend = axes.legend(handles=marks, loc="lower left", bbox_to_anchor=(0, 1.0), ncols=min(len(names), 4),
                             frameon=False, borderaxespad=0.4, handletextpad=0.2, columnspacing=1.4)
        for label in legend.get_texts():
            label.set(**text)
        if self._value("show_values") and self._step == 1:
            for place, group in enumerate(groups.values()):
                axes.annotate("●", xy=(1.0, 1.0), xycoords="axes fraction", ha="right", va="bottom",
                              xytext=(self._column(place, text), 5), textcoords="offset points",
                              color=group["color"], fontsize=text["fontsize"], fontfamily="DejaVu Sans")


def some_of(amounts, most, random):
    """Some of the values, always with the smallest and the largest.

    Args:
        amounts (list): The values.
        most (int): How many to keep.
        random (numpy.random.Generator): Chooses them.
    """
    amounts = np.asarray(amounts, dtype=float)
    if len(amounts) <= most:
        return amounts
    chosen = random.choice(amounts, most, replace=False)
    chosen[:2] = amounts.min(), amounts.max()
    return chosen


def amount_text(amount, kind=None):
    """An average as it is written next to the plot, with three or four digits.

    Args:
        amount (float): The average.
        kind (str | None): What it is, see :func:`results.figures.base.names.chosen_number`.
    """
    usual = f"{amount:.2e}" if amount >= 1000 or amount < 0.01 else f"{amount:.2f}" if amount >= 1 else f"{amount:.3f}"
    return chosen_number(amount, kind, usual)
