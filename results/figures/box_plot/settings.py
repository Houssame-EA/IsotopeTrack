"""The settings of the Box Plot figure."""

from results import classifier_view
from results.figures.base.boxes import FontBox, IsotopeBox, SampleOrder
from results.figures.base.marks import SAVED_BANDS, TYPED
from results.figures.base.order import SORTINGS
from results.figures.base.particles import is_multi, sample_names
from results.figures.base.quantities import ABSOLUTE
from results.figures.base.settings import SettingsWindow
from results.figures.base.values import isotopes_in
from results.figures.base.window import FORMAT, QUANTITIES
from results.figures.box_plot.data import (
    DEFAULT_CONFIG,
    LAYOUTS,
    layout_of,
)
from results.figures.box_plot.shapes import BOX_ON_VIOLIN, DOTS, HALVES, SHAPES, VIOLIN


class BoxPlotSettings(SettingsWindow):
    """What the Box Plot figure shows and how it looks."""

    TITLES = {FORMAT: "Box plot format settings", QUANTITIES: "Box plot quantities configuration"}
    DEFAULTS = DEFAULT_CONFIG

    def _begin(self):
        self._cfg["display_mode"] = layout_of(self._cfg)

    def _add_format_boxes(self):
        self._add(FontBox(self._cfg))
        box = self._box("Shape")
        shape = self._choice(box, "plot_shape", "Shape:", SHAPES.keys())
        self._number(box, "plot_width", "Width:", 0.1, 2.0, step=0.1, decimals=1)
        self._number(box, "alpha", "Transparency:", 0.1, 1.0, step=0.1, decimals=1)
        smooth = self._number(box, "violin_bandwidth", "Violin Bandwidth:", 0.01, 2.0, step=0.05, decimals=2)
        self._only_with(shape, smooth, lambda chosen: chosen in (VIOLIN, BOX_ON_VIOLIN, HALVES), "For violins")
        jitter = self._number(box, "strip_jitter", "Strip Jitter:", 0.0, 0.5, step=0.05, decimals=2)
        self._only_with(shape, jitter, lambda chosen: chosen == DOTS, "For the strip plot")

        box = self._box("Plot Options")
        self._label_modes(box)
        self._check(box, "show_mean", "Show Mean:")
        self._check(box, "show_median", "Show Median:")
        self._check(box, "show_outliers", "Show Outliers:")
        self._check(box, "show_stats", "Show Statistics:")
        self._frame(box)
        self._grid(whole=255)

        box = self._box("Statistical Overlays")
        self._band(box, {**SAVED_BANDS, TYPED: TYPED}, "Horizontal Band:")
        self._limit(self._value("data_type_display"))

        self._add(IsotopeBox(self._cfg, self._input_data, isotopes_in(self._input_data, self._cfg)))
        self._sample_colors()

    def _add_quantity_boxes(self):
        self._add_classifier(classifier_view.ARITY_PER_KEY)
        box = self._box("Data")
        self._choice(box, "data_type_display", "Type:", ABSOLUTE, quantities=True)
        if is_multi(self._input_data):
            self._choice(box, "display_mode", "Display Mode:", LAYOUTS)
        self._choice(box, "sort_categories", "Sort Categories:", SORTINGS)
        self._number(box, "min_particle_count", "Min Particle Count:", 0, 100000, suffix=" particles", hint=(
            "Leave out isotopes with fewer particles than this.\n0 shows all of them."))
        self._outliers(self._box("Outlier Filtering"))
        self._add_axis_boxes(log_x="", log_y="Log Y-axis:")
        if is_multi(self._input_data):
            self._add(SampleOrder(self._cfg, sample_names(self._input_data)))
