"""The settings of the Molar Ratio figure."""

from results import classifier_view
from results.figures.base.boxes import FontBox, SampleOrder, note
from results.figures.base.layouts import LAYOUTS
from results.figures.base.marks import BANDS
from results.figures.base.particles import is_multi, isotopes, sample_names
from results.figures.base.settings import SettingsWindow
from results.figures.base.window import FORMAT, QUANTITIES
from results.figures.molar_ratio.data import DEFAULT_CONFIG, KINDS


class MolarRatioSettings(SettingsWindow):
    """What the Molar Ratio figure shows and how it looks."""

    TITLES = {FORMAT: "Molar ratio plot format settings", QUANTITIES: "Molar ratio quantities configuration"}
    DEFAULTS = DEFAULT_CONFIG

    def _add_format_boxes(self):
        self._label_modes(self._box("Label Display"))
        self._add(FontBox(self._cfg))

        box = self._box("Plot Options")
        self._number(box, "alpha", "Transparency:", 0.1, 1.0, step=0.1, decimals=1)
        self._check(box, "bin_borders", "Bin Borders:")
        self._frame(box)
        self._grid()

        box = self._box("Statistical Overlays  (applied to all subplots)")
        self._statistics(box)
        self._band(box, BANDS)

        box = self._box("Reference Line")
        self._line(box, "Line:", "show_ref_line", "ref_line")
        self._number(box, "ref_line_value", "Value:", 0.0001, 999999, decimals=4)
        self._text(box, "ref_line_label", "Label:", empty="Auto  (e.g.  Mg:Al = 1)")

        self._sample_colors()

    def _add_quantity_boxes(self):
        self._add_classifier(classifier_view.ARITY_MULTI_KEY)

        box = self._box("Element Selection for Ratio")
        names = isotopes(self._input_data)
        self._choice(box, "numerator_element", "Numerator:", names)
        self._choice(box, "denominator_element", "Denominator:", names)
        self._choice(box, "data_type_display", "Type:", KINDS, quantities=True)

        box = self._box("Ratio Calculation")
        box.addRow(note("Zero/nonpositive/missing/invalid values are skipped by design."))
        self._outliers(box)

        if is_multi(self._input_data):
            self._choice(self._box("Multiple Sample Display"), "display_mode", "Display Mode:", LAYOUTS)

        box = self._box("Histogram")
        self._bins(box, 0.01, 100.0, step=0.05)
        self._count_unit(box)
        self._check(box, "show_curve", "Density Curve:")
        self._check(box, "show_stats", "Statistics Box:")

        self._add_axis_boxes(decimals=6)
        if is_multi(self._input_data):
            self._add(SampleOrder(self._cfg, sample_names(self._input_data)))
