"""The settings of the Pie Chart figure."""

from results import classifier_view
from results.figures.base import quantities
from results.figures.base.boxes import SampleBox
from results.figures.base.particles import is_multi
from results.figures.base.pie_settings import PieSettings, SliceBox
from results.figures.base.window import FORMAT, QUANTITIES
from results.figures.pie_chart import data


class PieChartSettings(PieSettings):
    """The settings of the Pie Chart figure."""

    TITLES = {FORMAT: "Pie chart plot format settings",
              QUANTITIES: "Pie chart plot quantities configuration"}
    DEFAULTS = data.DEFAULT_CONFIG
    WIDTH = 520

    def _add_quantity_boxes(self):
        self._add_classifier(classifier_view.ARITY_PER_KEY)
        box = self._box("Data && Chart Type")
        self._choice(box, "chart_type", "Chart Type:", data.CHARTS)
        self._choice(box, "data_type_display", "Data Type:", quantities.AMOUNTS, quantities=True)
        self._count_unit(box)
        if is_multi(self._input_data):
            box = self._box("Multiple Sample Display")
            self._choice(box, "display_mode", "Mode:", data.DISPLAY_MODES)
        box = self._box("Thresholds")
        self._number(box, "threshold", "Threshold ('Others'):", 0.0, 50.0, step=0.5, decimals=2, suffix=" %")

    def _add_format_boxes(self):
        box = self._box("Labels")
        self._check(box, "show_counts", "Show Particle Counts:")
        self._check(box, "show_data_values", "Show Data Values:")
        self._check(box, "show_percentages", "Show Percentages:")
        self._label_modes(box)
        shares = data.isotope_shares(self._input_data, self._cfg)
        if shares:
            usual = data.slice_colors(shares, self._input_data, self._cfg, chosen=False)
            self._add(SliceBox(self._cfg, usual, "element_colors", "Wedge Colours && Explode Offset", "Element"))
        self._add(SampleBox(self._cfg, self._input_data))
        self._add_pie_boxes()
        self._font_and_export()
