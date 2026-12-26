"""The settings of the Element Bar Chart figure."""

from results import classifier_view
from results.figures.bar_chart.data import DEFAULT_CONFIG, LAYOUTS
from results.figures.base.boxes import FontBox, IsotopeBox, SampleOrder, note
from results.figures.base.order import SORTINGS
from results.figures.base.particles import is_multi, sample_names
from results.figures.base.settings import SettingsWindow
from results.figures.base.values import isotopes_in
from results.figures.base.window import FORMAT, QUANTITIES

DOUBLE_COUNT = (
    "Note: the classifier's overlap mode is \"double count\": a particle that is in more than one group is "
    "counted once in each of them, so the bars can add up to more than the number of particles.")

GROUP_ORDER = (
    "Note: a classifier group stands where the mean mass of the isotopes in its particles is, among the "
    "isotopes of a similar mass.")


class BarChartSettings(SettingsWindow):
    """What the Element Bar Chart figure shows and how it looks."""

    TITLES = {FORMAT: "Element bar chart format settings", QUANTITIES: "Element bar chart quantities configuration"}
    DEFAULTS = DEFAULT_CONFIG

    def _add_format_boxes(self):
        self._add(FontBox(self._cfg))
        box = self._box("Plot Options")
        self._label_modes(box)
        self._check(box, "show_values", "Values on Bars:")
        self._frame(box)
        self._grid()
        self._limit()
        self._add(IsotopeBox(self._cfg, self._input_data, isotopes_in(self._input_data, self._cfg)))
        self._sample_colors()

    def _add_quantity_boxes(self):
        self._add_classifier(classifier_view.ARITY_PER_KEY)
        box = self._box("Bars")
        if classifier_view.is_classifier_stream(self._input_data):
            if classifier_view.is_double_count(self._input_data):
                box.addRow(note(DOUBLE_COUNT, warning=True))
            box.addRow(note(GROUP_ORDER))
        if is_multi(self._input_data):
            self._choice(box, "display_mode", "Display Mode:", LAYOUTS)
        self._choice(box, "sort_bars", "Sort Bars:", SORTINGS)
        self._count_unit(box)
        self._number(box, "min_particle_count", "Min Particle Count:", 0, 100000, suffix=" particles", hint=(
            "Leave out isotopes with fewer particles than this.\n0 shows all of them."))
        self._add_axis_boxes(log_x="", log_y="Log Y-axis:")
        if is_multi(self._input_data):
            self._add(SampleOrder(self._cfg, sample_names(self._input_data)))

    def collect(self):
        """The settings that the user chose, with the look also where version 1.15 keeps it."""
        chosen = super().collect()
        if "font_family" in chosen:
            size = chosen["font_size"]
            chosen["plot_format_settings"] = {
                "global_font_family": chosen["font_family"], "axis_font_size": size, "title_font_size": size,
                "legend_font_size": size, "global_bold": chosen["font_bold"], "global_italic": chosen["font_italic"],
                **{key: chosen[key] for key in ("font_color", "bg_color", "show_x_grid", "show_y_grid", "grid_alpha")}}
        return chosen
