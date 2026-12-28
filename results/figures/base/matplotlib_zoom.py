"""Zooming into the part of a Matplotlib plot that the user draws with the mouse."""

from matplotlib.patches import Polygon

COLOR = "#2563EB"
"""Colour of the outline while the user draws it."""


class RectangleZoom:
    """Lets the user draw a rectangle in a plot and shows only what is in it."""

    LEAST = 5
    """The shortest way of the mouse that counts, in pixels, so that a click does nothing."""

    def __init__(self):
        self._axes = self._outline = self._background = None
        self._start = self._end = 0, 0

    def start(self, event):
        """Begin at the place of the mouse.

        Args:
            event (matplotlib.backend_bases.MouseEvent): The press of a button.
        """
        self.stop()
        if event.button != 1 or event.inaxes is None or not event.inaxes.get_navigate():
            return
        self._axes, self._start = event.inaxes, (event.xdata, event.ydata)
        self._end = self._start
        self._outline = self._axes.add_patch(Polygon(
            [self._start] * 3, fill=False, edgecolor=COLOR, linewidth=1.2, linestyle="--", zorder=1000, animated=True))
        event.canvas.draw()
        self._background = event.canvas.copy_from_bbox(self._axes.bbox)

    def follow(self, event):
        """Draw the outline up to the place of the mouse."""
        if self._axes is None:
            return
        self._end = self._inside(event)
        self._outline.set_xy(self._corners(self._start, self._end))
        event.canvas.restore_region(self._background)
        self._axes.draw_artist(self._outline)
        event.canvas.blit(self._axes.bbox)

    def finish(self, event):
        """Show only the part that the user drew."""
        axes, start, end = self._axes, self._start, self._end
        self.stop()
        if axes is None:
            return
        way = axes.transData.transform([start, end])
        if event.button == 1 and self._long_enough(*(way[1] - way[0])):
            self._show(axes, start, end)
        event.canvas.draw_idle()

    def stop(self):
        """Take the outline away."""
        if self._outline is not None and self._outline.axes is not None:
            self._outline.remove()
        self._axes = self._outline = self._background = None

    def _inside(self, event):
        """The place of the mouse in the plot where the user began, or the nearest one in it."""
        place = self._axes.transData.inverted().transform((event.x, event.y))
        return tuple(min(max(value, min(ends)), max(ends))
                     for value, ends in zip(place, (self._axes.get_xlim(), self._axes.get_ylim())))

    def _long_enough(self, right, up):
        """Whether the part has a width and a height, from the way of the mouse in pixels."""
        return min(abs(right), abs(up)) >= self.LEAST

    def _corners(self, start, end):
        """The corners of the part between two places."""
        return [start, (end[0], start[1]), end, (start[0], end[1])]

    def _show(self, axes, start, end):
        """Show only the part of a plot between two places."""
        for first, last, ends, change in zip(start, end, (axes.get_xlim(), axes.get_ylim()),
                                             (axes.set_xlim, axes.set_ylim)):
            change(sorted((first, last), reverse=ends[0] > ends[1]))

