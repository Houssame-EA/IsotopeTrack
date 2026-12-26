"""The lines through the dots of the Correlation figure, and what is written about them."""

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor

from results.multi_trend import fit_trends

CHOICES = {
    "1": "One line",
    "auto": "Find how many (1 to 3)",
    "2": "Two lines",
    "3": "Three lines",
}
"""How many straight lines are fitted to the particles of a sample."""

COLORS = ("#1D4ED8", "#047857", "#B45309")
"""The colours of the lines after the first one."""

HALO = QColor(255, 255, 255, 200)


def number(value):
    """A coefficient with three digits, as HTML; very large and small ones have a power of ten."""
    if value == 0 or 1e-3 <= abs(value) < 1e4:
        return f"{value:.3g}"
    digits, power = f"{value:.2e}".split("e")
    return f"{float(digits):.3g}×10<sup>{int(power)}</sup>"


def equation(slope, intercept, log_x, log_y):
    """A line as an equation of the values themselves, as HTML.

    With two logarithmic axes it is ``y = A·x^b``.

    Args:
        slope (float): Its slope on the axes.
        intercept (float): Where it crosses the y axis.
        log_x (bool): Whether the x axis is logarithmic.
        log_y (bool): Whether the y axis is logarithmic.
    """
    if log_x and log_y:
        return f"y = {number(10 ** intercept)}·x<sup>{number(slope)}</sup>"
    rest = f"{'+' if intercept >= 0 else '−'} {number(abs(intercept))}"
    return f"{'log y' if log_y else 'y'} = {number(slope)}{'·log x' if log_x else 'x'} {rest}"


def about_line(points, config):
    """The equation, r and number of particles of a sample, as HTML; empty when the user wants neither.

    Args:
        points (Points): The particles.
        config (dict): The settings of the figure.
    """
    x, y, parts = points.x, points.y, []
    if len(x) < 2:
        return ""
    if config.get("show_trendline", True) and np.ptp(x) > 0:
        parts.append(equation(*map(float, np.polyfit(x, y, 1)), config.get("log_x"), config.get("log_y")))
    if config.get("show_correlation", True) and np.ptp(x) > 0 and np.ptp(y) > 0:
        parts.append(f"r = {np.corrcoef(x, y)[0, 1]:.3f}")
    return " · ".join([*parts, f"n = {len(x):,}"]) if parts else ""


def draw_line(plot, x, line, color, style=Qt.PenStyle.DashLine, width=2.5, height=11):
    """Draw a straight line with a white edge, so that it can be seen on the dots.

    Args:
        plot (pg.PlotItem): The plot.
        x (tuple[float, float]): Where it begins and ends on the x axis.
        line (tuple[float, float]): Its slope and where it crosses the y axis.
        color (QColor): Its colour.
        style (Qt.PenStyle): How it is drawn.
        width (float): Its width, in pixels.
        height (float): What it is drawn over.
    """
    x = np.array(x, dtype=float)
    y = line[0] * x + line[1]
    for pen, above in ((pg.mkPen(HALO, width=width + 3), 0), (pg.mkPen(color, width=width, style=style), 0.5)):
        drawn = pg.PlotDataItem(x=x, y=y, pen=pen)
        drawn.setZValue(height + above)
        plot.addItem(drawn)


def draw_trend(plot, points, config, color, draw_dots):
    """Draw the line through the dots of a sample, or the lines when the user wants several.

    Args:
        plot (pg.PlotItem): The plot.
        points (Points): The particles.
        config (dict): The settings of the figure.
        color (str): The colour of the sample.
        draw_dots (callable): Draws some of the dots again in another colour:
            ``draw_dots(which, color)``.

    Returns:
        list[tuple[str, str]]: The colour of each line and what is written
        about it, when there are several.
    """
    x, y = points.x, points.y
    if not config.get("show_trendline", True) or len(x) < 2 or np.ptp(x) == 0:
        return []
    wanted = str(config.get("trend_lines", "1"))
    found = fit_trends(x, y, "auto" if wanted == "auto" else int(wanted)) if wanted != "1" else None
    if found is None or len(found.lines) == 1:
        slope, start = (found.lines[0].slope, found.lines[0].intercept) if found else np.polyfit(x, y, 1)
        draw_line(plot, (x.min(), x.max()), (slope, start), QColor(color).darker(170))
        if config.get("show_sd_band", False) and len(x) > 2:
            _draw_spread(plot, x, float(np.std(y - (slope * x + start))), (slope, start), config)
        return []
    about = []
    for place, line in enumerate(found.lines):
        mine = found.labels == place
        shade = color if place == 0 else COLORS[(place - 1) % len(COLORS)]
        if config.get("trend_color_points", False):
            draw_dots(mine, shade)
        if mine.sum() < 2:
            continue
        draw_line(plot, np.percentile(x[mine], [2, 98]), (line.slope, line.intercept), QColor(shade).darker(150))
        ratio = ""
        if config.get("log_x") and config.get("log_y") and abs(line.slope - 1) <= 0.1:
            ratio = f", ratio {10 ** line.intercept:.3g}"
        about.append((shade, f"line {place + 1}: r = {line.r:.3f}{ratio} (n = {line.n:,})"))
    return about if config.get("show_correlation", True) else []


def _draw_spread(plot, x, spread, line, config):
    """Shade one standard deviation on both sides of a line."""
    ends = np.array([x.min(), x.max()], dtype=float)
    middle = line[0] * ends + line[1]
    edges = [pg.PlotDataItem(x=ends, y=middle + side * spread) for side in (1, -1)]
    fill = QColor(config.get("sd_band_color", "#3B82F6"))
    fill.setAlphaF(min(1.0, max(0.0, float(config.get("sd_band_alpha", 0.18)))))
    band = pg.FillBetweenItem(*edges, brush=pg.mkBrush(fill))
    band.setZValue(-5)
    plot.addItem(band)


def draw_reference(plot, x, config, add_text):
    """Draw the line that the user typed, over the width of the data.

    Args:
        plot (pg.PlotItem): The plot.
        x (numpy.ndarray): Where all dots are on the x axis.
        config (dict): The settings of the figure.
        add_text (callable): Writes a text at a place: ``add_text(text, x, y, color)``.
    """
    slope, start = float(config.get("ref_line_slope", 1.0)), float(config.get("ref_line_intercept", 0.0))
    around = 0.05 * np.ptp(x)
    ends = np.array([x.min() - around, x.max() + around])
    color = config.get("ref_line_color", "#A32D2D")
    style = {"solid": Qt.PenStyle.SolidLine, "dot": Qt.PenStyle.DotLine}.get(
        config.get("ref_line_style"), Qt.PenStyle.DashLine)
    line = pg.PlotDataItem(x=ends, y=slope * ends + start,
                           pen=pg.mkPen(color, width=int(config.get("ref_line_width", 2)), style=style))
    line.setZValue(12)
    plot.addItem(line)
    text = str(config.get("ref_line_label") or "").strip()
    if not text:
        text = f"y = {'' if slope == 1 else f'{slope:g}'}x" + (f" {'+' if start > 0 else '−'} {abs(start):g}"
                                                               if start else "")
    add_text(text, float(ends[1]), float(slope * ends[1] + start), color)
