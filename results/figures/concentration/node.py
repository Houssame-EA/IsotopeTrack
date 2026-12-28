"""The Concentration node of the canvas."""

from results.figures.base.node import FigureNode
from results.figures.concentration.data import DEFAULT_CONFIG, comparison


class ConcentrationComparisonNode(FigureNode):
    """Compares how much of each isotope the particles of the samples hold."""

    node_type = "concentration_comparison"
    title = "Concentration"
    DEFAULT_CONFIG = DEFAULT_CONFIG

    def extract_plot_data(self):
        """What the figure shows, see :func:`~results.figures.concentration.data.comparison`."""
        return comparison(self.input_data, self.config)
