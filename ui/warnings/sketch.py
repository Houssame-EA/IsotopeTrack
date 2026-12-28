"""The small drawing in a warning."""
from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from tools.theme import theme

LIGHT_BLUE = "#4aa8ff"
"""Blue of the warnings on a dark window, where the accent colour is hard to read."""


def blue():
    """str: The colour of the warnings in the current theme."""
    return LIGHT_BLUE if theme.is_dark else theme.palette.accent


MOST_BANDS = 400
"""Grey ranges that are drawn at most; more of them cannot be told apart."""


@dataclass(frozen=True)
class Line:
    """A line of a sketch.

    Attributes:
        xs (tuple[float, ...]): Places from 0 at the left to 1 at the right.
        ys (tuple[float, ...]): Heights from 0 at the bottom to 1 at the top;
            NaN where nothing is known.
        look (str): ``"main"``, ``"thin"``, ``"dashed"`` or ``"dotted"``.
        filled (bool): With a soft colour below it.
        strong (tuple[float, float] | None): The part to point out; the rest
            is fainter.
    """

    xs: tuple
    ys: tuple
    look: str = "main"
    filled: bool = False
    strong: tuple | None = None


@dataclass(frozen=True)
class Sketch:
    """A small drawing without axes.

    Attributes:
        lines (tuple[Line, ...]): Drawn in this order.
        dots (tuple[tuple[float, float], ...]): Points on top of them.
        rings (tuple[tuple[float, float], ...]): Points to point out.
        bands (tuple[tuple[float, float], ...]): Grey ranges, from left to right.
        words (tuple[tuple[float, float, str], ...]): Small texts, with where
            they begin.
        height (int): In pixels.
    """

    lines: tuple = ()
    dots: tuple = ()
    rings: tuple = ()
    bands: tuple = ()
    words: tuple = ()
    height: int = 66


def levels_sketch(levels, inside=None):
    """A background that changes with time, from zero counts at the bottom.

    Args:
        levels (Sequence[float]): Counts, NaN where nothing is known.
        inside (tuple[float, float] | None): The part to point out.

    Returns:
        Sketch: Empty when too little is known.
    """
    known = [level for level in levels if math.isfinite(level)]
    if len(known) < 2 or max(known) <= 0:
        return Sketch()
    last, top = len(levels) - 1, max(known)
    return Sketch((Line(tuple(place / last for place in range(last + 1)),
                        tuple(level / top for level in levels), filled=True, strong=inside),))


def points_sketch(deviations, number, name):
    """How far points are from their line, side by side.

    Args:
        deviations (Sequence[float]): Of each point, −0.3 for 30 % below.
        number (int): The point to point out.
        name (str): Its name.

    Returns:
        Sketch: The line is dashed.
    """
    low, high = min(*deviations, 0.0), max(*deviations, 0.0)
    size = (high - low) or 1.0
    height = lambda value: 0.12 + 0.72 * (value - low) / size
    xs = [0.06 + 0.88 * place / max(len(deviations) - 1, 1) for place in range(len(deviations))]
    points = tuple((x, height(value)) for x, value in zip(xs, deviations))
    x, y = points[number]
    level = height(0.0)
    beside = x + 0.03 if x < 0.75 else x - 0.03 - 0.021 * len(name)
    return Sketch(
        lines=(Line((0.0, 1.0), (level, level), "dashed"), Line((x, x), (level, y), "thin")),
        dots=points, rings=((x, y),), height=84,
        words=((beside, max(y - 0.05, 0.02), name),
               (0.0, level + 0.07 if low < -high else max(level - 0.17, 0.0), "line of the others")))


def closed_sketch(levels, spans, run):
    """A signal over the whole run, with the times in which it was not measured.

    Args:
        levels (Sequence[float]): Highest counts in pieces of the run, NaN
            where nothing was measured.
        spans (Sequence[tuple[float, float]]): Start and end of the closed
            times, in seconds.
        run (tuple[float, float]): Start and end of the run.

    Returns:
        Sketch: The closed times are grey.
    """
    first, last = run
    length = max(last - first, 1e-9)
    top = max((level for level in levels if math.isfinite(level)), default=0.0) or 1.0
    places = [(number + 0.5) / len(levels) for number in range(len(levels))]
    return Sketch(
        lines=(Line(tuple(places), tuple(0.04 + 0.92 * level / top for level in levels), "thin"),),
        bands=tuple(((start - first) / length, (end - first) / length) for start, end in spans[:MOST_BANDS]))


class SketchView(QWidget):
    """Shows a :class:`Sketch`."""

    def __init__(self):
        super().__init__()
        self._sketch = Sketch()

    def show_sketch(self, sketch):
        """Show another one.

        Args:
            sketch (Sketch): The drawing.
        """
        self._sketch = sketch
        self.setFixedHeight(sketch.height)
        self.update()

    def _place(self, x, y):
        room = self.rect().adjusted(5, 5, -5, -3)
        return QPointF(room.left() + room.width() * x, room.bottom() - room.height() * y)

    def paintEvent(self, event):
        """Draw the bands, the lines, the points and the texts."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color, grey = QColor(blue()), QColor(theme.palette.text_secondary)
        for start, end in self._sketch.bands:
            band = QRectF(self._place(start, 1), self._place(end, 0))
            band.setWidth(max(band.width(), 1.5))
            painter.fillRect(band, QColor(150, 150, 150, 80))
        for line in self._sketch.lines:
            self._draw_line(painter, line, color, grey)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        for x, y in self._sketch.dots:
            painter.drawEllipse(self._place(x, y), 2.8, 2.8)
        painter.setPen(QPen(color, 1.8))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for x, y in self._sketch.rings:
            painter.drawEllipse(self._place(x, y), 4.6, 4.6)
        font = QFont(self.font())
        font.setPixelSize(10)
        painter.setFont(font)
        painter.setPen(grey)
        for x, y, text in self._sketch.words:
            painter.drawText(self._place(x, y), text)

    def _draw_line(self, painter, line, color, grey):
        points = [self._place(x, y) for x, y in zip(line.xs, line.ys) if math.isfinite(y)]
        if len(points) < 2:
            return
        path, known = QPainterPath(points[0]), False
        for x, y in zip(line.xs, line.ys):
            if math.isfinite(y):
                (path.lineTo if known or line.filled else path.moveTo)(self._place(x, y))
            known = math.isfinite(y)
        area, soft = QPainterPath(path), QLinearGradient(0, 0, 0, self.height())
        if line.filled:
            bottom = self._place(0, 0).y()
            area.lineTo(points[-1].x(), bottom)
            area.lineTo(points[0].x(), bottom)
            area.closeSubpath()
            for place, strength in ((0, 95), (1, 14)):
                soft.setColorAt(place, QColor(color.red(), color.green(), color.blue(), strength))
            painter.fillPath(area, soft)
        if line.look in ("dashed", "dotted"):
            style = Qt.PenStyle.DashLine if line.look == "dashed" else Qt.PenStyle.DotLine
            painter.strokePath(path, QPen(grey, 1.2, style))
            return
        faint = QColor(color)
        faint.setAlpha(120 if line.strong else 255)
        width = 1.3 if line.look == "thin" else 2.2
        painter.strokePath(path, self._pen(faint, width))
        if line.strong:
            start, end = (self._place(part, 0).x() for part in line.strong)
            painter.save()
            painter.setClipRect(QRectF(start, 0, end - start, self.height()))
            if line.filled:
                painter.fillPath(area, soft)
            painter.strokePath(path, self._pen(color, 2.8))
            painter.restore()

    @staticmethod
    def _pen(color, width):
        return QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
