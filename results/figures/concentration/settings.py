"""The settings of the Concentration figure."""

from results import classifier_view
from results.figures.base import quantities
from results.figures.base.boxes import SampleBox
from results.figures.base.settings import SettingsWindow
from results.figures.base.window import FORMAT, QUANTITIES
from results.figures.concentration import data


class ConcentrationSettings(SettingsWindow):
    """The settings of the Concentration figure."""

    TITLES = {FORMAT: "Concentration plot format settings",
              QUANTITIES: "Concentration plot quantities configuration"}
    DEFAULTS = data.DEFAULT_CONFIG
    WIDTH = 500

    def _add_quantity_boxes(self):
        self._add_classifier(classifier_view.ARITY_PER_KEY)
        box = self._box("Data")
        self._choice(box, "data_type_display", "Data Type:", quantities.ABSOLUTE, quantities=True)
        self._choice(box, "aggregation", "Aggregation:", data.AVERAGES)

    def _add_format_boxes(self):
        box = self._box("Display")
        self._check(box, "log_scale", "Log Scale:")
        self._check(box, "show_individual", "Show Individual Points:")
        self._check(box, "show_mean_circle", "Show Mean Markers:")
        self._check(box, "show_values", "Show Numeric Values:")
        self._number(box, "dot_size", "Dot Size:", 2, 20)
        self._number(box, "dot_alpha", "Dot Alpha:", 0.05, 1.0, step=0.05, decimals=2)
        self._number(box, "circle_size", "Mean Marker Size:", 20, 500)
        self._number(box, "jitter", "Vertical Jitter:", 0.0, 0.45, step=0.05, decimals=2, at_lowest="No jitter")
        self._label_modes(box)
        self._add(SampleBox(self._cfg, self._input_data, default=self._sample_color,
                            colors={"sample_colors": "Points", "mean_marker_colors": "Mean"}))
        self._font_and_export()

    def _sample_color(self, setting, name, place):
        """The colour of the points of a sample; its mean is in the same colour."""
        points = self._cfg.get("sample_colors") or {}
        return points.get(name) or data.COLORS[place % len(data.COLORS)]
