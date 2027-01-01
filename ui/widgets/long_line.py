"""A line of very many points that draws only what the screen can show."""
from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from pyqtgraph.debug import warnOnException

FEW = 4
"""Points per column of pixels up to which a line is drawn as it is."""


class LongLine(pg.PlotCurveItem):
    """A line whose x never goes back, such as a signal over time.

    It holds all its points, for everything that reads them, such as an export
    of the data or a click on the line. Where many points fall into one column
    of pixels, the first, the lowest, the highest and the last one give the
    same picture as all of them. So no peak is lost, and zooming in shows every
    point. An exported picture is drawn from all points.
    """

    _whole = None, None
    """All points that the last picture was made of."""
    _in_order = False
    """Whether their x never goes back; otherwise all of them are drawn."""
    _part = None
    """What the last picture shows, see :meth:`_part_in_view`."""
    _shown = None, None
    """The points that were drawn for it."""

    @warnOnException
    def paint(self, painter, option, widget):
        """Draw the part that is in view, see :class:`pyqtgraph.PlotCurveItem`."""
        whole = self.xData, self.yData
        if whole[0] is None or not len(whole[0]):
            return
        other = whole[0] is not self._whole[0] or whole[1] is not self._whole[1]
        if other:
            self._whole, self._in_order = whole, bool((np.diff(whole[0]) >= 0).all())
        part = self._part_in_view(painter)
        if other or part != self._part:
            self._part, self._shown = part, self._points_of(part)
            self.path = self.fillPath = self._fillPathList = self._mouseShape = None
            self._lineSegmentsRendered = False
        self.xData, self.yData = self._shown
        try:
            super().paint(painter, option, widget)
        finally:
            self.xData, self.yData = whole

    def _part_in_view(self, painter):
        """Which points can be seen.

        Returns:
            tuple[int, int, tuple | None] | None: The first one, the one after
            the last, and when there are more points than the screen can show,
            the pixels for one unit of x and the pixel of x = 0. None for all
            points.
        """
        if not self._in_order or self._exportOpts is not False:
            return None
        (start, end), place = self.getViewBox().viewRange()[0], painter.deviceTransform()
        first, after = np.searchsorted(self.xData, (start, end))
        first, after = max(int(first) - 1, 0), min(int(after) + 1, len(self.xData))
        many = after - first > FEW * (end - start) * place.m11() > 0
        return first, after, (place.m11(), place.dx()) if many else None

    def _points_of(self, part):
        """The points to draw for what :meth:`_part_in_view` gives."""
        if part is None:
            return self._whole
        first, after, pixels = part
        x, y = (values[first:after] for values in self._whole)
        return (x, y) if pixels is None else columns_of(x, y, *pixels)


def columns_of(x, y, pixels, zero=0.0):
    """The points that give the same picture of a line as all of its points.

    Args:
        x (np.ndarray): Place of each point, which never goes back.
        y (np.ndarray): Its height; NaN where the line has a gap.
        pixels (float): Pixels for one unit of x.
        zero (float): The pixel of x = 0.

    Returns:
        tuple[np.ndarray, np.ndarray]: At most four points for each column: the
        first one, the lowest, the highest and the last one.
    """
    left, right = np.floor(pixels * x[[0, -1]] + zero)
    edges = (np.arange(left, right + 1) - zero) / pixels
    starts = np.unique(np.searchsorted(x, edges))
    starts = starts[starts < len(x)]
    if not len(starts) or starts[0]:
        starts = np.concatenate(([0], starts))
    last = np.append(starts[1:], len(x)) - 1
    middle = (x[starts] + x[last]) / 2
    heights = (y[starts], np.fmin.reduceat(y, starts), np.fmax.reduceat(y, starts), y[last])
    return np.column_stack((x[starts], middle, middle, x[last])).ravel(), np.column_stack(heights).ravel()
