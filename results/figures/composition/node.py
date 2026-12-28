"""The Composition node of the canvas."""

from results.figures.base.node import FigureNode
from results.figures.composition.data import DEFAULT_CONFIG, combination_shares


class ElementCompositionPlotNode(FigureNode):
    """Shows which isotopes the particles hold together."""

    node_type = "element_composition_plot"
    title = "Element Composition"
    DEFAULT_CONFIG = DEFAULT_CONFIG

    def extract_plot_data(self):
        """What the figure shows, see :func:`~results.figures.composition.data.combination_shares`."""
        return combination_shares(self.input_data, self.config)
