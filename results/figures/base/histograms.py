"""Histograms of the pyqtgraph figures: bars, their numbers and a curve over them."""

import logging

import numpy as np
import pyqtgraph as pg
from PySide6.QtGui import QColor
from scipy import stats

from results.figures.base.bars import BarNumbers
from results.figures.base.palette import give_color

_itk_log = logging.getLogger("IsotopeTrack.results.figures.base.histograms")

SMOOTH, LOG_NORMAL, NORMAL = "Kernel Density", "Log-Normal Fit", "Normal Fit"
"""The curves that can be drawn over a histogram."""


def add_bars(plot, values, edges, config, color, key=None, factor=1.0, gap=0.0, border=None):
    """Draw how many values there are in each bin.

    Args:
        plot (pg.PlotItem): The plot.
        values (numpy.ndarray): The values as they stand on the axis.
        edges (numpy.ndarray): The edges of the bins, on the same axis.
        config (dict): The settings of the figure.
        color (str): Colour of the bars.
        key (tuple | None): What the colour stands for, such as
            ``("sample", "Soil")``: a double-click on a bar changes it.
        factor (float): What one value counts for, such as particles per mL.
        gap (float): The part of a bin that is left empty.
        border (QPen | None): The line around the bars.

    Returns:
        numpy.ndarray: The height of each bar, before any logarithm.
    """
    heights = np.histogram(values, bins=edges)[0].astype(float) * factor
    full = heights > 0
    fill = QColor(color)
    fill.setAlphaF(min(1.0, max(0.0, float(config.get("alpha", 0.7)))))
    bars = pg.BarGraphItem(x=((edges[:-1] + edges[1:]) / 2)[full], height=on_count_axis(heights, config)[full],
                           width=np.diff(edges)[full] * (1 - gap), brush=pg.mkBrush(fill),
                           pen=border or pg.mkPen("w", width=0.5))
    if key is not None:
        give_color(bars, *key)
    plot.addItem(bars)
    plot.getViewBox().setLimits(yMin=0)
    if config.get("show_values", False) and full.any():
        plot.addItem(BarNumbers(((edges[:-1] + edges[1:]) / 2)[full], on_count_axis(heights, config)[full],
                                [f"{height:.0f}" for height in heights[full]], np.diff(edges)[full], config))
    return heights


def on_count_axis(heights, config):
    """Where numbers of particles stand on the y axis, which can be logarithmic."""
    return np.log10(heights + 1) if config.get("log_y", False) else heights


def can_have_curve(values):
    """Why some values cannot have a curve, or an empty text when they can.

    Args:
        values (numpy.ndarray): The values as they stand on the axis.
    """
    if len(values) <= 5:
        return "too few points"
    if not np.isfinite(values).all():
        return "values that are not numbers"
    return "" if np.ptp(values) > 0 else "all values are the same"


def add_curve(plot, values, edges, config, factor=1.0, points=300, color=None):
    """Draw a curve over a histogram, as high as the histogram is.

    Args:
        plot (pg.PlotItem): The plot.
        values (numpy.ndarray): The values as they stand on the axis.
        edges (numpy.ndarray): The edges of the bins, on the same axis.
        config (dict): The settings of the figure, with its ``curve_type``.
        factor (float): What one value counts for, such as particles per mL.
        points (int): How many points the curve has.
        color (str | None): Its colour, or None for the one that the user chose.

    Returns:
        str: Why there is no curve, or an empty text.
    """
    problem = can_have_curve(values)
    if problem:
        return problem
    around = 0.1 * np.ptp(values)
    x = np.linspace(values.min() - around, values.max() + around, points)
    kind = config.get("curve_type", SMOOTH)
    try:
        if kind == LOG_NORMAL and (values > 0).all():
            shape, start, scale = stats.lognorm.fit(values, floc=0)
            y = stats.lognorm.pdf(x, shape, start, scale)
        elif kind == NORMAL:
            y = stats.norm.pdf(x, *stats.norm.fit(values))
        else:
            y = stats.gaussian_kde(values)(x)
    except (ValueError, np.linalg.LinAlgError) as error:
        _itk_log.warning("No %s: %s", kind, error)
        return "the curve could not be fitted"
    width = np.interp(x, (edges[:-1] + edges[1:]) / 2, np.diff(edges))
    y = on_count_axis(y * len(values) * factor * width, config)
    if not np.isfinite(y).all():
        return "the curve could not be fitted"
    curve = pg.PlotDataItem(x=x, y=y, pen=pg.mkPen(color or config.get("curve_color", "#2C3E50"), width=2.5))
    curve.setZValue(3)
    if color is None:
        give_color(curve, "curve_color")
    plot.addItem(curve)
    return ""
