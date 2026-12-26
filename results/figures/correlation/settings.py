"""The settings of the Correlation figure."""

from PySide6.QtWidgets import QCheckBox, QGroupBox, QPushButton, QVBoxLayout

from results import classifier_view
from results.figures.base.boxes import FontBox, SampleOrder, note
from results.figures.base.layouts import LAYOUTS
from results.figures.base.particles import is_multi, isotopes, sample_names
from results.figures.base.settings import SettingsWindow
from results.figures.base.window import FORMAT, QUANTITIES
from results.figures.correlation import trends
from results.figures.correlation.data import (
    DEFAULT_CONFIG,
    KINDS,
    MODES,
    NO_COLOR,
    SIMPLE,
)

HOW_TO_WRITE = (
    "An equation can have isotopes such as 56Fe, or Fe when only one isotope of it was measured, "
    "+ - * / ^ and parentheses, and log(), ln(), sqrt(), abs(), min() and max().<br>"
    "Examples: 56Fe/48Ti &nbsp; 44Ca + 24Mg &nbsp; (56Fe+27Al)/28Si")


class CorrelationSettings(SettingsWindow):
    """What the Correlation figure shows and how it looks."""

    TITLES = {FORMAT: "Correlation plot format settings", QUANTITIES: "Correlation quantities configuration"}
    DEFAULTS = DEFAULT_CONFIG

    def _add_format_boxes(self):
        self._add(FontBox(self._cfg))
        box = self._box("Plot Options")
        self._label_modes(box)
        self._markers(box, largest=20)
        if not is_multi(self._input_data):
            self._color(box, "single_sample_color", "Marker Color:", "Used unless the dots are colored by an isotope")
        self._check(box, "show_correlation", "Correlation r:")
        self._frame(box)
        self._grid()

        box = self._box("Trend Lines")
        self._check(box, "show_trendline", "Show Trend Lines:")
        lines = self._choice(box, "trend_lines", "Lines:", trends.CHOICES, hint=(
            "Fit one straight line, or let the plot find two or three separate trends, for example two\n"
            "Fe/Mn ratios of two kinds of particles. A line is only added when the data clearly support it."))
        dots = self._check(box, "trend_color_points", "Color Points by their Line:")
        self._only_with(lines, dots, lambda chosen: chosen != "1", "For more than one line")
        self._check(box, "show_sd_band", "SD Envelope:", "Shade one standard deviation around a single trend line")
        self._color(box, "sd_band_color", "Envelope Color:")
        self._number(box, "sd_band_alpha", "Envelope \u03b1:", 0.01, 1.0, step=0.05, decimals=2)

        box = self._box("Reference Line")
        self._line(box, "Line:", "show_ref_line", "ref_line")
        self._number(box, "ref_line_slope", "Slope:", -1e6, 1e6, decimals=4)
        self._number(box, "ref_line_intercept", "Intercept:", -1e9, 1e9, decimals=4)
        self._text(box, "ref_line_label", "Label:", empty="Auto  (e.g.  y = x)")

        self._sample_colors()
        if is_multi(self._input_data):
            self._add(StatisticsBox(self._cfg, sample_names(self._input_data)))

    def _add_quantity_boxes(self):
        self._add_classifier(classifier_view.ARITY_MULTI_KEY)
        names = isotopes(self._input_data)
        box = self._box("What Stands on the Axes")
        mode = self._choice(box, "mode", "Mode:", MODES)
        simple = [self._choice(box, "x_element", "X-axis:", names), self._choice(box, "y_element", "Y-axis:", names),
                  self._choice(box, "color_element", "Color by:", [NO_COLOR, *names])]
        equations = [self._text(box, f"{axis}_{part}", f"{axis.upper()} {part}:", empty=empty)
                     for axis, example in (("x", "e.g. 56Fe/48Ti"), ("y", "e.g. 44Ca + 24Mg"))
                     for part, empty in (("equation", example), ("label", "The equation"))]
        box.addRow(note(HOW_TO_WRITE))
        for field in simple:
            self._only_with(mode, field, lambda chosen: chosen == SIMPLE, "For the simple mode")
        for field in equations:
            self._only_with(mode, field, lambda chosen: chosen != SIMPLE, "For equations")
        self._choice(box, "data_type_display", "Data Type:", KINDS, quantities=True)

        if is_multi(self._input_data):
            box = self._box("Multiple Sample Display")
            self._choice(box, "display_mode", "Display Mode:", LAYOUTS)
            compare = QPushButton("Show sample correlations…")
            compare.setToolTip("A table with r in each sample, and one with how alike the samples are")
            compare.setEnabled(hasattr(self.parent(), "compare_samples"))
            compare.clicked.connect(lambda: self.parent().compare_samples())
            box.addRow("", compare)

        box = self._box("Filtering")
        self._outliers(box)
        self._saturation(box)
        self._add_axis_boxes(cut=False)
        if is_multi(self._input_data):
            self._add(SampleOrder(self._cfg, sample_names(self._input_data)))

    def collect(self):
        """The settings that the user chose; an axis without a label is called like its equation."""
        chosen = super().collect()
        for axis in "xy":
            if f"{axis}_equation" in chosen:
                chosen[f"{axis}_label"] = (chosen[f"{axis}_label"] or chosen[f"{axis}_equation"]
                                           or f"{axis.upper()}-axis")
        return chosen


class StatisticsBox:
    """For which samples the equation, r and the number of particles are written.

    Args:
        config (dict): The settings of the figure.
        samples (list[str]): The names of the samples.
    """

    def __init__(self, config, samples):
        self._shown = config.get("show_r_per_sample") or {}
        self._checks = {sample: QCheckBox(sample) for sample in samples}

    def build(self):
        """Make the box, with a check box for each sample."""
        box = QGroupBox("Equation and r")
        rows = QVBoxLayout(box)
        for sample, check in self._checks.items():
            check.setChecked(self._shown.get(sample, True))
            check.setToolTip("Write the equation, r and the number of particles of this sample")
            rows.addWidget(check)
        return box

    def collect(self):
        """What the user chose for each sample."""
        return {"show_r_per_sample": {sample: check.isChecked() for sample, check in self._checks.items()}}
