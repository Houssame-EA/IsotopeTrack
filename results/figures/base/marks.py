"""Lines, bands and texts that are drawn over the data of a pyqtgraph figure.

How a line looks stands in the settings of the figure under its name, such as
``median_line_color``, ``median_line_style`` and ``median_line_width``.
"""

import weakref

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor

from results.figures.base.fonts import font_of
from results.figures.base.grounds import behind_text
from results.figures.base.names import Renderer, chosen_number
from utils.notation import kind_of_name
from utils.unit import units

LINE_STYLES = {"solid": Qt.PenStyle.SolidLine, "dash": Qt.PenStyle.DashLine, "dot": Qt.PenStyle.DotLine}

STATISTICS = ("median", "mean", "mode")
"""The statistics that can have a line."""

LINES = {
    "show_median_line": False,
    "median_line_color": "#0F6E56",
    "median_line_style": "dash",
    "median_line_width": 2,
    "show_mean_line": False,
    "mean_line_color": "#B45309",
    "mean_line_style": "solid",
    "mean_line_width": 2,
    "show_mode_marker": False,
    "mode_line_color": "#7C3AED",
    "mode_line_style": "dot",
    "mode_line_width": 2,
}
"""How the lines of the statistics look in a new figure."""

BANDS = ("None", "Mean ± 1 SD", "Mean ± 2 SD", "Median ± IQR  (Q1–Q3)", "P5 – P95", "P1 – P99")
"""The shaded regions."""

SAVED_BANDS = {band.replace("±", "+/-").replace("–", "-"): band for band in BANDS}
"""The shaded regions by the names that most figures have in the project files."""

TYPED = "User-defined range"
"""The shaded region from ``shade_min`` to ``shade_max``."""

BAND = {"shade_type": "None", "shade_color": "#534AB7", "shade_alpha": 0.18}
"""How the shaded region looks in a new figure."""


def pen_of(config, name):
    """The pen for a line, from the settings that begin with its name.

    Args:
        config (dict): The settings of the figure.
        name (str): Name of the line, such as ``"median_line"``.
    """
    return pg.mkPen(config.get(f"{name}_color") or LINES.get(f"{name}_color", "#374151"),
                    width=int(config.get(f"{name}_width", 2)),
                    style=LINE_STYLES.get(config.get(f"{name}_style"), Qt.PenStyle.DashLine))


def add_line(plot, place, text, config, pen, height=0.9, across=False):
    """Draw a line through the whole plot, with a text beside it.

    Args:
        plot (pg.PlotItem): The plot.
        place (float): Where the line is on its axis.
        text (str): What is written beside it, which can be HTML; empty for none.
        config (dict): The settings of the figure, for the font.
        pen (QPen): How the line is drawn, such as :func:`pen_of` gives it.
        height (float): Where the text stands along the line, from 0 to 1.
        across (bool): Whether the line goes from left to right.

    Returns:
        pg.InfiniteLine: The line.
    """
    sides = [(1, 1), (1, 1)] if across else [(0, 0.5), (1, 0.5)]
    line = pg.InfiniteLine(pos=place, angle=0 if across else 90, pen=pen,
                           label=text.replace("{", "{{").replace("}", "}}") or None, labelOpts={
        "color": pen.color(), "movable": False, "position": height, "anchors": sides, "fill": behind_text(config, 190)})
    if text:
        font = font_of(config).font()
        font.setPointSizeF(max(7.0, 0.72 * font.pointSizeF()))
        line.label.line = weakref.proxy(line)
        line.label.textItem.document().setDocumentMargin(2)
        line.label.setHtml(text)
        line.label.setFont(font)
    line.setZValue(5)
    plot.addItem(line, ignoreBounds=True)
    return line


LIMIT = {
    "show_det_limit": False,
    "det_limit_value": 1.0,
    "det_limit_color": "#DC2626",
    "det_limit_style": "dash",
    "det_limit_width": 2,
    "det_limit_label": "",
}
"""The line at a detection limit in a new figure."""


def add_limit(plot, config, place, kind=None):
    """Draw the line at the detection limit that the user typed, when it is on.

    Args:
        plot (pg.PlotItem): The plot.
        config (dict): The settings of the figure, see :data:`LIMIT`.
        place (callable): Where a value stands on the y axis.
        kind (str | None): The kind of data that the limit is of; it is kept in
            the unit that this kind is stored in.
    """
    if not config.get("show_det_limit", False):
        return
    limit = float(config.get("det_limit_value", 1.0))
    if kind is not None:
        limit = float(units.setting_for(limit, kind))
    where = place(limit)
    if where is not None:
        add_line(plot, where, str(config.get("det_limit_label") or "").strip() or f"DL: {limit:g}", config,
                 pen_of(config, "det_limit"), 0.98, across=True)


def on_axis(value, log):
    """Where a value stands on an axis, which can be logarithmic."""
    return float(np.log10(max(float(value), 1e-12))) if log else float(value)


