"""The transparent grey bands on a plot where the autoblanker had closed the mass."""
from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QTransform

from core.checks.closed import Closed, closed_points
from tools.theme import theme

GREY = {"light": (90, 100, 115, 36), "dark": (205, 210, 220, 34)}
"""Colour of a band, with how opaque it is."""

EDGE = (140, 146, 155, 190)
"""Colour of the edges of a closed time that is left out."""

NAME = "Autoblanker"
"""What stands in the widest band."""


def grey():
    """QColor: The colour of a band in the current theme."""
    return QColor(*GREY["dark" if theme.is_dark else "light"])


class ClosedBands(pg.GraphicsObject):
    """All bands of a plot in one item, so that many of them do not make it slow.

    Args:
        spans (np.ndarray): Start and end of each band, in seconds.
    """

    def __init__(self, spans):
        super().__init__()
        self.spans = spans
        self.setZValue(-20)

    def boundingRect(self):
        """QRectF: All of what the plot shows, because the bands are as high as it."""
        return self.viewRect() or QRectF()

    def viewTransformChanged(self):
        """Follow the zoom."""
        self.prepareGeometryChange()

    def paint(self, painter, *_):
        """Draw the bands that can be seen. A short one is at least a pixel wide."""
        view = self.viewRect()
        first, last = np.searchsorted(self.spans[:, 1], view.left()), np.searchsorted(self.spans[:, 0], view.right())
        if first >= last:
            return
        to_pixels = painter.transform()
        left = np.maximum(self.spans[first:last, 0], view.left())
        right = np.minimum(self.spans[first:last, 1], view.right())
        lefts, rights = left * to_pixels.m11() + to_pixels.dx(), right * to_pixels.m11() + to_pixels.dx()
        rights = np.maximum(rights, lefts + 1.0)
        separate = np.append(True, lefts[1:] > np.maximum.accumulate(rights)[:-1])
        starts = np.flatnonzero(separate)
        lefts, rights = lefts[starts], np.maximum.reduceat(rights, starts)
        top, bottom = sorted(to_pixels.map(QPointF(0, y)).y() for y in (view.top(), view.bottom()))
        painter.save()
        painter.setTransform(QTransform())
        for one, other in zip(lefts, rights):
            painter.fillRect(QRectF(one, top, other - one, bottom - top), grey())
        self._write(painter, lefts, rights, top)
        painter.restore()

    @staticmethod
    def _write(painter, lefts, rights, top):
        """Write what the bands are into the widest one, when there is room."""
        widest = int(np.argmax(rights - lefts))
        font = QFont(painter.font())
        font.setPixelSize(12)
        if rights[widest] - lefts[widest] < QFontMetricsF(font).horizontalAdvance(NAME) + 12:
            return
        painter.setFont(font)
        painter.setPen(QColor(theme.palette.text_secondary))
        painter.drawText(QRectF(lefts[widest], top + 6, rights[widest] - lefts[widest], 18),
                         Qt.AlignmentFlag.AlignHCenter, NAME)


def show_closed(plot, time, signal):
    """Draw the bands of a signal on a plot, and give the ranges that leave them out the same look.

    Args:
        plot (EnhancedPlotWidget): Plot with the signal and with its time
            ranges.
        time (np.ndarray): Time of each point, in seconds.
        signal (np.ndarray): Counts of each point, NaN where it was closed.

    Returns:
        list[tuple[float, float]]: The ranges that leave the closed times out.
    """
    points = closed_points(signal)
    if not len(points):
        return []
    first, last = float(time[0]), float(time[-1])
    step = (last - first) / max(len(time) - 1, 1)
    spans = np.stack((time[points[:, 0]], time[points[:, 1] - 1]), axis=1).astype(float)
    plot.addItem(ClosedBands(spans + (-step / 2, step / 2)), ignoreBounds=True)
    ranges = Closed((), spans, 0.0, (first, last), step, {}).ranges()
    look_closed(plot, ranges)
    return ranges


def look_closed(plot, ranges):
    """Show time ranges of a plot as closed times that are left out: only their dashed edges.

    Args:
        plot (EnhancedPlotWidget): Plot with its time ranges.
        ranges (list[tuple[float, float]]): Those of the closed times.
    """
    for region in plot.exclusion_items():
        if any(np.allclose(region.getRegion(), bounds, rtol=0, atol=1e-6) for bounds in ranges):
            region.setBrush(pg.mkBrush(0, 0, 0, 0))
            region.setHoverBrush(pg.mkBrush(*EDGE[:3], 50))
            for line in region.lines:
                line.setPen(pg.mkPen(EDGE, width=1, style=Qt.PenStyle.DashLine))
