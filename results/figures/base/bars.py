"""Bars that stand next to each other or on each other, and the numbers above them."""

import math

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF

from results.figures.base.axes import Html, draw_text, power_of_ten
from results.figures.base.fonts import font_of
from results.figures.base.grounds import ink_on
from results.figures.base.palette import give_color
from utils import notation
from utils.unit import units

STRENGTH = 0.85
"""How strong the colour of the bars is, from 0 to 1."""


def add_bars(plot, places, heights, width, color, key=None, base=0.0):
    """Draw bars of one colour.

    Args:
        plot (pg.PlotItem): The plot.
        places (Iterable[float]): The middle of each bar on the x axis.
        heights (Iterable[float]): How high each one is; none is drawn for 0.
        width (float): Their width.
        color (str): Their colour.
        key (tuple | None): What the colour stands for, such as
            ``("sample", "Soil")``: a double-click on a bar changes it.
        base (float | numpy.ndarray): Where each one begins on the y axis.
    """
    places, heights = np.asarray(places, dtype=float), np.asarray(heights, dtype=float)
    there = heights > 0
    fill = QColor(color)
    fill.setAlphaF(STRENGTH)
    bars = pg.BarGraphItem(x=places[there], height=heights[there], width=width,
                           y0=np.broadcast_to(base, heights.shape)[there].astype(float),
                           brush=pg.mkBrush(fill), pen=pg.mkPen("w", width=0.5))
    if key is not None:
        give_color(bars, *key)
    plot.addItem(bars)


def edges_of(bars):
    """Where the bars of an item are.

    Args:
        bars (pg.BarGraphItem): The item.

    Returns:
        list[numpy.ndarray]: The left, right, lower and upper end of each bar.
    """
    middle, width, start, height = (np.asarray(bars.opts.get(name) if bars.opts.get(name) is not None else 0.0,
                                               dtype=float) for name in ("x", "width", "y0", "height"))
    return np.broadcast_arrays(middle - width / 2, middle + width / 2, np.minimum(start, start + height),
                               np.maximum(start, start + height))


def data_ends(plot):
    """The lowest and the highest value that a plot shows, or None when it is empty.

    The room for the numbers above bars does not count.
    """
    view = plot.getViewBox()
    ends = view.childrenBounds(items=[item for item in view.addedItems if not isinstance(item, BarNumbers)])[1]
    return ends if ends is not None and all(map(math.isfinite, ends)) else None


def number_text(number, per_ml):
    """A number above a bar: a count, or particles per mL with a power of ten."""
    decimals = units.current.scientific_decimals("counts") if notation.is_scientific() else 2
    return Html(power_of_ten(number, decimals)) if per_ml else f"{number:.0f}"


class BarNumbers(pg.GraphicsObject):
    """Numbers above bars.

    They are turned by 90° when the bars are narrow, and left out when the bars
    are too narrow for that too, until the user makes the plot larger.

    Args:
        places (numpy.ndarray): The middle of each bar on the x axis.
        tops (numpy.ndarray): The upper end of each bar on the y axis.
        texts (list[str]): The numbers, which can be ``axes.Html``.
        width (float | numpy.ndarray): The room for each number on the x axis.
        config (dict): The settings of the figure, for the font.
    """

    COLOR = "#374151"

    def __init__(self, places, tops, texts, width, config):
        super().__init__()
        self._places, self._tops, self._texts = places, tops, texts
        self._widths = np.broadcast_to(width, places.shape)
        self._color, self._font = ink_on(config, self.COLOR), font_of(config).font()
        self._font.setPointSizeF(max(7.0, 0.72 * self._font.pointSizeF()))
        metrics = QFontMetricsF(self._font)
        self._high = metrics.height()
        self._wide = max((metrics.horizontalAdvance(text) for text in texts), default=0) + 4
        self.setZValue(4)

    def boundingRect(self):
        """Where the numbers are, on the axes."""
        if not len(self._places):
            return QRectF()
        left, right = (self._places - self._widths / 2).min(), (self._places + self._widths / 2).max()
        return QRectF(left, self._tops.min(), right - left, max(np.ptp(self._tops), 1e-9) * 1.5)

    def dataBounds(self, axis, frac=1.0, orthoRange=None):
        """The ends of the bars, as pyqtgraph asks for them."""
        if axis == 0 or not len(self._tops):
            return None, None
        return float(self._tops.min()), float(self._tops.max())

    def pixelPadding(self):
        """The room above the highest bar, in pixels."""
        return self._wide if (self._rooms() < self._wide).any() else self._high

    def _rooms(self):
        """The room for each number, in pixels."""
        view = self.getViewBox()
        if view is None:
            return np.zeros(len(self._places))
        return self._widths * view.width() / max(np.ptp(view.viewRange()[0]), 1e-9)

    def paint(self, painter, *_):
        """Write the numbers."""
        to_pixels = painter.transform()
        painter.resetTransform()
        painter.setRenderHint(painter.RenderHint.TextAntialiasing)
        painter.setFont(self._font)
        painter.setPen(self._color)
        lowest, highest = self.getViewBox().viewRange()[1]
        for place, top, text, room in zip(self._places, self._tops, self._texts, self._rooms()):
            turned = self._wide > room
            if not lowest <= top <= highest or (turned and self._high * 0.8 > room):
                continue
            end = to_pixels.map(QPointF(place, top))
            painter.save()
            painter.translate(end.x(), end.y() - 3)
            if turned:
                painter.rotate(-90)
            where = QRectF(0, -self._high / 2, self._wide, self._high) if turned else QRectF(
                -self._wide / 2, -self._high, self._wide, self._high)
            side = Qt.AlignmentFlag.AlignLeft if turned else Qt.AlignmentFlag.AlignHCenter
            draw_text(painter, where, side | Qt.AlignmentFlag.AlignVCenter, text)
            painter.restore()
