"""The canvas of the Matplotlib figures, on which the plots can be moved and zoomed in."""

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from PySide6.QtCore import QRect, Signal
from PySide6.QtWidgets import QWidget

from results.figures.base.matplotlib_zoom import RectangleZoom


class MplDraggableCanvas(FigureCanvasQTAgg):
    """A canvas on which the mouse moves the plots, or zooms in.

    - In the mode "Cursor" a plot follows the mouse while the left button is
      held. A middle-click puts all plots back.
    - In the mode "Zoom" the user draws the part of a plot to see, with
      ``zoom``.
    """

    reset = Signal()
    """The plots are to be laid out again, after "Reset layout" or a middle-click."""

    def __init__(self, figure, parent=None):
        """Make the canvas.

        Args:
            figure (matplotlib.figure.Figure): The figure.
            parent (QWidget | None): Parent widget.
        """
        super().__init__(figure)
        if parent:
            self.setParent(parent)
        self.moved = False
        self.own_drag = []
        self.zoom = RectangleZoom()
        self._ranges = {}
        self._mode = "Cursor"
        self._held = None
        self.mpl_connect("button_press_event", self._press)
        self.mpl_connect("motion_notify_event", self._move)
        self.mpl_connect("button_release_event", self._release)

    # ── What the mouse does ────────────────────────────────────────────

    def set_mouse_mode(self, mode):
        """Let the mouse move the plots, or zoom in.

        Args:
            mode (str): ``"Cursor"`` or ``"Zoom"``.
        """
        self._mode, self._held = mode, None
        self.zoom.stop()

    def mouse_mode(self):
        """What the mouse does, ``"Cursor"`` or ``"Zoom"``."""
        return self._mode

    def _press(self, event):
        """Take hold of a plot, or begin to draw the part to zoom into.

        A text that can be moved on its own does not take its plot along.
        """
        if self._mode == "Zoom":
            self.zoom.start(event)
        elif event.button == 1 and event.inaxes and not any(text.contains(event)[0] for text in self.own_drag):
            self._held = event.inaxes, event.inaxes.get_position(), (event.x, event.y)

    def _move(self, event):
        """Let the plot follow the mouse, or the part to zoom into."""
        if self._mode == "Zoom":
            self.zoom.follow(event)
        elif self._held is not None:
            axes, place, (x, y) = self._held
            width, height = self.figure.bbox.size
            axes.set_position((place.x0 + (event.x - x) / width, place.y0 + (event.y - y) / height,
                               place.width, place.height))
            self.moved = True
            self.draw_idle()

    def _release(self, event):
        """Let go of the plot, or zoom in."""
        self._held = None
        if self._mode == "Zoom":
            self.zoom.finish(event)
        elif event.button == 2:
            self.reset_layout()

    # ── The usual layout ───────────────────────────────────────────────

    def snapshot_positions(self):
        """Keep the ranges of all axes, after the figure was drawn, for :meth:`reset_layout`."""
        self.moved, self._held = False, None
        self._ranges = {axes: (axes.get_xlim(), axes.get_ylim()) for axes in self.figure.get_axes()}

    def reset_layout(self):
        """Put moved plots back and show the whole range of their axes again."""
        for axes, (x, y) in self._ranges.items():
            axes.set(xlim=x, ylim=y)
        self.moved = False
        self.reset.emit()

    # ── Qt ─────────────────────────────────────────────────────────────

    def showEvent(self, event):
        """Show the canvas.

        Matplotlib asks for the window of the canvas here. Qt can answer with
        a layout item, which does not have what Matplotlib needs, for a window
        that belongs to the results canvas. Then the events of the window are
        not followed, which a figure window does not need.
        """
        try:
            super().showEvent(event)
        except AttributeError:
            pass

    def resizeEvent(self, event):
        """Let the figure fill the canvas to its last pixel.

        Matplotlib cuts the size to whole pixels, so that a width that comes
        out as 987.999… would leave a column of the canvas unpainted.
        """
        super().resizeEvent(event)
        width, height = self.figure.get_size_inches()
        self.figure.set_size_inches(width + 1e-6, height + 1e-6, forward=False)


class CanvasFrame(QWidget):
    """Holds the canvas of a figure.

    The figure fills the frame, or has the size in inches that the user typed;
    then it is shown whole, as large as it fits.
    """

    def __init__(self, canvas, parent=None):
        """Take a canvas in.

        Args:
            canvas (MplDraggableCanvas): The canvas.
            parent (QWidget | None): Parent widget.
        """
        super().__init__(parent)
        self._canvas = canvas
        self._dpi = canvas.figure.dpi / canvas.device_pixel_ratio
        self._inches = None
        canvas.setParent(self)

    def sizeHint(self):
        """The size of the figure as it was made."""
        return self._canvas.sizeHint()

    def set_inches(self, inches):
        """Give the figure a size.

        Args:
            inches (tuple | None): Its width and height, or None to fill the frame.
        """
        if inches != self._inches:
            self._inches = inches
            self.fit()

    def fit(self):
        """Put the canvas in its place, with the resolution that belongs to it."""
        place, dpi = self.rect(), self._dpi
        if self._inches is not None:
            width, height = self._inches
            dpi = max(10.0, min(self.width() / width, self.height() / height))
            place = QRect(0, 0, round(width * dpi), round(height * dpi))
            place.moveCenter(self.rect().center())
        figure = self._canvas.figure
        figure.set_dpi(dpi * self._canvas.device_pixel_ratio)
        figure.set_size_inches(place.width() / dpi, place.height() / dpi)
        self._canvas.setGeometry(place)

    def resizeEvent(self, event):
        """Fit the figure into the new size."""
        super().resizeEvent(event)
        self.fit()
