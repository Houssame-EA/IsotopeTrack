"""The Single/Multiple node of the canvas."""

from results.figures.base.node import FigureNode
from results.figures.single_multiple.data import DEFAULT_CONFIG, analyses


class SingleMultipleElementPlotNode(FigureNode):
    """Compares the particles with one isotope with those that hold several."""

    node_type = "single_multiple_element_plot"
    title = "Single/Multiple"
    DEFAULT_CONFIG = DEFAULT_CONFIG

    def extract_plot_data(self):
        """What the figure shows, see :func:`~results.figures.single_multiple.data.analyses`."""
        return analyses(self.input_data, self.config)
