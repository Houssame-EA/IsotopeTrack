"""The window of a figure that is drawn with Matplotlib."""

import logging
import math

from matplotlib.figure import Figure
from PySide6.QtCore import Qt, QTimer

from results.figures.base.export import export_figure
from results.figures.base.matplotlib_canvas import CanvasFrame, MplDraggableCanvas
from results.figures.base.window import FigureWindow

_itk_log = logging.getLogger("IsotopeTrack.results.figures.base.matplotlib_window")


class MatplotlibWindow(FigureWindow):
    """A figure window whose ``figure`` is drawn with Matplotlib on its ``canvas``.

    The plots can be dragged. :meth:`_draw` adds them to the empty figure and
    returns False when there is nothing to show; :meth:`_lay_out` then finds
    the room for their labels, and again when the window gets another size.
    """

    FIGURE_SIZE = (14, 8)
    """Width and height in inches."""

    DPI = 120

    RESET_HINT = "Reset subplot positions (or middle-click)"

    def _build(self):
        super()._build()
        self._empty = True
        self._resized = QTimer(self)
        self._resized.setSingleShot(True)
        self._resized.setInterval(60)
        self._resized.timeout.connect(self._lay_out_again)
        self.canvas.mpl_connect("resize_event", lambda _: self._resized.start())
        self.canvas.reset.connect(self._lay_out_again)
        self.adjustSize()
        self.layout().activate()
        self._frame.fit()

    def _build_canvas(self):
        self.figure = Figure(figsize=self.FIGURE_SIZE, dpi=self.DPI)
        self.canvas = MplDraggableCanvas(self.figure)
        self.canvas.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.canvas.customContextMenuRequested.connect(self._ctx_menu)
        self._frame = CanvasFrame(self.canvas)
        return self._frame

    def _drawing(self):
        return self.canvas

    def _refresh(self):
        config = self.node.config
        try:
            custom = self._value("use_custom_figsize")
            self._frame.set_inches((self._value("figsize_w"), self._value("figsize_h")) if custom else None)
            self.figure.clear()
            self.figure.patch.set_facecolor(config.get("bg_color", "#FFFFFF"))
            self._empty = self._draw(config) is False
            if self._empty:
                self.info.setText("")
                self._show_message(self._why_empty())
            else:
                self._lay_out()
            self._show_missing()
            self._shown_info = self.info.text()
            self._show_hint()
            self.canvas.draw()
            self.canvas.snapshot_positions()
        except Exception:
            _itk_log.exception("%s could not be drawn", type(self).__name__)

    def _why_empty(self):
        """What to write in the figure when there is nothing to show."""
        return "No data available\nConnect to a Sample Selector node."

    def _show_message(self, text):
        """Write a text in the middle of the empty figure."""
        axes = self.figure.add_axes((0, 0, 1, 1))
        axes.text(0.5, 0.5, text, ha="center", va="center", transform=axes.transAxes,
                  fontsize=12, color="gray")
        axes.axis("off")

    def _columns(self, count):
        """How many square plots to put next to each other, so that they get as large as possible.

        Args:
            count (int): How many plots there are.
        """
        width, height = self.figure.get_size_inches()

        def size(columns):
            rows = math.ceil(count / columns)
            return min(width / columns, height / rows), -columns * rows

        return max(range(1, count + 1), key=size)

    def _room(self):
        """The part of the figure for the plots: left, bottom, right and top, from 0 to 1."""
        return 0, 0, 1, 1

    def _lay_out(self):
        """Give the plots the room that their labels leave."""
        self.figure.tight_layout(rect=self._room())

    def _hint(self):
        """What to say about texts that were left out because there is no room for them, or an empty text."""
        return ""

    def _show_hint(self):
        """Add the hint to the line of text, as the figure is laid out now."""
        self._show_info(self._shown_info, "" if self._empty else self._hint())

    def _lay_out_again(self):
        """Lay the figure out for the new size of the window, unless the user moved a plot."""
        if self._empty or self.canvas.moved:
            return
        try:
            self._lay_out()
            self._show_hint()
            self.canvas.draw()
        except Exception:
            _itk_log.exception("%s could not be laid out", type(self).__name__)

    def _reset_layout(self):
        self.canvas.reset_layout()

    def _set_mouse_mode(self, mode):
        self.canvas.set_mouse_mode(mode)

    def _view(self):
        """Where each plot is and what it shows, after the user moved it."""
        return [(axes.get_position(), axes.get_xlim(), axes.get_ylim()) for axes in self.figure.axes]

    def _show_view(self, view):
        """Go back to a view, see :meth:`_view`."""
        if len(self.figure.axes) == len(view):
            for axes, (place, x, y) in zip(self.figure.axes, view):
                axes.set_position(place)
                axes.set(xlim=x, ylim=y)
            self.canvas.draw()

    def _export_figure(self):
        export_figure(self.figure, self, self.EXPORT_NAME, config=self.node.config)

