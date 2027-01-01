"""Draw a signal over time, with what was detected in it.

The main window and the Transport Rate windows draw it in the same way. The
plot gives the lines and points the look that the user chose, see
:mod:`widget.plot_look`.
"""
from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor

from core.detection.points import highest_points, integrated_points, peaks_in
from ui.widgets.long_line import LongLine
from utils.contrast import visible_on
from widget.plot_look import make_trace_pen

SIGNAL = (30, 144, 255)
BACKGROUND = (128, 128, 128)
THRESHOLD = (220, 20, 60)
INTEGRATED = QColor(255, 140, 0, 225)
HIGHEST = QColor(46, 204, 113, 240)
"""Colours of the points; darker on a light background, see :func:`utils.contrast.visible_on`."""

FLASH, FLASH_MS = (255, 170, 0, 90), 1500
"""Colour of a part that lights up, and for how long."""

PROBLEM, PROBLEM_MS = (33, 150, 243, 70), 4000
"""The same for what a warning is about."""


def flash(plot, start, end, color=FLASH, duration=FLASH_MS, orientation="vertical"):
    """Make a part of a plot light up for a moment.

    Args:
        plot (pyqtgraph.PlotWidget): The plot.
        start (float): Start of the part, on the axis of the time.
        end (float): Its end.
        color (tuple): Red, green, blue and how opaque.
        duration (int): In milliseconds.
        orientation (str): ``"horizontal"`` for a part between two counts.
    """
    part = pg.LinearRegionItem([start, end], orientation=orientation, movable=False,
                               brush=pg.mkBrush(*color), pen=pg.mkPen(None))
    plot.addItem(part)
    QTimer.singleShot(duration, plot, lambda: plot.removeItem(part))


def show_level(plot, start, end, level, marked=None):
    """Zoom to a part of a run in which the background can be seen well.

    Args:
        plot (pyqtgraph.PlotWidget): The plot.
        start (float): Start of the part, in seconds.
        end (float): End of the part.
        level (float): Highest background there, in counts.
        marked (tuple[float, float] | None): Start and end of what lights up
            for a moment.
    """
    plot.setXRange(start, end, padding=0.01)
    plot.setYRange(0, 2.5 * level + 10, padding=0)
    if marked is not None:
        flash(plot, *marked, PROBLEM, PROBLEM_MS)


def add_line(plot, time, counts, name, color=SIGNAL, style=Qt.PenStyle.SolidLine):
    """Draw a line, without the points in the middle of its straight parts, see :mod:`ui.widgets.long_line`.

    Args:
        plot (EnhancedPlotWidget): Plot to draw on.
        time (np.ndarray): Time of each point, in seconds.
        counts (np.ndarray): Counts of each point.
        name (str): Its name in the legend.
        color: Any colour of pyqtgraph.
        style (Qt.PenStyle): Style of the line.
    """
    bends = np.diff(counts, n=2, append=np.inf, prepend=np.inf) != 0
    plot.addItem(LongLine(x=time[bends], y=counts[bends], pen=make_trace_pen(color, 1, style), name=name,
                          skipFiniteCheck=True, antialias=False))


def add_points(plot, x, y, name, role, brush, size, pen=None, **options):
    """Draw points; nothing when there are none.

    Args:
        plot (EnhancedPlotWidget): Plot to draw on.
        x (np.ndarray): Their times, in seconds.
        y (np.ndarray): Their counts.
        name (str): Their name in the legend.
        role (str): What they are, for the plot's dialogs.
        brush: Their colour, None for no filling. It is made darker or lighter when it cannot be seen
            on the background of the plot.
        size (int): Size in pixels.
        pen (QPen | None): Outline of the points.
        **options: Passed on to ``pyqtgraph.ScatterPlotItem``.

    Returns:
        pg.ScatterPlotItem | None: The points.
    """
    if not len(x):
        return None
    look = _brush_on(brush)
    points = pg.ScatterPlotItem(x=x, y=y, symbol="o", size=size, pen=pg.mkPen(pen), name=name, **look(plot.ground),
                                **options)
    points.by_ground = look
    points._role = role
    plot.addItem(points)
    return points


def fill_points(plot, points, color):
    """Give points a colour that can be seen on the background of the plot, also after another theme.

    Args:
        plot (EnhancedPlotWidget): Their plot.
        points (pg.ScatterPlotItem): The points.
        color: Any colour of pyqtgraph, None for no filling.
    """
    points.by_ground = _brush_on(color)
    points.setBrush(points.by_ground(plot.ground)["brush"])


def _brush_on(color):
    """What gives points a colour that can be seen on a background; None for no filling."""
    return lambda ground: {"brush": pg.mkBrush(None if color is None else visible_on(pg.mkColor(color), ground))}


def add_legend(plot):
    """Give a plot its legend, in the colours of the theme.

    Args:
        plot (EnhancedPlotWidget): Plot to draw on.
    """
    plot.legend = plot.addLegend(offset=(10, 10))
    plot.legend.setParentItem(plot.graphicsItem())
    plot._style_legend(plot.legend)


def draw_detection(plot, time, signal, peaks, background, threshold, name):
    """Draw a signal, its background and threshold, and the points of its peaks.

    Args:
        plot (EnhancedPlotWidget): An empty plot.
        time (np.ndarray): Time of each point, in seconds.
        signal (np.ndarray): Counts of each point.
        peaks (list[dict | None]): Its peaks.
        background (float | np.ndarray): Background, one value or one per point.
        threshold (float | np.ndarray): Detection threshold, likewise.
        name (str): Name of the signal in the legend.
    """
    add_line(plot, time, signal, name)
    for level, label, color in ((background, "Background Level", BACKGROUND),
                                (threshold, "Detection Threshold", THRESHOLD)):
        line = level if np.ndim(level) else np.full(len(time), level, dtype=float)
        add_line(plot, time, line, label, color, Qt.PenStyle.DashLine)

    add_legend(plot)

    peaks = peaks_in(signal, peaks)
    summed = integrated_points(signal, peaks, background, threshold)
    add_points(plot, time[summed], signal[summed], "Integrated points",
               "particle_integration", INTEGRATED, 5)
    highest = highest_points(signal, peaks)
    add_points(plot, time[highest], signal[highest], "Peak Maximum", "peak_maximum", HIGHEST, 9)


def label_plot(plot, title=None, legend_size=None):
    """Label the axes of a plot that was drawn, in the colours of the theme.

    Args:
        plot (EnhancedPlotWidget): The plot.
        title (str | None): A new title; None keeps the one that it has.
        legend_size (int | None): Size of the text in the legend, in points,
            as long as the user did not choose another; None for the usual one.
    """
    plot.usual = {**type(plot).usual, **({"legend_size": legend_size} if legend_size else {})}
    plot.setLabel("left", "Counts")
    plot.setLabel("bottom", "Time (s)")
    if title is not None:
        plot.setTitle(title)
    plot.wear_look()
    plot.setMouseEnabled(x=True, y=True)
