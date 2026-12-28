"""The Box Plot node of the canvas."""

from results.figures.base.node import FigureNode
from results.figures.base.values import values_by_sample
from results.figures.box_plot import data


class BoxPlotNode(FigureNode):
    """Compares how the values of isotopes or samples are spread."""

    node_type = "box_plot"
    title = "Distribution Plot"
    DEFAULT_CONFIG = data.DEFAULT_CONFIG

    def extract_plot_data(self):
        """The values of each isotope in each sample, see :func:`~results.figures.base.values.values_by_sample`."""
        return values_by_sample(self.input_data, self.config)
