"""Changing a pyqtgraph figure with a double-click on one of its parts."""

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor

from results.figures.base.bars import edges_of
from results.figures.base.editors import (
    AxisLabelEditorDialog,
    BackgroundEditorDialog,
    TitleEditorDialog,
)
from widget.color_picker import pick_color_hex
from widget.windows import release_window

NEAR = 20
"""How far from a dot or a curve a double-click still means it, in pixels."""


class PlotAdapter:
    """One plot of a drawing area, for the editors that expect a plot widget of its own.

    Args:
        canvas (EditablePlots): The drawing area.
        plot (pg.PlotItem): The plot.
    """

    def __init__(self, canvas, plot):
        self._canvas, self._plot = canvas, plot
        self.custom_axis_labels = {}

    def getPlotItem(self):
        """The plot, as ``pg.PlotWidget`` gives it."""
        return self._plot

    def backgroundBrush(self):
        """The background of the drawing area."""
        return self._canvas.backgroundBrush()

    def setBackground(self, color):
        """Change the background of the drawing area."""
        self._canvas.setBackground(color)


class EditablePlots(pg.GraphicsLayoutWidget):
    """A drawing area in which a double-click changes a text, a colour or the background.

    What the user changes is kept in the settings of the figure, whose node is
    that of the window around the drawing area.
    """

    def plots(self):
        """Every plot that is drawn at the moment."""
        return [item for item in self.scene().items() if isinstance(item, pg.PlotItem)]

    def plot_at(self, place):
        """The plot at a place of the scene, or None between the plots.

        Args:
            place (QPointF): The place.
        """
        return next((plot for plot in self.plots() if _covers(plot, place)), None)

    def _owner_node(self):
        """The node whose settings the figure has, or None."""
        widget = self.parent()
        while widget is not None and not hasattr(getattr(widget, "node", None), "config"):
            widget = widget.parent()
        return widget and widget.node

    def _keep(self, **settings):
        """Keep settings that the user changed, and draw the figure again."""
        node = self._owner_node()
        if node is not None:
            node.config.update(settings)
            QTimer.singleShot(0, node.configuration_changed.emit)

    # ── The double-click ───────────────────────────────────────────────

    def mouseDoubleClickEvent(self, event):
        """Let the user change what is under the mouse."""
        event.accept()
        place = self.mapToScene(event.position().toPoint())
        plot = self.plot_at(place)
        if plot is None:
            return
        side = next((side for side in ("left", "bottom") if _covers(plot.getAxis(side), place)), None)
        if plot.titleLabel.isVisible() and _covers(plot.titleLabel, place):
            self._edit_title(plot)
        elif side is not None:
            self._edit_axis(plot, side)
        elif plot.legend is None or not plot.legend.isVisible() or not _covers(plot.legend, place):
            item = self._colored_at(plot, place)
            if item is not None:
                self._edit_color(item)
            else:
                self._edit_background(plot)

    def _edit_title(self, plot):
        """Let the user change the title of a plot."""
        dialog = TitleEditorDialog(PlotAdapter(self, plot), self.parent(), **getattr(plot, "_title_editor_options", {}))
        if dialog.exec():
            self._keep()
        release_window(dialog)

    def _edit_axis(self, plot, side):
        """Let the user change the name of an axis, and the font of the whole figure."""
        adapter = PlotAdapter(self, plot)
        dialog = AxisLabelEditorDialog(adapter, side, self.parent())
        if dialog.exec():
            chosen = adapter.custom_axis_labels[side]
            self._keep(**{f"font_{part}": chosen[part] for part in ("family", "size", "bold", "italic", "color")})
        release_window(dialog)

    def _edit_background(self, plot):
        """Let the user change the background and the grid."""
        node = self._owner_node()
        dialog = BackgroundEditorDialog(PlotAdapter(self, plot), self.parent())
        for setting in ("show_x_grid", "show_y_grid"):
            getattr(dialog, setting).setChecked(bool(node and node.config.get(setting)))
        if dialog.exec():
            self._keep(bg_color=dialog.bg_color.name(), show_x_grid=dialog.show_x_grid.isChecked(),
                       show_y_grid=dialog.show_y_grid.isChecked())
        release_window(dialog)

    def _edit_color(self, item):
        """Let the user change the colour of a sample, an isotope or a line."""
        node, (setting, key) = self._owner_node(), item.colored_by
        if node is None:
            return
        kept = node.config.get(setting)
        color = pick_color_hex(((kept or {}).get(key) if key else kept) or _color_of(item).name(), self,
                               f"Color of {key}" if key else "Color")
        if color:
            self._keep(**{setting: {**(kept or {}), key: color} if key else color})

    # ── What is under the mouse ────────────────────────────────────────

    def _colored_at(self, plot, place):
        """The item at a place whose colour the user can change, or None.

        Bars and boxes count where they are; dots and curves also near them.
        """
        view = plot.getViewBox()
        value = view.mapSceneToView(place)
        shown = [item for item in reversed(plot.items) if hasattr(item, "colored_by") and item.isVisible()]
        for item in shown:
            if isinstance(item, pg.BarGraphItem) and _bar_covers(item, value):
                return item
        near = {}
        for item in shown:
            if isinstance(item, (pg.ScatterPlotItem, pg.PlotDataItem, pg.PlotCurveItem)):
                x, y = item.getData()[:2]
                if x is not None and len(x):
                    width, height = view.viewPixelSize()
                    near[item] = np.nanmin(np.hypot((np.asarray(x) - value.x()) / width,
                                                    (np.asarray(y) - value.y()) / height))
        closest = min(near, key=near.get, default=None)
        if closest is not None and near[closest] < NEAR:
            return closest
        return next((item for item in self.scene().items(place)
                     if hasattr(item, "colored_by") and item not in near and not isinstance(item, pg.BarGraphItem)), None)


def _covers(item, place):
    """Whether an item is at a place of the scene."""
    return item.mapRectToScene(item.boundingRect()).contains(place)


def _bar_covers(bars, value):
    """Whether one of the bars of an item is at a place of the plot."""
    left, right, bottom, top = edges_of(bars)
    return bool(((left <= value.x()) & (value.x() <= right) & (bottom <= value.y()) & (value.y() <= top)).any())


def _color_of(item):
    """The colour that an item has now."""
    look = item.opts if hasattr(item, "opts") else {}
    if isinstance(item, (pg.PlotDataItem, pg.PlotCurveItem)):
        return pg.mkPen(look.get("pen")).color()
    return pg.mkBrush(look["brush"]).color() if "brush" in look else QColor(item.brush().color())
