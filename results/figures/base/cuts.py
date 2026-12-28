"""Leaving parts out of the y axis, so that small and large values can both be read.

The parts stand in the settings of a figure, as ``broken_y_enabled`` and
``broken_y_cuts``; ``cut_box`` has the box where the user types them.
:func:`draw_with_cuts` draws a plot as one panel for each range that is left.
"""

import math
import weakref

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QPainterPath, QPolygonF
from PySide6.QtWidgets import QGraphicsPathItem, QMessageBox

from results.figures.base.bars import BarNumbers, data_ends, edges_of

MARGIN = 0.02
"""How much a panel shows of what is left out next to it, as a part of its own height."""

HEADROOM = {False: 0.08, True: 0.4}
"""How far the uppermost panel goes above the highest value, as a part of its height; more with numbers above the bars."""

MOST_NUMBERS = 6
"""About how many numbers a panel has at most at its axis."""

SEAM = 16
"""Height of the strip between two panels, in pixels."""


def cuts_of(config):
    """The parts of the y axis that are left out; none of a logarithmic one.

    Args:
        config (dict): The settings of the figure.

    Returns:
        list[tuple[float, float]]: Where each part begins and ends, from the
        lowest. One that runs into the part before it is ignored.
    """
    if not config.get("broken_y_enabled") or config.get("log_y"):
        return []
    cuts = []
    for low, high in sorted((float(low), float(high)) for low, high in config.get("broken_y_cuts") or []):
        if high > low > 0 and (not cuts or low > cuts[-1][1]):
            cuts.append((low, high))
    return cuts


# ── Drawing ────────────────────────────────────────────────────────────


class BreakMarks(pg.GraphicsWidget):
    """The strip between two panels, with two slashes where the frame of the plot is interrupted.

    Args:
        panel (pg.PlotItem): One of the two panels.
    """

    def __init__(self, panel):
        super().__init__()
        self._panel = weakref.ref(panel)
        self.setFixedHeight(SEAM)
        panel.getViewBox().sigResized.connect(self._draw_again)

    def _draw_again(self):
        """Draw the slashes at their new place, when the plot has another size."""
        self.update()

    def paint(self, painter, *_):
        """Draw the slashes."""
        panel = self._panel()
        if panel is None:
            return
        view = panel.getViewBox()
        sides = self.mapRectFromItem(view, view.boundingRect())
        painter.setRenderHint(painter.RenderHint.Antialiasing)
        painter.setPen(pg.mkPen(panel.getAxis("left").pen().color(), width=2))
        for side, x in (("left", sides.left()), ("right", sides.right())):
            for shift in (-4, 4) if panel.getAxis(side).isVisible() else ():
                painter.drawLine(QPointF(x + shift - 6, 0.85 * SEAM), QPointF(x + shift + 6, 0.15 * SEAM))


def draw_with_cuts(area, cuts, draw, make_axes, row, column, background="#FFFFFF"):
    """Draw a plot, as one panel for each part of its y axis that is not left out.

    Args:
        area (pg.GraphicsLayoutWidget): Where the plot goes.
        cuts (list[tuple[float, float]]): What is left out, see :func:`cuts_of`.
        draw (callable): ``draw(plot, top)`` draws everything on one panel;
            *top* tells whether it is the uppermost one.
        make_axes (callable): Gives the axes of a new plot.
        row (int): The row of the plot.
        column (int): Its column.
        background (str): The colour behind the plots.

    Returns:
        list[pg.PlotItem]: The plot, or its panels from the lowest.
    """
    if not cuts:
        plot = area.addPlot(row=row, col=column, axisItems=make_axes())
        draw(plot, True)
        return [plot]
    stack = area.addLayout(row=row, col=column)
    stack.setContentsMargins(0, 0, 0, 0)
    stack.layout.setVerticalSpacing(0)
    panels = []
    for place in range(len(cuts) + 1):
        lowest = place == len(cuts)
        panels.insert(0, stack.addPlot(row=2 * place, col=0, axisItems=make_axes()))
        stack.layout.setRowStretchFactor(2 * place, 2 if lowest else 1)
        if not lowest:
            stack.addItem(BreakMarks(panels[0]), row=2 * place + 1, col=0)
    for panel in panels:
        draw(panel, panel is panels[-1])
    _arrange(panels, cuts, background)
    return panels


