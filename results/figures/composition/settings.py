"""The settings of the Composition figure."""

from results import classifier_view
from results.figures.base import quantities
from results.figures.base.boxes import SampleBox
from results.figures.base.particles import is_multi
from results.figures.base.pie_settings import PieSettings, SliceBox
from results.figures.base.window import FORMAT, QUANTITIES
from results.figures.composition import data

MOST_ROWS = 15
"""How many combinations have a row for their colour."""


class CompositionSettings(PieSettings):
    """The settings of the Composition figure."""

    TITLES = {FORMAT: "Element composition plot format settings",
              QUANTITIES: "Element composition plot quantities configuration"}
    DEFAULTS = data.DEFAULT_CONFIG
    WIDTH = 540

    def _add_quantity_boxes(self):
        self._add_classifier(classifier_view.ARITY_KEY_SET)
        box = self._box("Analysis && Data Type")
        self._choice(box, "analysis_type", "Analysis:", data.ANALYSES)
        self._choice(box, "data_type_display", "Data Type:", quantities.AMOUNTS, quantities=True)
        self._count_unit(box)
        if is_multi(self._input_data):
            box = self._box("Multiple Sample Display")
            self._choice(box, "display_mode", "Mode:", data.DISPLAY_MODES)
        box = self._box("Thresholds")
        self._number(box, "particle_threshold", "Min Particles:", 1, 10_000)
        self._number(box, "percentage_threshold", "Min Percentage:", 0.0, 50.0, step=0.5, decimals=2, suffix=" %")

    def _add_format_boxes(self):
        box = self._box("Labels")
        self._label_modes(box)
        self._check(box, "show_data_values", "Show Data Values:")
        self._check(box, "show_counts", "Show Counts:")
        self._check(box, "show_percentages", "Show Percentages:")
        self._check(box, "show_element_percentages", "Show Element % in Combos:")
        shares = data.combination_shares(self._input_data, self._cfg)
        if shares:
            usual = list(data.slice_colors(shares, self._cfg, chosen=False).items())[:MOST_ROWS]
            self._add(SliceBox(self._cfg, dict(usual), "combination_colors",
                               f"Wedge Colours && Explode (Top {MOST_ROWS})", "Combination"))
        self._add(SampleBox(self._cfg, self._input_data))
        self._add_pie_boxes()
        self._font_and_export()
