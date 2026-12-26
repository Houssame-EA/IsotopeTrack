"""The settings of the Histogram figure."""

from results import classifier_view
from results.figures.base.boxes import FontBox, IsotopeBox
from results.figures.base.layouts import LAYOUTS
from results.figures.base.marks import SAVED_BANDS
from results.figures.base.particles import is_multi
from results.figures.base.quantities import ABSOLUTE
from results.figures.base.settings import SettingsWindow
from results.figures.base.values import isotopes_in
from results.figures.base.window import FORMAT, QUANTITIES
from results.figures.histogram.boxes import GroupBox, LimitBox
from results.figures.histogram.data import CURVES, DEFAULT_CONFIG


class HistogramSettings(SettingsWindow):
    """What the Histogram figure shows and how it looks."""

    TITLES = {FORMAT: "Histogram plot format settings", QUANTITIES: "Histogram plot quantities configuration"}
    DEFAULTS = DEFAULT_CONFIG
    WIDTH = 520

    def _begin(self):
        self._isotopes = isotopes_in(self._input_data, self._cfg)

    def _add_format_boxes(self):
        self._add(FontBox(self._cfg))
        box = self._box("Plot Options")
        self._label_modes(box)
        self._number(box, "alpha", "Transparency:", 0.1, 1.0, step=0.05, decimals=2)
        self._color(box, "curve_color", "Curve Color:")
        self._check(box, "show_values", "Values on Bars:")
        self._frame(box)
        self._grid()

        box = self._box("Statistical Overlays")
        self._statistics(box)
        self._band(box, SAVED_BANDS)

        self._add(IsotopeBox(self._cfg, self._input_data, self._isotopes))
        self._sample_colors()

    def _add_quantity_boxes(self):
        self._add_classifier(classifier_view.ARITY_PER_KEY)
        if is_multi(self._input_data):
            self._choice(self._box("Multiple Sample Display"), "display_mode", "Display Mode:", LAYOUTS)

        box = self._box("Data Type")
        kind = self._choice(box, "data_type_display", "Data:", ABSOLUTE, quantities=True)
        self._count_unit(box)
        self._add(GroupBox(self._cfg, self._isotopes))

        box = self._box("Histogram")
        self._bins(box, 1e-6, 1e9, step=5, decimals=6, kind=self._value("data_type_display"))
        self._check(box, "show_curve", "Show Density Curve:")
        self._choice(box, "curve_type", "Curve Type:", CURVES)
        self._check(box, "show_stats", "Show Statistics:")

        limits = self._add(LimitBox(self._cfg, self._input_data, self._isotopes))
        kind.currentIndexChanged.connect(lambda _: limits.show_for(self.collect_one("data_type_display")))
        self._add_axis_boxes("Log X-axis:", "Log Y-axis:", decimals=6, kind=self._value("data_type_display"))

    def collect(self):
        """The settings that the user chose; there is one setting for the line at the median."""
        chosen = super().collect()
        if "show_median_line" in chosen:
            chosen["show_median"] = chosen["show_median_line"]
        return chosen