def _arrange(panels, cuts, background):
    """Let each panel show its part of the axis, with one title, one name and one x axis for all of them."""
    highest, last = (data_ends(panels[0]) or (0, 0))[1], cuts[-1][1]
    room = HEADROOM[any(isinstance(item, BarNumbers) for item in panels[0].items)]
    ranges = _ranges(cuts, highest + room * (highest - last) if highest > last else last * 1.15)
    spacing = panels[0].getAxis("left").tickSpacing(*ranges[0], 200)[0][0]
    for place, (panel, (low, high)) in enumerate(zip(panels, ranges)):
        axis = panel.getAxis("left")
        step = spacing * max(1, math.ceil((high - low) / (spacing * MOST_NUMBERS)))
        axis.setTickSpacing(step, step / 5)
        panel.setYRange(low, high, padding=0)
        panel.setMouseEnabled(x=True, y=False)
        panel.hideButtons()
        if place > 0:
            panel.hideAxis("bottom")
            panel.setXLink(panels[0])
            _write_once(panel)
        if place < len(cuts):
            panel.hideAxis("top")
            _tear_bars(panel, cuts[place], low, background)
        if place != len(cuts) // 2:
            axis.setLabel("")


def _write_once(panel):
    """Hide what is written at the upright lines of a panel, which stands in the lowest one."""
    for item in panel.items:
        if isinstance(item, pg.InfiniteLine) and item.angle == 90 and hasattr(item, "label"):
            item.label.hide()


def _ranges(cuts, top):
    """What each panel shows, from the lowest; a little more than its part where something is left out.

    Args:
        cuts (list[tuple[float, float]]): What is left out.
        top (float): The upper end of the axis.
    """
    ends = [0.0, *(end for cut in cuts for end in cut), top]
    ranges = []
    for low, high in zip(ends[::2], ends[1::2]):
        margin = MARGIN * (high - low)
        ranges.append((low - margin if low else low, high + margin if high < top else high))
    return ranges


def _tops(plot):
    """The upper end of the bars at each place of the x axis.

    Returns:
        dict: ``(left, right)`` → the upper end of the highest bar there.
    """
    tops = {}
    for item in plot.items:
        if isinstance(item, pg.BarGraphItem):
            for left, right, _, top in zip(*edges_of(item)):
                tops[left, right] = max(top, tops.get((left, right), top))
    return tops


def _tear_bars(panel, cut, start, background):
    """End the bars that stop in what is left out with a slanted line, as if they were torn off.

    Args:
        panel (pg.PlotItem): The panel below the part that is left out.
        cut (tuple[float, float]): Where that part begins and ends.
        start (float): The lowest value of the panel.
        background (str): The colour behind the plot.
    """
    low, high = cut
    cover = QPainterPath()
    cover.setFillRule(Qt.FillRule.WindingFill)
    height, xs, ys = low - start, [], []
    end, slant, above = low - 0.1 * height, 0.05 * height, low + 0.1 * height
    for (left, right), top in _tops(panel).items():
        if not low < top < high:
            continue
        margin = 0.03 * (right - left)
        left, right = left - margin, right + margin
        cover.addPolygon(QPolygonF([QPointF(left, end), QPointF(right, end + slant),
                                    QPointF(right, above), QPointF(left, above), QPointF(left, end)]))
        xs += [left, right]
        ys += [end, end + slant]
    if not xs:
        return
    hidden = QGraphicsPathItem(cover)
    hidden.setBrush(pg.mkBrush(background))
    hidden.setPen(pg.mkPen(None))
    hidden.setZValue(10)
    lines = pg.PlotCurveItem(np.array(xs), np.array(ys), pen=pg.mkPen(panel.getAxis("left").pen().color(), width=2),
                             connect="pairs")
    lines.setZValue(11)
    panel.addItem(hidden, ignoreBounds=True)
    panel.addItem(lines, ignoreBounds=True)


# ── What the user has to know ──────────────────────────────────────────


def warn_of_hidden(plots, cuts, parent):
    """Tell the user when a bar, a dot or a box ends in a part that is left out.

    Args:
        plots (Iterable[pg.PlotItem]): The plots.
        cuts (list[tuple[float, float]]): What is left out.
        parent (QWidget): The window of the figure.
    """
    ends = np.array([end for plot in plots for end in _ends(plot)])
    for low, high in cuts:
        if ((ends > low) & (ends < high)).any():
            QMessageBox.warning(parent, "Some Values Fall Inside a Cut", (
                f"Some values are between {low:g} and {high:g}, the part of the y axis that is left out. "
                f"Their bars or dots end at the cut, so they look like {low:g}.\n\n"
                "Leave out another part if their real size has to be seen."))
            return


def _ends(plot):
    """The values at which the bars, the dots and the lines of the boxes of a plot end."""
    yield from _tops(plot).values()
    for item in plot.items:
        if isinstance(item, pg.ScatterPlotItem) or (
                isinstance(item, pg.PlotDataItem) and item.opts.get("connect") == "pairs"):
            values = item.getData()[1]
            yield from values if values is not None else ()
