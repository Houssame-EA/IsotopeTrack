"""The signal plot of the main window, with text sized for a help page."""

import pyqtgraph as pg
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

    look_kind = None

    def setup_appearance(self):
        """Set up the plot, with a small legend in one row."""
        super().setup_appearance()
        self.legend.setColumnCount(6)
        self.getPlotItem().layout.setContentsMargins(0, 8, 4, 0)
        self.setMinimumHeight(110)

    def _write_axis(self, side):
        """Write the name and the numbers of an axis small."""
        super()._write_axis(side)
        axis, font = self.getPlotItem().getAxis(side), QFont("Times New Roman")
        font.setPixelSize(TICK_PIXELS)
        axis.setLabel(axis.labelText, units=axis.labelUnits, color=self.text_style().color, font=LABEL_FONT)
        axis.setStyle(tickFont=font, tickTextOffset=4, tickLength=5)

    def _style_legend(self, legend):
        """Give the legend the colours of the theme, without its box."""
        legend.setLabelTextSize(LEGEND_SIZE)
        legend.setLabelTextColor(QColor(self.text_style().color))
        for _, label in legend.items:
            label.setText(label.text, size=LEGEND_SIZE, color=self.text_style().color)
        back = QColor(theme.palette.plot_bg)
        back.setAlpha(200)
        legend.setBrush(pg.mkBrush(back))
        legend.setPen(pg.mkPen(None))
