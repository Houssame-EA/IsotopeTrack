"""The plots of a single-ion distribution: its histogram, σ by mass, and how well it is lognormal."""
from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from scipy import stats

from loading import sia_stats
from processing.peak_detection import erfinv
from tools.theme import theme
from widget.custom_plot_widget import StyledPlotWidget

_itk_log = logging.getLogger("IsotopeTrack.ui.dialogs.sia.plots")

QUANTILE = 0.9999
"""Part of the single ions below the dotted line."""

FIT, OTHER = "#e53935", "#6495ed"
"""Colours of the lognormal curve, and of the SIA that it is compared with."""


class SiaPlot(StyledPlotWidget):
    """A plot of the SIA windows, with the texts a little smaller than in the main window."""

    usual = {"size": 15, "legend_size": 13}
    ticks_away = 6

    def __init__(self):
        super().__init__()
        self.begin()

    def begin(self, low=False):
        """Make the plot empty.

        Args:
            low (bool): Put the legend at the bottom instead of the top.
        """
        self.clear()
        corner, offset = ((1, 1), (-20, -20)) if low else ((1, 0), (-40, 10))
        self.legend.anchor(corner, corner, offset=offset)

    def write(self, text, x, y, anchor=(0, 0), size=17, color=None):
        """Write a text at a place of the plot.

        Args:
            text (str): The text, may be HTML.
            x (float): The place.
            y (float): The place.
            anchor (tuple[float, float]): Which point of the text is there.
            size (int): In points.
            color (str | None): Its colour, None for that of the plot.
        """
        style = self.text_style()
        item = pg.TextItem(anchor=anchor, html=(
            f'<div style="font-size:{size}pt;font-family:{style.family};font-weight:bold;'
            f'color:{color or style.color};">{text}</div>'))
        item.setPos(x, y)
        self.addItem(item, ignoreBounds=True)

    def points_color(self, alpha=255):
        """QColor: A blue that can be read on the background."""
        color = QColor("#64b5f6" if theme.palette.name == "dark" else "#1e63c6")
        color.setAlpha(alpha)
        return color


@dataclass(frozen=True)
class Distribution:
    """The signals of single ions, of all masses or of one.

    Attributes:
        name (str): What it is, such as ``"⁵⁶Fe"``.
        signals (np.ndarray): Middle of each bin, in signals of an average ion.
        weights (np.ndarray): How often each was measured.
        mean (float): Mean signal, in signals of an average ion.
        sigma (float): Its σ.
        counts (np.ndarray): As *weights*, before anything was divided.
    """

    name: str
    signals: np.ndarray
    weights: np.ndarray
    mean: float
    sigma: float
    counts: np.ndarray

    @property
    def mu(self):
        """float: Mean of the logarithm of the signals."""
        return np.log(self.mean) - 0.5 * self.sigma ** 2

    @property
    def step(self):
        """float: Width of a bin."""
        return float(np.mean(np.diff(self.signals))) if len(self.signals) > 1 else 1.0

    @property
    def density(self):
        """np.ndarray: Probability density of each bin."""
        return self.weights / (self.weights.sum() * self.step)

    def lognormal(self, x):
        """The curve that the σ stands for, at some signals."""
        return stats.lognorm.pdf(x, s=self.sigma, scale=np.exp(self.mu))

    def quantile(self):
        """float | None: The signal that :data:`QUANTILE` of the ions stay below."""
        found = float(np.exp(self.mu + np.sqrt(2.0) * self.sigma * erfinv(2.0 * QUANTILE - 1.0)))
        if np.isfinite(found) and found > 0:
            return found
        below = np.cumsum(self.weights)
        place = min(int(np.searchsorted(below / below[-1], QUANTILE)), len(self.signals) - 1)
        return float(self.signals[place]) if self.signals[place] > 0 else None


def overall(info, name="All masses"):
    """The distribution of all masses together.

    Args:
        info (dict): ``single_ion_info`` of a loaded SIA.
        name (str): What the plot calls it.

    Returns:
        Distribution: The distribution.
    """
    area = info.get("average_single_ion_area", 1.0)
    return Distribution(name, info["signal_values"] / area, info["weights"], info["mean_signal"] / area,
                        info["calculated_sigma"], info.get("raw_counts", info["weights"]))


def of_mass(info, found, name):
    """The distribution of one mass.

    Args:
        info (dict): ``single_ion_info`` of the SIA.
        found (dict): One of its ``per_mass_distributions``.
        name (str): What the plot calls it.

    Returns:
        Distribution: The distribution.
    """
    area, table = info.get("average_single_ion_area", 1.0), found["distribution"]
    return Distribution(name, table[:, 0] / area, table[:, 1], found["mean_signal"] / area, found["sigma"],
                        table[:, 1])


