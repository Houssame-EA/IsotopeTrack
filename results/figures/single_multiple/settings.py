"""The settings of the Single/Multiple figure."""

from results import classifier_view
from results.figures.base.boxes import ExportBox, FontBox
from results.figures.base.particles import is_multi
from results.figures.base.pie_settings import PieSettings
from results.figures.base.window import FORMAT, QUANTITIES
from results.figures.single_multiple import data
from widget.colors import colorheatmap


class SingleMultipleSettings(PieSettings):
    """The settings of the Single/Multiple figure."""

    TITLES = {FORMAT: "Single/multiple plot format settings",
              QUANTITIES: "Single/multiple plot quantities configuration"}
    DEFAULTS = data.DEFAULT_CONFIG
    WIDTH = 500

    def _add_quantity_boxes(self):
        self._add_classifier(classifier_view.ARITY_KEY_SET)
        chart = self._choice(self._box("Visualization"), "visualization_type", "Type:", data.CHARTS)
        box = self._box("Units")
        self._choice(box, "quantity_basis", "Quantity Basis:", data.BASES, quantities=True)
        self._check(box, "show_all_quantities", "Show All Quantities:")
        self._check(box, "use_particles_per_ml", "Use Particles/mL:", hint=(
            "Needs a transport rate. Every sample counts with its own analysed volume and\n"
            "its dilution from Tools → Dilution Factor."))
        if is_multi(self._input_data):
            self._choice(self._box("Multiple Sample Display"), "display_mode", "Mode:", data.DISPLAY_MODES)
        box = self._box("Thresholds")
        self._number(box, "single_threshold", "Single Threshold:", 0, 10, step=0.1, decimals=2, suffix="%")
        self._number(box, "multiple_threshold", "Multiple Threshold:", 0, 10, step=0.1, decimals=2, suffix="%")
        log = self._check(self._box("Heatmap Quantity Settings"), "use_log_scale", "Log Scale:")
        self._only_with(chart, log, lambda kind: kind == data.HEATMAPS, "Log scale is only available for heatmap view.")

    def _add_format_boxes(self):
        box = self._box("Pie Chart Settings")
        self._check(box, "show_percentages", "Show %:")
        self._check(box, "explode_slices", "Explode Slices:")
        box = self._box("Heatmap Settings")
        self._check(box, "show_values", "Show Values on Cells:")
        self._choice(box, "cell_value_display", "Cell Value:", data.CELLS)
        self._choice(box, "colormap", "Colormap:", [*dict.fromkeys(("YlGn", *colorheatmap))])
        self._label_modes(self._box("Labels"))
        self._add(FontBox(self._cfg))
        self._add_pie_boxes()
        self._add(ExportBox(self._cfg))
