"""The Element Bar Chart node of the canvas."""

from results.figures.bar_chart import data
from results.figures.base.node import FigureNode


class ElementBarChartPlotNode(FigureNode):
    """Shows in how many particles each isotope is."""

    node_type = "element_bar_chart_plot"
    title = "Element Bar Chart"
    DEFAULT_CONFIG = data.DEFAULT_CONFIG

    def extract_plot_data(self):
        """The number of particles with each isotope, see :func:`~results.figures.bar_chart.data.particles_with`."""
        return data.particles_with(self.input_data, self.classifier_role())
