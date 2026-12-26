"""The Histogram node of the canvas."""

from results.figures.base.node import FigureNode
from results.figures.histogram import data, limits


class HistogramPlotNode(FigureNode):
    """Shows how the values of the isotopes are spread among the particles."""

    node_type = "histogram_plot"
    title = "Histogram"
    DEFAULT_CONFIG = data.DEFAULT_CONFIG

    def extract_plot_data(self):
        """The values of each isotope in each sample, see :func:`~results.figures.histogram.data.values_of`."""
        return data.values_of(self.input_data, self.config)

    def extract_limits(self):
        """The detection limit of each isotope in each sample, when the user wants to see them.

        Returns:
            dict: Name of a sample → isotope → its limit, in the unit of the
            figure. A limit that the user typed replaces the one of every sample.
        """
        if not self.config.get("auto_det_limits", True):
            return {}
        typed = limits.typed_limits(self.config)
        found = limits.detection_limits(self.input_data, self.config.get("data_type_display", "Counts"))
        return {sample: {**found.get(sample, {}), **typed} for sample in limits.member_samples(self.input_data)}
