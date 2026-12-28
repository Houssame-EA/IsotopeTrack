"""Shapes that show how values are spread along the y axis: boxes, violins, clouds of dots and bars."""

from dataclasses import dataclass

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QPainterPath, QPolygonF
from PySide6.QtWidgets import QGraphicsPathItem
from scipy.stats import gaussian_kde

from results.figures.base.grounds import ink_on
from results.figures.base.palette import give_color

BOX = "Box Plot (Traditional)"
VIOLIN = "Violin Plot"
BOX_ON_VIOLIN = "Box + Violin (Overlay)"
DOTS = "Strip Plot (Dots)"
HALVES = "Half Violin + Half Box"
NOTCHED = "Notched Box Plot"
BAR = "Bar Plot with Error Bars"

INK = "#1F2937"
"""Colour of the median, the whiskers and the error bars."""


@dataclass(frozen=True)
class Values:
    """The values that one shape shows, and where and how it is drawn.

    Attributes:
        place (float): The middle of the shape on the x axis.
        width (float): Its width.
        values (numpy.ndarray): The values as they stand on the y axis.
        color (str): Its colour.
        key (tuple): What the colour stands for, such as ``("sample", "Soil")``:
            a double-click on the shape changes it.
        base (float): Where a bar begins on the y axis.
    """

    place: float
    width: float
    values: np.ndarray
    color: str
    key: tuple = ()
    base: float = 0.0

    def quartiles(self):
        """The first quartile, the median and the third quartile."""
        return tuple(np.percentile(self.values, [25, 50, 75]))


class Surface(QGraphicsPathItem):
    """A coloured surface. The line around it, whose width is in pixels, does not count for its size."""

    def dataBounds(self, axis, frac=1.0, orthoRange=None):
        """Where it begins and ends on the x axis (0) or the y axis (1), as pyqtgraph asks for it."""
        around = self.path().boundingRect()
        return (around.left(), around.right()) if axis == 0 else (around.top(), around.bottom())


class Marks:
    """Collects what the shapes of one plot are made of and adds it in one go.

    Every item of a plot makes the next one slower to add, and each shape has
    several lines and points. That is why all lines that look the same are one
    item, and all points too. Only the coloured bodies are items of their own,
    since each can get another colour.
    """

    def __init__(self, plot, config=None):
        """Start without any mark.

        Args:
            plot (pg.PlotItem): The plot that :meth:`flush` adds the marks to.
            config (dict | None): The settings of the figure, for its background.
        """
        self._plot, self._ink = plot, ink_on(config, INK).name()
        self._bodies, self._lines, self._points = [], {}, {}

    def add_body(self, points, shape, strength, width=1.2):
        """Add a coloured surface.

        Args:
            points (Iterable): The corners of the surface, ``(x, y)``.
            shape (Values): What it is part of, for the colour.
            strength (float): How strong the colour is, from 0 to 1.
            width (float): Width of the line around it, in pixels.
        """
        path = QPainterPath()
        path.addPolygon(QPolygonF([QPointF(float(x), float(y)) for x, y in points]))
        path.closeSubpath()
        body = Surface(path)
        fill = QColor(shape.color)
        fill.setAlphaF(min(1.0, max(0.0, strength)))
        body.setBrush(pg.mkBrush(fill))
        body.setPen(pg.mkPen(QColor(shape.color).darker(140), width=width))
        if shape.key:
            give_color(body, *shape.key)
        self._bodies.append(body)

    def add_line(self, x, y, width=1.5):
        """Add a straight line; one with an end that is not a number is left out.

        Args:
            x (tuple[float, float]): Where it begins and ends on the x axis.
            y (tuple[float, float]): The same on the y axis.
            width (float): Its width, in pixels.
        """
        if np.isfinite(x).all() and np.isfinite(y).all():
            xs, ys = self._lines.setdefault((self._ink, width), ([], []))
            xs.extend(x)
            ys.extend(y)

    def add_points(self, x, y, shape, size=5, strength=0.55, key=()):
        """Add dots in the colour of a shape.

        Args:
            x (Iterable[float]): Where they are on the x axis.
            y (Iterable[float]): Where they are on the y axis.
            shape (Values): What they are part of, for the colour.
            size (float): Their size, in pixels.
            strength (float): How strong the colour is, from 0 to 1.
            key (tuple): What the colour stands for, when a double-click on a
                dot changes it.
        """
        color = QColor(shape.color).darker(125)
        color.setAlphaF(min(1.0, max(0.0, strength)))
        xs, ys = self._points.setdefault((color.getRgb(), "o", size, key), ([], []))
        xs.extend(x)
        ys.extend(y)

    def add_mean(self, x, y):
        """Add the mark at a mean."""
        xs, ys = self._points.setdefault(((255, 255, 255), "d", 10, ()), ([], []))
        xs.append(x)
        ys.append(y)

    def flush(self):
        """Add everything to the plot: the surfaces, the dots, the lines and at last the means."""
        for body in self._bodies:
            self._plot.addItem(body)
        means = []
        for (color, symbol, size, key), (xs, ys) in self._points.items():
            mean = symbol == "d"
            dots = pg.ScatterPlotItem(x=xs, y=ys, symbol=symbol, size=size, brush=pg.mkBrush(color),
                                      pen=pg.mkPen(INK, width=1.4) if mean else None)
            if key:
                give_color(dots, *key)
            if mean:
                means.append(dots)
            else:
                self._plot.addItem(dots)
        for (color, width), (xs, ys) in self._lines.items():
            line = pg.PlotDataItem(np.array(xs, dtype=float), np.array(ys, dtype=float), connect="pairs",
                                   pen=pg.mkPen(color, width=width))
            self._plot.addItem(line)
        for dots in means:
            self._plot.addItem(dots)
        self._bodies, self._lines, self._points = [], {}, {}


