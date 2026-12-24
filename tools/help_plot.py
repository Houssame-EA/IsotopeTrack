"""The signal plot of the main window, with text sized for a help page."""

import pyqtgraph as pg
import shiboken6
from PySide6.QtGui import QColor, QFont

from tools.theme import theme
from widget.custom_plot_widget import EnhancedPlotWidget

LABEL_FONT = "bold 14px Times New Roman"
TICK_PIXELS = 13
LEGEND_SIZE = "11px"


class HelpPlot(EnhancedPlotWidget):
    """Same plot as in the main window, for the small space of a help page.

    The axis text is smaller, and the legend is one row without a box, so the
    signal keeps most of the height.
    """

    def setup_appearance(self):
        """Set up the plot, then reduce the text of the axes and the legend."""
        super().setup_appearance()
        font = QFont("Times New Roman")
        font.setPixelSize(TICK_PIXELS)
        for name in ("left", "bottom"):
            self.getPlotItem().getAxis(name).setStyle(
                tickFont=font, tickTextOffset=4, tickLength=5)
        self.legend.setLabelTextSize(LEGEND_SIZE)
        self.legend.setColumnCount(6)
        self.getPlotItem().layout.setContentsMargins(0, 8, 4, 0)
        self.setMinimumHeight(110)

    def apply_theme(self, *args):
        """Follow the theme, and keep the small axis labels."""
        super().apply_theme(*args)
        if not shiboken6.isValid(self):
            return
        for name in ("left", "bottom"):
            axis = self.getPlotItem().getAxis(name)
            axis.setLabel(axis.labelText, units=axis.labelUnits,
                          **{**axis.labelStyle, "font": LABEL_FONT})

    def _style_legend(self, legend):
        """Theme the legend and leave out its box."""
        super()._style_legend(legend)
        back = QColor(theme.palette.plot_bg)
        back.setAlpha(200)
        legend.setBrush(pg.mkBrush(back))
        legend.setPen(pg.mkPen(None))
