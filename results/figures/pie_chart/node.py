"""The Pie Chart node of the canvas."""

from results.figures.base.node import FigureNode
from results.figures.pie_chart.data import DEFAULT_CONFIG, isotope_shares


class PieChartPlotNode(FigureNode):
    """Shows how much of the whole each isotope is."""

    node_type = "pie_chart_plot"
    title = "Element Distribution"
    DEFAULT_CONFIG = DEFAULT_CONFIG

    def extract_plot_data(self):
        """What the figure shows, see :func:`~results.figures.pie_chart.data.isotope_shares`."""
        return isotope_shares(self.input_data, self.config)