# ── The parts of the shapes ────────────────────────────────────────────


def _outline(shape, config):
    """How wide a violin is at each height.

    Returns:
        tuple[numpy.ndarray, numpy.ndarray]: The heights and half of the width
        there; nothing when all values are the same.
    """
    low, high = shape.values.min(), shape.values.max()
    if not high > low:
        return np.empty(0), np.empty(0)
    around = 0.1 * (high - low)
    heights = np.linspace(low - around, high + around, 100)
    density = gaussian_kde(shape.values, bw_method=config.get("violin_bandwidth", 0.2))(heights)
    return heights, density / density.max() * shape.width / 2


def _whiskers(marks, shape, config, width):
    """Draw the lines from the box to the last usual values, and the values beyond them."""
    low, _, high = shape.quartiles()
    reach = 1.5 * (high - low)
    ends = max(low - reach, shape.values.min()), min(high + reach, shape.values.max())
    for start, end in zip((low, high), ends):
        marks.add_line((shape.place, shape.place), (start, end))
        marks.add_line((shape.place - 0.15 * width, shape.place + 0.15 * width), (end, end))
    beyond = shape.values[(shape.values < low - reach) | (shape.values > high + reach)]
    if config.get("show_outliers", True) and len(beyond):
        marks.add_points([shape.place] * len(beyond), beyond, shape)


def _middle(marks, shape, config, left, right):
    """Draw the line at the median and the mark at the mean."""
    if config.get("show_median", True):
        median = shape.quartiles()[1]
        marks.add_line((left, right), (median, median), width=2.5)
    if config.get("show_mean", True):
        marks.add_mean((left + right) / 2, float(np.mean(shape.values)))


def _rectangle(left, right, low, high):
    return (left, low), (right, low), (right, high), (left, high)


# ── The shapes ─────────────────────────────────────────────────────────


def _draw_box(marks, shape, config, part=1.0):
    """A box from the first to the third quartile, with whiskers."""
    half = shape.width * part / 2
    low, _, high = shape.quartiles()
    marks.add_body(_rectangle(shape.place - half, shape.place + half, low, high), shape, config.get("alpha", 0.7))
    _whiskers(marks, shape, config, 2 * half)
    _middle(marks, shape, config, shape.place - half, shape.place + half)


