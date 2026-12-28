"""Zooming into a part of a ternary plot with the mouse."""

import math

import numpy as np

from results.figures.base.matplotlib_zoom import RectangleZoom
from results.figures.ternary.drawing import corners, places, shares_at


class TriangleZoom(RectangleZoom):
    """Lets the user draw a smaller triangle in the plot.

    It is the smallest one that holds the places where the mouse was pressed
    and where it is now, and stands like the large one.
    """

    def __init__(self, use):
        """Make the zoom.

        Args:
            use (callable): Gets the least share of each isotope in the triangle that the user drew.
        """
        super().__init__()
        self._use = use

    def _long_enough(self, right, up):
        return math.hypot(right, up) >= self.LEAST

    def _corners(self, start, end):
        return places(corners(_least(start, end)))

    def _show(self, axes, start, end):
        self._use(tuple(_least(start, end).tolist()))


def _least(start, end):
    """The least share of each isotope at two places, or 0 outside the triangle."""
    return np.maximum(np.minimum(shares_at(*start), shares_at(*end)), 0)