def draw_distribution(plot, shown, other=None):
    """Draw how often each signal of a single ion was measured, with the lognormal curve.

    Args:
        plot (SiaPlot): The plot.
        shown (Distribution): What is shown.
        other (Distribution | None): One to compare it with.
    """
    plot.begin()
    plot.setLabel("left", "Probability density")
    plot.setLabel("bottom", "Signal (average single ion = 1)")
    dark = theme.palette.name == "dark"
    highest = float(shown.density.max())
    for each, brush, edge, line in (
            (other, (100, 149, 237, 90), OTHER, OTHER),
            (shown, (125, 125, 125, 150) if dark else (205, 211, 218), "#8a8f96" if dark else "#9aa3ad", FIT)):
        if each is None:
            continue
        plot.addItem(pg.BarGraphItem(x=each.signals, height=each.density, width=each.step * 0.9,
                                     brush=pg.mkBrush(*brush), pen=pg.mkPen(edge, width=0.7)))
        x = np.linspace(0.01, float(each.signals.max()) * 1.5, 500)
        plot.plot(x, each.lognormal(x), name=f"{each.name}, σ = {each.sigma:.3f}", pen=pg.mkPen(
            line, width=2.5, style=Qt.PenStyle.DashLine if each is other else Qt.PenStyle.SolidLine))
        highest = max(highest, float(each.density.max()))
    limit = shown.quantile()
    if limit is not None:
        plot.addItem(pg.InfiniteLine(pos=limit, angle=90, pen=pg.mkPen(FIT, width=1.5, style=Qt.PenStyle.DotLine)))
        plot.write("99.99 % are below", limit, highest * 0.62, (1.04, 0), 13)
    plot.wear_look()
    plot.setXRange(0, float(shown.signals.max()) * 1.3, padding=0)
    plot.setYRange(0, highest * 1.15, padding=0)


def draw_quantiles(plot, shown):
    """Draw the measured quantiles against those of the lognormal curve; on the line both are the same.

    Args:
        plot (SiaPlot): The plot.
        shown (Distribution): What is shown.
    """
    plot.begin(low=True)
    plot.setLabel("left", "Measured quantile")
    plot.setLabel("bottom", "Quantile of the lognormal curve")
    order = np.argsort(shown.signals)
    below = np.cumsum(np.asarray(shown.counts, dtype=float)[order])
    below /= below[-1]
    expected, measured = stats.lognorm.ppf(below, s=shown.sigma, scale=np.exp(shown.mu)), shown.signals[order]
    kept = np.isfinite(expected) & np.isfinite(measured) & (below > 0.005) & (below < 0.995)
    if kept.sum() < 2:
        plot.write("There are not enough points for this plot", 0.5, 0.5, (0.5, 0.5))
        plot.wear_look()
        return
    expected, measured = expected[kept], measured[kept]
    low, high = min(expected.min(), measured.min()), max(expected.max(), measured.max())
    plot.plot([low, high], [low, high], pen=pg.mkPen(FIT, width=2, style=Qt.PenStyle.DashLine), name="Lognormal")
    points = pg.ScatterPlotItem(x=expected, y=measured, symbol="o", size=8, name=shown.name,
                                pen=pg.mkPen(plot.points_color().darker(120), width=1),
                                brush=pg.mkBrush(plot.points_color(180)))
    plot.addItem(points)
    plot.write(f"σ = {shown.sigma:.3f}", low, high)
    plot.wear_look()
    plot.setXRange(low * 0.9, high * 1.1, padding=0)
    plot.setYRange(low * 0.9, high * 1.1, padding=0)