def _draw_violin(marks, shape, config, strength=0.6, inside=True):
    """A violin: the more values there are at a height, the wider it is."""
    heights, half = _outline(shape, config)
    if not len(heights):
        _draw_box(marks, shape, config)
        return
    marks.add_body([*zip(shape.place - half, heights), *zip((shape.place + half)[::-1], heights[::-1])], shape,
                   strength * config.get("alpha", 0.7))
    if inside:
        low, _, high = shape.quartiles()
        for quartile in (low, high):
            marks.add_line((shape.place - shape.width / 6, shape.place + shape.width / 6), (quartile, quartile))
        _middle(marks, shape, config, shape.place - shape.width / 4, shape.place + shape.width / 4)


def _draw_box_on_violin(marks, shape, config):
    """A narrow box on a pale violin."""
    _draw_violin(marks, shape, config, strength=0.4, inside=False)
    _draw_box(marks, shape, config, part=0.3)


def _draw_dots(marks, shape, config):
    """A dot for each value, moved to the side a little so that they do not hide each other."""
    reach = config.get("strip_jitter", 0.2) * shape.width / 0.8
    beside = np.random.default_rng(42).uniform(-reach, reach, len(shape.values))
    marks.add_points(shape.place + beside, shape.values, shape, size=6, strength=config.get("alpha", 0.7),
                     key=shape.key)
    _middle(marks, shape, config, shape.place - shape.width / 2, shape.place + shape.width / 2)


def _draw_halves(marks, shape, config):
    """Half of a violin beside half of a box."""
    heights, half = _outline(shape, config)
    if len(heights):
        marks.add_body([(shape.place, heights[0]), *zip(shape.place - half, heights), (shape.place, heights[-1])],
                       shape, 0.5 * config.get("alpha", 0.7))
    low, _, high = shape.quartiles()
    right = shape.place + shape.width / 2
    marks.add_body(_rectangle(shape.place, right, low, high), shape, config.get("alpha", 0.7))
    _middle(marks, shape, config, shape.place, right)


def _draw_notched_box(marks, shape, config):
    """A box that is narrow where the median probably is: medians differ when the notches do not overlap."""
    low, median, high = shape.quartiles()
    notch = 1.57 * (high - low) / np.sqrt(len(shape.values))
    left, right, near = shape.place - shape.width / 2, shape.place + shape.width / 2, 0.15 * shape.width
    marks.add_body([(left, low), (right, low), (right, median - notch), (shape.place + near, median),
                    (right, median + notch), (right, high), (left, high), (left, median + notch),
                    (shape.place - near, median), (left, median - notch)], shape, config.get("alpha", 0.7))
    _whiskers(marks, shape, config, shape.width)
    _middle(marks, shape, config, shape.place - near, shape.place + near)


def _draw_bar(marks, shape, config):
    """A bar up to the mean, with the standard error of the mean."""
    mean = float(np.mean(shape.values))
    error = float(np.std(shape.values)) / np.sqrt(len(shape.values))
    marks.add_body(_rectangle(shape.place - shape.width / 2, shape.place + shape.width / 2, shape.base, mean), shape,
                   config.get("alpha", 0.7))
    ends = max(mean - error, shape.base), mean + error
    marks.add_line((shape.place, shape.place), ends)
    for end in ends:
        marks.add_line((shape.place - 0.15 * shape.width, shape.place + 0.15 * shape.width), (end, end))


SHAPES = {
    BOX: _draw_box,
    VIOLIN: _draw_violin,
    BOX_ON_VIOLIN: _draw_box_on_violin,
    DOTS: _draw_dots,
    HALVES: _draw_halves,
    NOTCHED: _draw_notched_box,
    BAR: _draw_bar,
}
"""The shapes by their name in the settings and in the project files."""


def draw_shapes(plot, shapes, config):
    """Draw the shape that the user chose for each group of values.

    Args:
        plot (pg.PlotItem): The plot.
        shapes (Iterable[Values]): The groups of values, each with two or more.
        config (dict): The settings of the figure: ``plot_shape``,
            ``alpha``, ``show_mean``, ``show_median``, ``show_outliers``,
            ``violin_bandwidth`` and ``strip_jitter``.
    """
    draw = SHAPES.get(config.get("plot_shape"), _draw_box)
    marks = Marks(plot, config)
    for shape in shapes:
        draw(marks, shape, config)
    marks.flush()
