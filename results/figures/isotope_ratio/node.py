"""The Isotope Ratio node of the canvas."""

from PySide6.QtWidgets import QApplication

from results.figure_builder.core.isotopes import natural_ratio
from results.figures.base.node import FigureNode
from results.figures.base.particles import by_sample, is_multi, isotopes
from results.figures.isotope_ratio import data
from results.figures.isotope_ratio.correction import measured_elsewhere


class IsotopicRatioPlotNode(FigureNode):
    """Shows the ratio of two isotopes in the particles that hold both."""

    node_type = "isotopic_ratio_plot"
    title = "Isotopic"
    DEFAULT_CONFIG = data.DEFAULT_CONFIG

    def _particles_arrived(self):
        """Take the first two isotopes when none are chosen yet."""
        first = isotopes(self.input_data)
        if not (self.config.get("element1") and self.config.get("element2")) and len(first) > 1:
            self.config["element1"], self.config["element2"] = first[:2]
            self.config["x_axis_element"] = first[1]

    def extract_plot_data(self):
        """The ratios of every sample, see :func:`~results.figures.isotope_ratio.data.ratios_of`.

        Returns:
            dict: Name of a sample → its ratios. A sample without any is left out.
        """
        found = {sample: data.ratios_of(particles, self.config, self.correction_key(sample), self._measured_elsewhere)
                 for sample, particles in by_sample(self.input_data).items()}
        return {sample: ratios for sample, ratios in found.items() if ratios is not None}

    def correction_key(self, sample):
        """The name under which the correction of a sample is kept; None for all samples together."""
        if is_multi(self.input_data):
            return sample
        return "(Current Sample)" if self.config.get("per_sample_correction") and not self._has_setup() else None

    def _has_setup(self):
        return bool((self.config.get("mass_bias") or {}).get("method") == "exponential")

    def windows(self):
        """The main window of the figure, and after it the others that are open."""
        others = getattr(QApplication.instance(), "main_windows", None) or []
        return [window for window in dict.fromkeys((self.parent_window, *others)) if window is not None]

    def _measured_elsewhere(self, sample, above, below):
        return measured_elsewhere(sample, above, below, self.windows(), (self.input_data or {}).get("mean_signal"))

    def reference_ratios(self):
        """The ratio of the two isotopes in nature, and the one of their calibrations.

        Returns:
            tuple[float | None, float | None]: Both ratios; None for one that is not known.
        """
        pair = self.config.get("element1") or "", self.config.get("element2") or ""
        calibration = getattr(self.parent_window, "calibration", None)
        slopes = [0, 0]
        if all(pair) and getattr(calibration, "sensitivity", None):
            slopes = [calibration.fit(isotope)[1].get("slope") or 0 for isotope in pair]
        return natural_ratio(*pair) or None, slopes[0] / slopes[1] if min(slopes) > 0 else None
