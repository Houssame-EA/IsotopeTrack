"""The signal along the lines as a curve for each isotope that is chosen."""
from __future__ import annotations

import warnings

import numpy as np
import pyqtgraph as pg
from PySide6.QtGui import QColor, QFont

from results.figure_builder.core.styles import PALETTES
from tools.theme import theme
from ui.laser.picture import FONT
from ui.laser.shown import kind_of_unit
from utils import notation

COLORS = PALETTES["IsotopeTrack"]
HEADROOM = 1.12
"""The axis goes so far above the highest point."""


def profile_of(values, region):
    """The mean of the rows in each pixel along the lines.

    Args:
        values (np.ndarray): Row and pixel.
        region (tuple[slice, slice] | None): The rows and pixels that are taken; None for all.

    Returns:
        tuple[np.ndarray, np.ndarray]: The numbers of the pixels, and their mean.
    """
    rows, columns = region or (slice(None), slice(None))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.arange(values.shape[1])[columns], np.nanmean(values[rows, columns], axis=0)


class AmountAxis(pg.AxisItem):
    """An axis for amounts, with the notation of the Settings."""

    counts = True

    def tickStrings(self, values, scale, spacing):
        """The numbers at the axis."""
        if self.counts and notation.is_scientific() and not self.logMode:
            return notation.tick_texts([value * scale for value in values], spacing * scale)
        return super().tickStrings(values, scale, spacing)


class ProfilePlot(pg.PlotWidget):
    """The curves, with the distance along the line below."""

    def __init__(self, parent=None):
        """Make the plot, still empty."""
        super().__init__(parent, axisItems={"left": AmountAxis("left")})
        self.setMenuEnabled(False)
        self.hideButtons()
        self._legend = self.addLegend(offset=(-12, 8))
        self._legend.setZValue(10)
        self._last = None
        self.apply_theme()

    def apply_theme(self):
        """Use the colours of the theme, and the font of the figures."""
        p = theme.palette
        self.setBackground(p.plot_bg)
        ink = QColor(p.plot_fg)
        for side in ("left", "bottom"):
            axis = self.getAxis(side)
            axis.setStyle(tickFont=QFont(FONT, 14), autoExpandTextSpace=True)
            axis.setPen(ink)
            axis.setTextPen(ink)
        ground = QColor(p.plot_bg)
        ground.setAlpha(215)
        self._legend.setBrush(ground)
        self._legend.setLabelTextColor(ink)
        self._legend.setLabelTextSize("13pt")
        if self._last:
            self.show_layers(*self._last)

    def show_layers(self, shown, region):
        """Draw the curves.

        Args:
            shown (ui.laser.shown.Shown): Its layers become a curve each.
            region (tuple[slice, slice] | None): The rows and pixels that are taken.
        """
        self._last = shown, region
        self.clear()
        self.getAxis("left").counts = kind_of_unit(shown.unit) == "counts"
        self.setLogMode(y=shown.look.log)
        lowest, highest, left, right = 0.0, 0.0, np.inf, -np.inf
        for number, layer in enumerate(shown.layers):
            places, means = profile_of(layer.values, region)
            if shown.look.log:
                means = np.where(means > 0, means, np.nan)
            if np.isfinite(means).any():
                lowest, highest = min(lowest, np.nanmin(means)), max(highest, np.nanmax(means))
                left, right = min(left, places[0] * shown.pixel), max(right, (places[-1] + 1) * shown.pixel)
            self.plot((places + 0.5) * shown.pixel, means, name=layer.title, connect="finite",
                      pen=pg.mkPen(COLORS[number % len(COLORS)], width=2))
        style = {"font-family": FONT, "font-size": "15pt", "color": theme.palette.plot_fg}
        self.setLabel("bottom", shown.along, **style)
        self.setLabel("left", shown.unit or "ratio", **style)
        if shown.look.log:
            self.getPlotItem().getViewBox().autoRange(padding=0.02)
        elif highest > lowest:
            self.setRange(xRange=(left, right), yRange=(lowest, highest * HEADROOM), padding=0.01)
