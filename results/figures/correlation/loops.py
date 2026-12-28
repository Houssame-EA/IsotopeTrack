"""Loops that the user draws around dots of the Correlation figure, each with a line through its dots."""

import logging

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QEvent, QObject, Qt, Signal

_itk_log = logging.getLogger("IsotopeTrack.results.figures.correlation.loops")

LOOP = "#DB2777"
"""The colour of a loop while it is drawn."""


class LoopDrawer(QObject):
    """Turns what the mouse draws on the plots into loops, as long as the user wants to draw them.

    Moving the plots and zooming have to wait until then.

    Args:
        canvas (EnhancedGraphicsLayoutWidget): The drawing area.
    """

    closed = Signal(object, list)
    """The plot, and the corners of a loop that was drawn on it."""

    left = Signal()
    """The user does not want to draw any more loops."""

    def __init__(self, canvas):
        super().__init__(canvas)
        self._canvas = canvas
        self._plot, self._corners, self._line = None, [], None
        self.drawing = False

    def start(self):
        """Let the user draw loops."""
        if not self.drawing:
            self.drawing = True
            self._canvas.viewport().installEventFilter(self)
            self._canvas.installEventFilter(self)
        self._canvas.viewport().setCursor(Qt.CursorShape.CrossCursor)
        self._canvas.setFocus()

    def stop(self):
        """Give the mouse back to the plots."""
        if self.drawing:
            self.drawing = False
            self._drop()
            self._canvas.viewport().removeEventFilter(self)
            self._canvas.removeEventFilter(self)
            self._canvas.viewport().unsetCursor()
            self.left.emit()

    def forget(self):
        """Forget a loop that is not closed yet, because the plots are drawn again."""
        self._plot, self._corners, self._line = None, [], None

    def eventFilter(self, watched, event):
        """Take the mouse and the escape key."""
        kind = event.type()
        if kind == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            self.stop()
            return True
        if watched is not self._canvas.viewport():
            return False
        left = kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease) and (
            event.button() == Qt.MouseButton.LeftButton)
        if left and kind == QEvent.Type.MouseButtonPress:
            self._begin(event.position().toPoint())
        elif kind == QEvent.Type.MouseMove and self._plot is not None:
            self._add(event.position().toPoint())
        elif left and self._plot is not None:
            self._close()
        else:
            return kind == QEvent.Type.MouseButtonDblClick or left
        return True

    def _begin(self, place):
        """Begin a loop in the plot below the mouse."""
        self._drop()
        self._plot = self._canvas.plot_at(self._canvas.mapToScene(place))
        if self._plot is not None:
            self._line = pg.PlotCurveItem(pen=pg.mkPen(LOOP, width=1.6, style=Qt.PenStyle.DashLine))
            self._line.setZValue(30)
            self._plot.addItem(self._line, ignoreBounds=True)
            self._add(place)

    def _add(self, place):
        """Add a corner where the mouse is."""
        point = self._plot.getViewBox().mapSceneToView(self._canvas.mapToScene(place))
        self._corners.append((float(point.x()), float(point.y())))
        self._line.setData(*np.array([*self._corners, self._corners[0]]).T)

    def _close(self):
        """Give the loop to the figure, unless it was only a click."""
        plot, corners = self._plot, self._corners
        self._drop()
        if len(corners) > 2:
            self.closed.emit(plot, corners)

    def _drop(self):
        """Take the loop that is being drawn off the plot."""
        if self._plot is not None:
            self._plot.removeItem(self._line)
        self.forget()


def note(text, **about):
    """Write what the user did in the log of the clicks."""
    from tools.logging_utils import logging_manager
    log = logging_manager.get_user_action_logger()
    if log is not None:
        log.log_action("CLICK", f"Correlation: {text}", about)