def draw_sigmas(plot, summary, label_of, clicked):
    """Draw σ of every mass, with the mean, the outliers and the trend along the masses.

    Args:
        plot (SiaPlot): The plot.
        summary (dict | None): Output of :func:`loading.sia_stats.summarize_per_mass`.
        label_of (callable): Gives the name of a mass, such as ``"⁵⁶Fe"``.
        clicked (callable): Called with the key of a mass when its point is clicked.
    """
    plot.begin()
    plot.setLabel("left", "σ")
    plot.setLabel("bottom", "Mass (m/z)")
    if summary is None:
        plot.wear_look()
        return
    masses, sigmas, errors, outliers = (summary[key] for key in ("masses", "sigmas", "se", "outliers"))
    mean, spread = summary["mean"], summary["sd"] if np.isfinite(summary["sd"]) else 0.0
    p, dark = theme.palette, theme.palette.name == "dark"
    left, right = masses.min() * 0.99, masses.max() * 1.01
    quiet = "#969696"
    for place, style, color in ((mean, Qt.PenStyle.SolidLine, plot.text_style().color),
                                (mean + spread, Qt.PenStyle.DashLine, quiet),
                                (mean - spread, Qt.PenStyle.DashLine, quiet),
                                (mean + 2 * spread, Qt.PenStyle.DotLine, quiet),
                                (mean - 2 * spread, Qt.PenStyle.DotLine, quiet)):
        plot.addItem(pg.InfiniteLine(pos=place, angle=0, pen=pg.mkPen(color, width=1.5, style=style)))
    known = np.isfinite(errors)
    if known.any():
        plot.addItem(pg.ErrorBarItem(x=masses[known], y=sigmas[known], top=errors[known], bottom=errors[known],
                                     beam=0, pen=pg.mkPen(plot.points_color(150), width=1.5)))
    trend = summary["trend"]
    if trend is not None:
        ends = np.array([left, right])
        plot.plot(ends, trend["intercept"] + trend["slope"] * ends, name=_about_trend(trend),
                  pen=pg.mkPen("#f5a623" if dark else "#d9822b", width=2, style=Qt.PenStyle.DashDotLine))
    red = QColor(p.danger)
    for chosen, color, size, name in ((~outliers, plot.points_color(), 10, "σ of a mass"),
                                      (outliers, red, 12, "Outlier")):
        places = np.where(chosen)[0]
        if not len(places):
            continue
        texts = [_about_mass(label_of(masses[i]), sigmas[i], errors[i], summary["n"][i], outliers[i]) for i in places]
        points = pg.ScatterPlotItem(
            x=masses[places], y=sigmas[places], symbol="o", size=size, hoverable=True, hoverSize=size + 4, name=name,
            data=[(summary["keys"][i], text) for i, text in zip(places, texts)], tip=lambda x, y, data: data[1],
            pen=pg.mkPen(color, width=2), brush=pg.mkBrush(color.red(), color.green(), color.blue(), 170))
        points.sigClicked.connect(lambda _plot, found, *_: len(found) and clicked(found[0].data()[0]))
        plot.addItem(points)
    errors = np.nan_to_num(errors)
    low, high = min((sigmas - errors).min(), mean - 2 * spread), max((sigmas + errors).max(), mean + 2 * spread)
    room = max(high - low, 1e-9)
    left_text = left + 0.01 * (right - left)
    plot.write(f"Mean σ = {mean:.3f}{' without the outliers' if summary['excluded'] else ''}", left_text,
               high + 0.34 * room)
    for count in (1, 2):
        plot.write(f"±{count} SD", right, mean + count * spread, (1, 1), 12, quiet)
    plot.wear_look()
    plot.setXRange(left, right, padding=0)
    plot.setYRange(low - 0.12 * room, high + 0.34 * room, padding=0)


def _about_trend(trend):
    """The slope of σ along the masses, as a text."""
    chance = trend["p_value"]
    text = f"p = {chance:.3f}" if np.isfinite(chance) and chance >= 0.001 else "p < 0.001"
    return f"Trend {trend['slope'] * 100:+.4f} per 100 m/z ({text})".replace("-", "−")


def _about_mass(name, sigma, error, events, outlier):
    """What the mouse shows at the point of a mass."""
    return "\n".join([name, f"σ = {sigma:.4f}" + (f" ± {error:.4f}" if np.isfinite(error) else ""),
                      f"{int(events):,} single-ion events", *(["Outlier"] if outlier else [])])


def draw_history(plot, entries, key, title, current):
    """Draw a value of every session along the dates, with the limits of all of them.

    Args:
        plot (SiaPlot): A plot with dates below it.
        entries (list[dict]): The sessions, from the oldest.
        key (str): Name of the value.
        title (str): What the value is.
        current (str | None): Key of the SIA that is loaded now.
    """
    plot.begin()
    plot.setLabel("left", title)
    found = [(when.timestamp(), entry[key], entry) for entry in entries
             if (when := sia_stats.parse_datetime(entry.get("date"))) is not None
             and entry.get(key) is not None and np.isfinite(entry[key])]
    if not found:
        plot.wear_look()
        return
    times, values = (np.array([row[i] for row in found], dtype=float) for i in (0, 1))
    limits, p = sia_stats.control_limits(values), theme.palette
    if limits is not None:
        for place, style in ((limits["mean"], Qt.PenStyle.SolidLine),
                             *((place, Qt.PenStyle.DashLine) for place in limits["warn"]),
                             *((place, Qt.PenStyle.DotLine) for place in limits["action"])):
            plot.addItem(pg.InfiniteLine(pos=place, angle=0, pen=pg.mkPen(QColor(p.text_muted), width=1.5, style=style)))
    if len(times) > 1:
        plot.addItem(pg.PlotCurveItem(times, values, pen=pg.mkPen(plot.points_color(110), width=1.5)))
    colors = {"warn": QColor(p.warning), "action": QColor(p.danger)}
    spots = []
    for time, value, entry in found:
        color, now = colors.get(sia_stats.classify(value, limits), plot.points_color()), entry.get("key") == current
        spots.append({
            "pos": (time, value), "size": 14 if now else 10, "brush": pg.mkBrush(color),
            "pen": pg.mkPen(QColor(p.plot_fg) if now else color, width=2.5 if now else 1.5),
            "data": f"{entry.get('date', '')[:16].replace('T', ' ')}\n{entry.get('sample_name', '')}\n"
                    f"{title}: {value:.4g}"})
    points = pg.ScatterPlotItem(hoverable=True, tip=lambda x, y, data: data)
    points.addPoints(spots)
    plot.addItem(points)
    plot.wear_look()
    beside = max(86400.0, (times.max() - times.min()) * 0.05)
    plot.setXRange(times.min() - beside, times.max() + beside, padding=0)
    plot.enableAutoRange(axis="y")
