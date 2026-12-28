"""Legends of the pyqtgraph figures, whose entries hide what they stand for when they are clicked."""

from dataclasses import dataclass
from functools import partial

import pyqtgraph as pg
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor

from results.figures.base.fonts import font_of
from results.figures.base.grounds import behind_text
from results.figures.base.marks import LINE_STYLES
from widget.plot_text import style_legend

SQUARE, DOT, LINE = "square", "dot", "line"
"""The marks that an entry can have."""


@dataclass(frozen=True)
class Entry:
    """An entry of a legend.

    Attributes:
        name (str): What it is called, which can be HTML.
        color (str): Its colour.
        key (str): What it stands for, such as a sample; given to the action of a click.
        shape (str): Its mark: ``SQUARE``, ``DOT`` or ``LINE``.
        style (str): How a line is drawn, one of ``marks.LINE_STYLES``.
        hidden (bool): Whether the user has hidden what it stands for.
    """

    name: str
    color: str
    key: str = ""
    shape: str = SQUARE
    style: str = "solid"
    hidden: bool = False


def add_legend(plot, config, entries, on_click=None):
    """Add a legend in the upper right corner of a plot, in a box that can be moved.

    Args:
        plot (pg.PlotItem): The plot.
        config (dict): The settings of the figure, for the font.
        entries (Iterable[Entry]): The entries.
        on_click (callable | None): Called with the ``key`` of an entry that is
            clicked.

    Returns:
        FigureLegend: The legend.
    """
    legend = plot.legend = FigureLegend(offset=(-10, 10), pen=pg.mkPen("#CBD5E1"),
                                        brush=pg.mkBrush(behind_text(config, 235)), verSpacing=-2, horSpacing=8)
    legend.layout.setContentsMargins(8, 4, 10, 4)
    legend.setParentItem(plot.getViewBox())
    legend.add_entries(entries, config, on_click)
    return legend


class FigureLegend(pg.LegendItem):
    """A legend whose entries can be clicked."""

    def add_entries(self, entries, config, on_click=None):
        """Add entries, in the font of the figure.

        Args:
            entries (Iterable[Entry]): The entries.
            config (dict): The settings of the figure.
            on_click (callable | None): Called with the ``key`` of an entry
                that is clicked.
        """
        for entry in entries:
            self.addItem(Mark(entry), f"{entry.name} (hidden)" if entry.hidden else entry.name)
            if on_click is not None and entry.key:
                for part in self.items[-1]:
                    part.mouseClickEvent = partial(_click, entry.key, on_click)
        style_legend(self, font_of(config))


class LegendRow(FigureLegend):
    """A legend above the plots of a figure, in as many lines as it needs."""

    GAP = 24
    """Room between two entries, in pixels."""

    def __init__(self):
        super().__init__(frame=False)

    def _addItemToLayout(self, mark, label):
        """Take the mark and the name of an entry; :meth:`fit` gives them their place."""
        mark.setParentItem(self)
        label.setParentItem(self)

    def updateSize(self):
        """Leave the size to :meth:`fit`."""

    def fit(self, width):
        """Write the entries one after the other in lines, in the middle of the figure.

        Args:
            width (float): The width of the drawing area, in pixels.
        """
        lines, end = [[]], 0.0
        for mark, label in self.items:
            needed = mark.width() + 4 + label.minimumWidth()
            if lines[-1] and end + needed > width - 30:
                lines.append([])
                end = 0.0
            lines[-1].append((mark, label, end))
            end += needed + self.GAP
        height = max((label.minimumHeight() for _, label in self.items), default=0) + 2
        for number, line in enumerate(lines):
            if not line:
                continue
            _, last, begin = line[-1]
            left = max(0.0, (width - 20 - begin - 24 - last.minimumWidth()) / 2)
            for mark, label, begin in line:
                mark.setPos(left + begin, number * height + (height - mark.height()) / 2)
                label.setGeometry(left + begin + mark.width() + 4, number * height, label.minimumWidth(), height)
        self.setFixedHeight(len(lines) * height)

    def mouseDragEvent(self, event):
        """Do nothing: the legend stays above the plots."""
        event.ignore()


class Mark(pg.graphicsItems.LegendItem.ItemSample):
    """The mark of an entry, in its colour.

    Args:
        entry (Entry): The entry.
    """

    def __init__(self, entry):
        super().__init__(None)
        self.entry = entry

    def paint(self, painter, *_):
        """Draw the mark, pale when what it stands for is hidden."""
        painter.setRenderHint(painter.RenderHint.Antialiasing)
        color = QColor(self.entry.color)
        color.setAlphaF(0.2 if self.entry.hidden else 1.0)
        if self.entry.shape == LINE:
            painter.setPen(pg.mkPen(color, width=2.5, style=LINE_STYLES.get(self.entry.style)))
            painter.drawLine(QPointF(0, 10), QPointF(20, 10))
            return
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        if self.entry.shape == DOT:
            painter.drawEllipse(QPointF(11, 10), 5.5, 5.5)
        else:
            painter.drawRoundedRect(QRectF(4, 3, 14, 14), 2, 2)

    def mouseClickEvent(self, event):
        """Do nothing: only an entry with an action answers a click."""
        event.ignore()


def _click(key, action, event):
    """Answer a click on an entry with the left button."""
    if event.button() == Qt.MouseButton.LeftButton:
        event.accept()
        action(key)
    else:
        event.ignore()
