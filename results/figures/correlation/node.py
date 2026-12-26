"""The Correlation node of the canvas."""

from results.figures.base.node import FigureNode
from results.figures.base.particles import by_sample, isotopes
from results.figures.correlation import data


class CorrelationPlotNode(FigureNode):
    """Shows how two isotopes go together in the particles that hold both."""

    node_type = "correlation_plot"
    title = "Element Correlation"
    DEFAULT_CONFIG = data.DEFAULT_CONFIG

    def _particles_arrived(self):
        """Take the first two isotopes when none are chosen yet."""
        first = isotopes(self.input_data)
        if not (self.config.get("x_element") and self.config.get("y_element")) and len(first) > 1:
            self.config["x_element"], self.config["y_element"] = first[:2]

    def extract_plot_data(self):
        """Where the particles of every sample stand, see :func:`~results.figures.correlation.data.points_of`.

        Returns:
            dict: Name of a sample → its particles. A sample without any is left out.
        """
        found = {sample: data.points_of(particles, self.config)
                 for sample, particles in by_sample(self.input_data).items()}
        return {sample: points for sample, points in found.items() if points is not None}

    def extract_amounts(self):
        """The amounts of the isotopes of both axes in every sample, for the comparison of the samples."""
        names = dict.fromkeys(filter(None, (self.config.get("x_element"), self.config.get("y_element"))))
        return {sample: data.amounts_of(particles, names, self.config)
                for sample, particles in by_sample(self.input_data).items() if len(particles)}

    def extract_top_pairs(self):
        """The pairs of isotopes that go together best over all samples, see ``data.top_pairs``."""
        particles = (self.input_data or {}).get("particle_data")
        return data.top_pairs(particles, isotopes(self.input_data), self.config) if particles else []
