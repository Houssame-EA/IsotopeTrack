"""The Network node of the canvas."""

from results.figures.base.node import FigureNode
from results.figures.network.data import DEFAULT_CONFIG, networks


class NetworkDiagramNode(FigureNode):
    """Joins the isotopes that go together in the particles."""

    node_type = "network_diagram"
    title = "Network"
    DEFAULT_CONFIG = DEFAULT_CONFIG

    def extract_plot_data(self):
        """What the figure shows, see :func:`~results.figures.network.data.networks`."""
        return networks(self.input_data, self.config)