def add_statistics(plot, values, config, log=False, edges=None, kind=None):
    """Draw the lines at the median, the mean and the mode that the user wants to see.

    Args:
        plot (pg.PlotItem): The plot.
        values (numpy.ndarray): The values themselves, not their logarithm.
        config (dict): The settings of the figure.
        log (bool): Whether the x axis is logarithmic.
        edges (numpy.ndarray | None): The bins of the histogram as they stand on
            the axis. The mode is the middle of the fullest bin.
        kind (str | None): The kind of data, one of ``quantities.ABSOLUTE``; None
            for ratios.
    """
    if not len(values):
        return

    def write(value):
        """A value as it stands beside its line."""
        return chosen_number(value, kind and kind_of_name(kind), f"{value:.3g}", Renderer.HTML)

    if config.get("show_median_line", False):
        middle = float(np.median(values))
        add_line(plot, on_axis(middle, log), f"median: {write(middle)}", config, pen_of(config, "median_line"), 0.92)
    if config.get("show_mean_line", False):
        mean = float(np.mean(values))
        add_line(plot, on_axis(mean, log), f"mean: {write(mean)}", config, pen_of(config, "mean_line"), 0.80)
    if config.get("show_mode_marker", False) and edges is not None and len(values) > 3:
        counts, edges = np.histogram(np.log10(values) if log else values, bins=edges)
        fullest = int(np.argmax(counts))
        place = float((edges[fullest] + edges[fullest + 1]) / 2)
        add_line(plot, place, f"mode: {write(10 ** place if log else place)}", config, pen_of(config, "mode_line"), 0.68)


def band_ends(values, kind):
    """The ends of a shaded region, or None for none.

    Args:
        values (numpy.ndarray): The values.
        kind (str): One of :data:`BANDS`; the signs of older projects, such as
            ``"Mean +/- 1 SD"``, are understood too.
    """
    kind = str(kind or "").replace("+/-", "±").replace("–", "-")
    if len(values) < 3:
        return None
    if kind.startswith("Mean"):
        mean, spread = float(np.mean(values)), float(np.std(values)) * (2 if "2" in kind else 1)
        return mean - spread, mean + spread
    percent = {"Median": (25, 75), "P5": (5, 95), "P1": (1, 99)}.get(kind.split(" ")[0])
    return tuple(np.percentile(values, percent)) if percent else None


def add_band(plot, values, config, log=False, across=False):
    """Shade the region where most values are, or the one that the user typed.

    Args:
        plot (pg.PlotItem): The plot.
        values (numpy.ndarray): The values themselves, not their logarithm.
        config (dict): The settings of the figure.
        log (bool): Whether the axis with the values is logarithmic.
        across (bool): Whether the values stand on the y axis.
    """
    ends = band_ends(values, config.get("shade_type"))
    if config.get("shade_type") == TYPED:
        ends = float(config.get("shade_min", 0)), float(config.get("shade_max", 1))
    if ends is None:
        return
    if log:
        ends = [end if end > 0 else float(np.min(values)) for end in ends]
    shade(plot, sorted(on_axis(end, log) for end in ends), config, across)


def shade(plot, ends, config, across=False):
    """Shade a region from one place of an axis to another one.

    Args:
        plot (pg.PlotItem): The plot.
        ends (tuple[float, float]): Its ends on the axis.
        config (dict): The settings of the figure, for the colour.
        across (bool): Whether it goes from left to right.
    """
    color = QColor(config.get("shade_color") or BAND["shade_color"])
    fill = QColor(color)
    fill.setAlphaF(min(1.0, max(0.0, float(config.get("shade_alpha", 0.18)))))
    band = pg.LinearRegionItem(ends, movable=False, brush=pg.mkBrush(fill),
                               orientation="horizontal" if across else "vertical",
                               pen=pg.mkPen(color, width=0.8, style=Qt.PenStyle.DashLine))
    band.setZValue(-10)
    plot.addItem(band, ignoreBounds=True)


def add_text_box(plot, lines, config):
    """Write some lines in a box in the upper left corner of a plot, where it stays.

    Args:
        plot (pg.PlotItem): The plot.
        lines (list[str]): The lines, which can be HTML.
        config (dict): The settings of the figure, for the font.
    """
    box = pg.TextItem(html="<br>".join(lines), anchor=(0, 0), border=pg.mkPen("#CBD5E1"),
                      fill=pg.mkBrush(behind_text(config, 225)))
    box.setColor(font_of(config).color)
    font = font_of(config).font()
    font.setPointSizeF(max(7.0, 0.75 * font.pointSizeF()))
    box.setFont(font)
    box.setParentItem(plot.getViewBox())
    box.setPos(10, 10)
    box.setZValue(60)


def add_note(plot, text, config):
    """Write a grey line at the top of a plot, in the middle, where it stays.

    Args:
        plot (pg.PlotItem): The plot.
        text (str): The text.
        config (dict): The settings of the figure, for the font.
    """
    note = _Note(text, anchor=(0.5, 0), color="#6B7280")
    font = font_of(config).font()
    font.setPointSizeF(max(7.0, 0.72 * font.pointSizeF()))
    note.setFont(font)
    view = plot.getViewBox()
    note.setParentItem(view)
    note.setZValue(60)
    view.sigResized.connect(note.center)
    note.center(view)


class _Note(pg.TextItem):
    """A text in the middle of a plot, whatever its size is."""

    def center(self, view):
        """Move to the middle of the plot."""
        self.setPos(view.width() / 2, 12)
