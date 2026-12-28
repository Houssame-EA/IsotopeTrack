"""Dots of the pyqtgraph figures, in one colour or coloured by the amount of an isotope."""

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QLinearGradient

from results.figures.base.axes import FigureAxis, style_axis
from results.figures.base.fonts import font_of
from results.figures.base.palette import give_color
from utils.unit import units

ONLY_SAMPLE = ("single_sample_color",)
"""What the colour of the dots stands for when there is one sample: a setting of its own."""

COLORS = pg.colormap.get("viridis")
"""The colours of the amounts, from the lowest to the highest."""

WITHOUT = "#B4B4B4"
"""The colour of a particle that does not hold the isotope."""


class ColorScale:
    """The colours of the amounts of an isotope, on a logarithmic scale.

    Args:
        amounts (Iterable[numpy.ndarray]): All amounts that are shown; those
            that are not above 0 do not count.

    Attributes:
        low (float): The logarithm of the lowest amount.
        high (float): The logarithm of the highest amount.
    """

    def __init__(self, amounts):
        held = [values[np.isfinite(values) & (values > 0)] for values in map(np.asarray, amounts)]
        held = np.concatenate(held) if held else np.empty(0)
        self.low, self.high = (float(np.log10(end)) for end in (held.min(), held.max())) if len(held) else (0.0, 0.0)

    def __bool__(self):
        """Whether there are different amounts to tell apart."""
        return self.high > self.low

    def brushes(self, amounts, strength):
        """The brush for each amount.

        Args:
            amounts (numpy.ndarray): The amounts.
            strength (float): How strong the colours are, from 0 to 1.
        """
        colors = [QColor(*(int(part) for part in color[:3])) for color in COLORS.getLookupTable(nPts=256)]
        table = np.empty(257, dtype=object)
        for place, color in enumerate([*colors, QColor(WITHOUT)]):
            color.setAlphaF(strength)
            table[place] = pg.mkBrush(color)
        amounts = np.asarray(amounts, dtype=float)
        held = np.isfinite(amounts) & (amounts > 0)
        places = np.full(len(amounts), 256)
        share = (np.log10(amounts[held]) - self.low) / (self.high - self.low)
        places[held] = np.clip(share * 255, 0, 255).astype(int)
        return table[places]


def about_colors(scale, shown, isotope):
    """What the user has to know about the colours of the dots.

    Args:
        scale (ColorScale | None): The colours, or None when there are none.
        shown (Iterable): What is drawn of each sample, with its ``amounts``.
        isotope (str): The isotope that gives the colour.
    """
    if scale is None:
        return ""
    if not scale:
        return f"none of them holds {isotope}"
    without = any((~(mine.amounts > 0)).any() for mine in shown)
    return f"the grey ones hold no {isotope}" if without else ""


def add_points(plot, x, y, config, color, size, amounts=None, scale=None, key=None):
    """Draw a dot for each particle.

    Args:
        plot (pg.PlotItem): The plot.
        x (numpy.ndarray): Where they are on the x axis.
        y (numpy.ndarray): Where they are on the y axis.
        config (dict): The settings of the figure, with its ``marker_alpha``.
        color (str): Their colour, when they are not coloured by an isotope.
        size (float): Their size, in pixels.
        amounts (numpy.ndarray | None): The amount of an isotope in each particle.
        scale (ColorScale | None): The colours of these amounts.
        key (tuple | None): What the colour stands for, such as
            ``("sample", "Soil")``: a double-click on a dot changes it.

    Returns:
        pg.ScatterPlotItem: The dots.
    """
    strength = min(1.0, max(0.0, float(config.get("marker_alpha", 0.7))))
    if amounts is not None and scale:
        line, brush, key = QColor(0, 0, 0, 60), scale.brushes(amounts, strength), None
    else:
        line, fill = QColor(color).darker(160), QColor(color)
        line.setAlphaF(strength)
        fill.setAlphaF(strength)
        brush = pg.mkBrush(fill)
    dots = pg.ScatterPlotItem(x=x, y=y, size=size, pen=pg.mkPen(line, width=0.6), brush=brush)
    if key is not None:
        give_color(dots, *key)
    plot.addItem(dots)
    return dots


class ColorBar(pg.GraphicsWidget):
    """The colours of a scale beside the plots, with the amounts that they stand for.

    Args:
        scale (ColorScale): The scale.
        title (str): What the amounts are of, which can be HTML.
        config (dict): The settings of the figure, for the font.
    """

    WIDTH, GAP = 16, 24

    def __init__(self, scale, title, config):
        super().__init__()
        self._ends = 0.0, 100.0
        self.axis = FigureAxis("right")
        self.axis.setParentItem(self)
        self.axis.setLogMode(True)
        self.axis.setRange(scale.low, scale.high)
        self.axis.setLabel(units.relabel(title), **font_of(config).for_axis())
        style_axis(self.axis, config)
        self.setFixedWidth(self.GAP + self.WIDTH + self.axis.maximumWidth())

    def place(self, top, bottom):
        """Stand beside the plots.

        Args:
            top (float): Where they begin in the scene, in pixels.
            bottom (float): Where they end.
        """
        begin = self.mapFromScene(0, top).y()
        self._ends = begin, max(40.0, bottom - top)
        self.axis.setGeometry(QRectF(self.GAP + self.WIDTH, begin, self.axis.maximumWidth(), self._ends[1]))
        self.setFixedWidth(self.GAP + self.WIDTH + self.axis.maximumWidth())
        self.update()

    def paint(self, painter, *_):
        """Draw the colours."""
        top, height = self._ends
        room = QRectF(self.GAP, top, self.WIDTH, height)
        colors = QLinearGradient(room.bottomLeft(), room.topLeft())
        for share in np.linspace(0, 1, 17):
            colors.setColorAt(float(share), COLORS.map(float(share), mode="qcolor"))
        painter.setPen(pg.mkPen("k"))
        painter.setBrush(colors)
        painter.drawRect(room)
