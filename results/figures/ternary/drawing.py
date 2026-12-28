"""How a triangle with the shares of three isotopes is drawn."""

import math

import mpltern  # noqa: F401
import numpy as np
from matplotlib.collections import PolyCollection
from matplotlib.patches import Ellipse
from matplotlib.ticker import MaxNLocator
from matplotlib.transforms import Bbox

from results.figures.base.fonts import text_style
from results.figures.base.names import isotope_name
from results.figures.ternary.data import ISOTOPES, WHOLE

ROOT = math.sqrt(3)

GRID = "#D3D7DE"
"""Colour of the grid, when the axes have no colours of their own."""

AXIS_COLORS = ("axis_a_color", "axis_b_color", "axis_c_color")
"""Settings: the colours of the axes, in the order of the isotopes."""

SIDES = ("rside", "tside", "lside")
"""The side with the shares of each isotope: the left, the lower and the right one."""


def places(shares):
    """Where shares stand in a plot.

    Args:
        shares (numpy.ndarray): The shares of the three isotopes, in the last dimension.

    Returns:
        numpy.ndarray: The x and y of each, in the last dimension.
    """
    return np.stack([(shares[..., 1] - shares[..., 0]) / ROOT, shares[..., 2]], axis=-1)


def shares_at(x, y):
    """The shares of the three isotopes at a place of a plot."""
    return np.array([(1 - y - ROOT * x) / 2, (1 - y + ROOT * x) / 2, y])


def corners(least):
    """The shares at the corners of the part of the triangle with at least some share of each isotope."""
    room = 1 - sum(least)
    return np.asarray(least) + room * np.eye(3)


