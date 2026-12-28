"""The Ternary node of the canvas."""

from results import classifier_view
from results.figures.base.node import FigureNode
from results.figures.base.values import isotopes_in
from results.figures.ternary import data


class TrianglePlotNode(FigureNode):
    """Shows the shares of three isotopes in every particle."""

    node_type = "triangle_plot"
    title = "Ternary Plot"
    DEFAULT_CONFIG = data.DEFAULT_CONFIG
    ARITY = classifier_view.ARITY_MULTI_KEY

    def _particles_arrived(self):
        """Begin with the three lightest isotopes."""
        if not self.config.get(data.ISOTOPES[0]):
            found = isotopes_in(self.input_data, self.config)
            if len(found) >= 3:
                self.config.update(zip(data.ISOTOPES, found))

    def extract_plot_data(self):
        """Every sample with its :class:`~results.figures.ternary.data.Points`."""
        return data.points_by_sample(self.input_data, self.config)
