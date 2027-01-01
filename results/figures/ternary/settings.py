"""The settings of the Ternary figure."""

from results import classifier_view
from results.figures.base.boxes import SampleBox
from results.figures.base.palette import get_sample_color
from results.figures.base.particles import is_multi, is_still_there
from results.figures.base.settings import SettingsWindow
from results.figures.base.values import isotopes_in
from results.figures.base.window import FORMAT, QUANTITIES
from results.figures.ternary import data
from utils.unit import units

COLORMAPS = (
    "YlGn", "viridis", "plasma", "inferno", "magma", "cividis",
    "YlOrRd", "BuPu", "GnBu", "PuBu", "YlGnBu", "PuBuGn",
    "Blues", "Greens", "Oranges", "Reds", "Purples", "Greys",
    "coolwarm", "RdYlBu", "Spectral", "turbo", "jet",
)

CORNERS = ("Left Corner:", "Right Corner:", "Upper Corner:")


class TernarySettings(SettingsWindow):
    """The settings of the Ternary figure."""

    TITLES = {FORMAT: "Ternary plot format settings",
              QUANTITIES: "Ternary plot quantities configuration"}
    DEFAULTS = data.DEFAULT_CONFIG

    # ── What the figure shows ──────────────────────────────────────────

    def _add_quantity_boxes(self):
        self._add_classifier(classifier_view.ARITY_MULTI_KEY)
        layout = None
        if is_multi(self._input_data):
            layout = self._choice(self._box("Multiple Sample Display"), "display_mode", "Display Mode:",
                                  data.DISPLAY_MODES)
        chosen = [self._value(key) for key in (*data.ISOTOPES, "color_isotope", "tribin_color_isotope")]
        kept = [name for name in chosen if name and is_still_there(self._input_data, name)]
        isotopes = list(dict.fromkeys([*isotopes_in(self._input_data, self._cfg), *kept]))
        box = self._box("Isotopes")
        for key, label in zip(data.ISOTOPES, CORNERS):
            self._choice(box, key, label, {"": "-- Select --", **{name: name for name in isotopes}})
        self._choice(box, "data_type_display", "Composition Basis:", tuple(data.BASES))
        box = self._box("Plot")
        kind = self._choice(box, "plot_type", "Plot Type:", data.PLOT_TYPES)
        if layout is not None:
            self._only_with(layout, kind, lambda chosen: chosen != data.OVERLAID, (
                "Overlaid samples are always shown as dots."))
        self._add_color_boxes(kind, layout, isotopes)
        box = self._box("Filtering")
        self._choice(box, "element_filter_mode", "Element Filter:", data.FILTERS)
        self._number(box, "min_total", "Min Total (sum of the three):", 0.0, 1e9, decimals=2)
        self._number(box, "max_particles", "Max Particles:", 1, 100_000_000)

    def _add_color_boxes(self, kind, layout, isotopes):
        """Add what the colours stand for, in a box for each type of plot.

        Args:
            kind (QComboBox): The type of the plot.
            layout (QComboBox | None): How several samples are shown.
            isotopes (list[str]): The isotopes to choose from.
        """
        names = {"": "(None)", **{name: name for name in isotopes}}
        amounts = {key: units.relabel(label) for key, label in data.AMOUNTS.items()}
        dots = self._box("Colors of the Dots")
        what = self._choice(dots, "color_source", "Color Mode:", {
            data.OF_PARTICLE: "Particle quantity", data.OF_ISOTOPE: "Isotope measurement"})
        total = self._choice(dots, "color_particle_quantity", "Quantity:", {
            key: units.relabel(label) for key, label in data.TOTALS.items()})
        isotope = self._choice(dots, "color_isotope", "Isotope:", names)
        amount = self._choice(dots, "color_isotope_data_type", "Data Type:", amounts)
        self._only_with(what, total, lambda chosen: chosen == data.OF_PARTICLE, "Only for the whole particle.")
        for field in (isotope, amount):
            self._only_with(what, field, lambda chosen: chosen == data.OF_ISOTOPE, "Only for one isotope.")
        cells = self._box("Colors of the Triangles")
        what = self._choice(cells, "tribin_color_mode", "Color Mode:", {
            data.NUMBER: "Number of particles in each triangle", data.OF_ISOTOPE: "Isotope measurement (mean)"})
        for field in (self._choice(cells, "tribin_color_isotope", "Isotope:", names),
                      self._choice(cells, "tribin_color_data_type", "Data Type:", amounts)):
            self._only_with(what, field, lambda chosen: chosen == data.OF_ISOTOPE, "Only for one isotope.")

        def show():
            with_dots = kind.currentText() == data.DOTS or bool(layout and layout.currentText() == data.OVERLAID)
            dots.parentWidget().setVisible(with_dots)
            cells.parentWidget().setVisible(not with_dots)

        for choice in filter(None, (kind, layout)):
            choice.currentIndexChanged.connect(show)
        show()
        self._check(self._box("Color Scale"), "color_log_scale", "Log₁₀ Color Scale:")

    # ── How the figure looks ───────────────────────────────────────────

    def _add_format_boxes(self):
        self._label_modes(self._box("Labels"))
        box = self._box("Plot Style")
        if data.in_cells(self._input_data, self._cfg):
            self._number(box, "tribin_side_pct", "Triangle Side:", 1.0, 25.0, step=0.5, decimals=1, suffix=" %", hint=(
                "Side of the small triangles, in percent of the side of the large one"))
            self._number(box, "tribin_alpha", "Triangle Opacity:", 0.1, 1.0, step=0.1, decimals=2)
        else:
            self._number(box, "marker_size", "Marker Size:", 1, 100)
            self._number(box, "marker_alpha", "Marker Opacity:", 0.1, 1.0, step=0.1, decimals=2)
        self._choice(box, "colormap", "Color Map:", COLORMAPS)
        self._check(box, "show_colorbar", "Show Color Bar:")
        self._check(box, "show_grid", "Show Grid:")
        box = self._box("Axis Colors")
        self._check(box, "colored_axes", "Color Axes:")
        for key, isotope, corner in zip(("axis_a_color", "axis_b_color", "axis_c_color"), data.ISOTOPES, CORNERS):
            self._color(box, key, f"{self._value(isotope) or corner.strip(':')}:")
        box = self._box("Average Point")
        self._check(box, "show_average_point", "Show Average:")
        self._check(box, "show_average_text", "Show Statistics:", hint="Mean and standard deviation of the shares")
        self._check(box, "show_confidence_ellipse", "Show 2σ Ellipse:", hint=(
            "Two standard deviations around the average in every direction; "
            "about 86 % of the particles when they are spread normally"))
        self._number(box, "average_point_size", "Average Marker Size:", 20, 300)
        self._color(box, "average_point_color", "Average Color:")
        colors = {"sample_colors": "Color", "sample_mean_colors": "Average"} if is_multi(self._input_data) else {}
        self._add(SampleBox(self._cfg, self._input_data, colors=colors, default=self._sample_color))
        self._font_and_export()

    def _sample_color(self, setting, name, place):
        """The usual colour of the dots of a sample; its average has the colour of the dots."""
        return get_sample_color(name, place, self._cfg if setting == "sample_mean_colors" else {})
