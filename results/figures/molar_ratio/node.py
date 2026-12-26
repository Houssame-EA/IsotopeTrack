"""The Molar Ratio node of the canvas."""

from results.figures.base.node import FigureNode
from results.figures.base.particles import by_sample, isotopes
from results.figures.base.quantities import field_of
from results.figures.molar_ratio import data


class MolarRatioPlotNode(FigureNode):
    """Shows the ratio of two isotopes in the particles that hold both."""

    node_type = "molar_ratio_plot"
    title = "Molar Ratio"
    DEFAULT_CONFIG = data.DEFAULT_CONFIG

    def _particles_arrived(self):
        """Take the first two isotopes when none are chosen yet."""
        chosen = [key for key in ("numerator_element", "denominator_element") if self.config.get(key)]
        first = isotopes(self.input_data)
        if not chosen and len(first) > 1:
            self.config["numerator_element"], self.config["denominator_element"] = first[:2]

    def extract_plot_data(self):
        """The ratio of the two isotopes in each particle that holds both.

        Returns:
            dict: Name of a sample → its ratios. A sample without any is left out.
        """
        above, below = self.config.get("numerator_element"), self.config.get("denominator_element")
        if not above or not below or above == below:
            return {}
        middle = self.config.get("outlier_percentile", 99.0) if self.config.get("filter_outliers", True) else None
        found = {name: data.ratios_of(particles, field_of(self.config), above, below, middle)
                 for name, particles in by_sample(self.input_data).items() if len(particles)}
        return {name: ratios for name, ratios in found.items() if len(ratios)}