class TernaryPlot:
    """A triangle with a corner for each of three isotopes.

    The share of the isotope at the left corner is written along the left
    side, that of the one at the right corner along the lower side, and that
    of the one at the upper corner along the right side.
    """

    def __init__(self, axes, config, least=WHOLE, title=""):
        """Draw the empty triangle.

        Args:
            axes (mpltern.ternary.TernaryAxes): Where it goes.
            config (dict): The settings of the figure.
            least (tuple): The least share of each isotope that is shown.
            title (str): What stands above it.
        """
        self.axes, self.title, self.table = axes, title, None
        self._marks = []
        self._config, self._least = config, least
        self._style = text_style(config)
        axes.set_ternary_min(least[2], least[0], least[1])
        axes.set_facecolor("none")
        axes.set_axisbelow(True)
        self._sides = axes.laxis, axes.raxis, axes.taxis
        for place, axis in enumerate(self._sides):
            self._draw_axis(place, axis)
        axes.set_title(title, y=1, pad=0, **self._style)

    def _draw_axis(self, place, axis):
        """Write the shares of an isotope along its side, and draw its grid lines."""
        config, own = self._config, self._config.get("colored_axes", False)
        style = text_style(config, color=config[AXIS_COLORS[place]]) if own else self._style
        low = self._least[place]
        high = 1 - sum(self._least) + low
        ticks = np.array(MaxNLocator(5, steps=[1, 2, 2.5, 5, 10]).tick_values(100 * low, 100 * high))
        ticks = ticks[(ticks > 100 * low - 1e-6) & (ticks < 100 * high + 1e-6)]
        axis.set_ticks(ticks / 100, [f"{tick:.6g}" for tick in ticks], **style)
        axis.set_tick_params(color=style["color"], length=4, width=0.8)
        axis.set_label_position("tick1")
        axis.set_label_text(f"{isotope_name(config[ISOTOPES[place]], config)} (%)", **style)
        axis.labelpad = 2
        axis.grid(bool(config.get("show_grid", True)), color=style["color"] if own else GRID, alpha=0.4 if own else 1,
                  linewidth=0.7, linestyle="-")
        self.axes.spines[SIDES[place]].set(color=style["color"] if own else "#374151", linewidth=1)

    # ── The particles ──────────────────────────────────────────────────

    def add_dots(self, points, **look):
        """Draw a dot for each particle.

        Args:
            points (Points): The particles.
            **look: How the dots look, see ``Axes.scatter`` of Matplotlib.

        Returns:
            matplotlib.collections.PathCollection: The dots.
        """
        return self._mark(points.shares, self._config.get("marker_size", 20), 0, **look)

    def _mark(self, shares, area, line, **look):
        """Draw marks, which get smaller with a small triangle like the names do.

        A mark on a side of the triangle is not cut.
        """
        left, right, top = np.atleast_2d(shares).T
        marks = self.axes.scatter(top, left, right, s=area, linewidths=line, clip_on=False, **{"zorder": 3, **look})
        self._marks.append((marks, area, line))
        return marks

    def add_cells(self, cells, **look):
        """Draw the small triangles with the particles in them.

        Args:
            cells (Cells): The triangles.
            **look: How they look, see ``PolyCollection`` of Matplotlib.

        Returns:
            matplotlib.collections.PolyCollection: The triangles.
        """
        drawn = PolyCollection(places(cells.corners), array=cells.values, linewidths=0, zorder=1, **look)
        return self.axes.add_collection(drawn, autolim=False)

    def add_average(self, points, color, ellipse=None):
        """Draw a star at the average of the particles, and how far they spread around it.

        Args:
            points (Points): The particles.
            color (str): Colour of the star.
            ellipse (str | None): Colour of the ellipse around the particles,
                or None for none.
        """
        self._mark(points.shares.mean(axis=0), self._config.get("average_point_size", 100), 0.9, marker="*",
                   color=color, edgecolors="black", zorder=10)
        around = ellipse and two_sigma(places(points.shares))
        if around:
            middle, width, height, angle = around
            self.axes.add_patch(Ellipse(middle, width, height, angle=angle, fill=False, edgecolor=ellipse,
                                        linewidth=1.6, linestyle="--", zorder=9))

    # ── The layout ─────────────────────────────────────────────────────

    def write(self, size):
        """Write all names and numbers in a size in points, and draw the marks to match."""
        for axis in self._sides:
            axis.set_tick_params(labelsize=size)
            axis.label.set_size(size)
        self.axes.title.set_size(size)
        smaller = size / self._style["fontsize"]
        for marks, area, line in self._marks:
            marks.set(sizes=[area * smaller ** 2], linewidths=line * smaller)

    def reach(self, size, side, renderer):
        """How far the names and numbers of the axes go beyond the triangle, in pixels.

        Args:
            size (float): Size of the font, in points.
            side (float): Side of the triangle, in pixels.
            renderer (matplotlib.backend_bases.RendererBase): What draws the figure.

        Returns:
            tuple: To the left, below, to the right and above; and how far
            those along the left side go from it.
        """
        width, height = self.axes.figure.bbox.size
        self.write(size)
        self.axes.set_position((0.25, 0.25, side / width, side * ROOT / 2 / height))
        whole = Bbox.union([axis.get_tightbbox(renderer) for axis in self._sides])
        triangle, name = self.axes.bbox, self._sides[0].label
        middle = name.get_transform().transform(name.get_position())
        away = np.dot(middle - (triangle.x0, triangle.y0), (-ROOT / 2, 0.5))
        return (triangle.x0 - whole.x0, triangle.y0 - whole.y0, whole.x1 - triangle.x1, whole.y1 - triangle.y1,
                away + 1.8 * size * self.axes.figure.dpi / 72)

    def place(self, x, y, side, title):
        """Put the triangle and its title at their places in the figure.

        Args:
            x (float): Where the triangle begins at the left, in pixels.
            y (float): Where it begins below, in pixels.
            side (float): Its side, in pixels.
            title (float): How far the title is above *y*, in pixels.
        """
        (width, height), high = self.axes.figure.bbox.size, side * ROOT / 2
        self.axes.set_position((x / width, y / height, side / width, high / height))
        self.axes.title.set_y(title / high)


def two_sigma(xy):
    """The ellipse that goes two standard deviations around the middle of the particles, in every direction.

    About 86 % of the particles are in it when they are spread normally.

    Args:
        xy (numpy.ndarray): The places of the particles in the plot, a row for each.

    Returns:
        tuple | None: Its middle, width, height and angle in degrees, or None
        when the particles are too few or stand in a line.
    """
    if len(xy) < 3:
        return None
    sizes, ways = np.linalg.eigh(np.cov(xy.T))
    if sizes[0] <= 1e-15:
        return None
    height, width = 4 * np.sqrt(sizes)
    return xy.mean(axis=0), width, height, math.degrees(math.atan2(*ways[::-1, 1]))
