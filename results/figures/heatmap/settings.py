"""The settings of the Heatmap figure."""

from PySide6.QtWidgets import QLabel

from results import classifier_view
from results.figures.base import quantities
from results.figures.base.boxes import SampleBox
from results.figures.base.particles import is_multi
from results.figures.base.settings import SettingsWindow
from results.figures.base.window import FORMAT, QUANTITIES
from results.figures.heatmap import data
from widget.colors import colorheatmap


class HeatmapSettings(SettingsWindow):
    """The settings of the Heatmap figure."""

    TITLES = {FORMAT: "Heatmap plot format settings",
              QUANTITIES: "Heatmap plot quantities configuration"}
    DEFAULTS = data.DEFAULT_CONFIG

    # ── What the figure shows ──────────────────────────────────────────

    def _add_quantity_boxes(self):
        self._add_classifier(classifier_view.ARITY_HEATMAP)
        role = self.classifier.role_combo
        if role is not None:
            self._add_classifier_boxes(role)
        if is_multi(self._input_data):
            mode = self._choice(self._box("Multiple Sample Display"), "display_mode", "Display Mode:",
                                data.DISPLAY_MODES)
            if role is not None:
                self._only_with(role, mode, lambda shown: shown != classifier_view.ROLE_FACET, (
                    "Unavailable under PANELS — that role already defines its own "
                    "layout (one subplot per sample, for the selected group)."))
        box = self._box("Data Type")
        self._choice(box, "data_type_display", "Data Type:", (*quantities.AMOUNTS, *quantities.SHARES),
                     quantities=True)
        self._count_unit(box)
        self._choice(box, "cell_stat", "Cell value:", data.CENTERS)
        self._choice(box, "cell_spread", "Show spread:", data.SPREADS)
        self._check(box, "log_scale", "Log scale:")
        self._add_filter_boxes()

    def _add_classifier_boxes(self, role):
        """Add what the groups of a classifier need.

        Args:
            role (QComboBox): How the groups are shown.
        """
        box = self._box("Group Cell Denominator")
        which = self._choice(box, classifier_view.DENOMINATOR_CONFIG_KEY, "Particles:", {
            one: classifier_view.DENOMINATOR_LABELS.get(one, one)
            for one in (classifier_view.DENOMINATOR_WHOLE_GROUP, classifier_view.DENOMINATOR_DETECTED_ONLY)})
        self._only_with(role, which, lambda shown: shown == classifier_view.ROLE_SERIES, (
            "Only applies under GROUPS -- every other role already shows real particles/isotopes directly, "
            "with no per-group cell value for this to affect."))
        names = list(classifier_view.bucket_registry(self._input_data))
        if is_multi(self._input_data) and names:
            box = self._box("Panel Group")
            box.addRow(QLabel("Which classifier group to show, one subplot per sample:"))
            group = self._choice(box, data.PANEL_GROUP_CONFIG_KEY, "Group:", {name: name for name in names})
            self._only_with(role, group, lambda shown: shown == classifier_view.ROLE_FACET, (
                "Only applies under PANELS -- other roles don't show one classifier group at a time."))

    def _add_filter_boxes(self):
        """Add which rows are shown, and in which order."""
        box = self._box("Element Search && Filter")
        self._text(box, "search_element", "Search:", empty="e.g. Fe, Ti (order doesn't matter)")
        self._check(box, "filter_combinations", "Show selected elements present (partial match):")
        self._check(box, "filter_exact_match", "Show selected elements only (exact match):")
        self._number(box, "min_particles", "Min particles:", 1, 1000)
        self._number(box, "min_mass_percent", "Min mass share:", 0, 100, step=0.1, decimals=3, suffix=" %")
        box = self._box("Combinations")
        how = self._choice(box, "sort_by", "Rank combinations by:", data.SORTS)
        element = self._text(box, "sort_element", "Element to rank by:", empty="e.g. Pb", hint=(
            "Total: combinations are ranked by the summed amount of this element over "
            "their particles. Mean: by its average amount in one particle, whatever "
            "the number of particles. Both in the heatmap's data type (mass, moles or counts)"))
        self._only_with(how, element, lambda chosen: chosen in (data.BY_TOTAL, data.BY_MEAN), (
            "Only for the total or the mean of one element."))
        self._number(box, "start_range", "Start:", 1, 1000)
        self._number(box, "end_range", "End:", 2, 1000)
        self._number(box, "max_label_elements", "Max elements in label:", 0, 50, at_lowest="All", hint=(
            "Longest row label: only the elements with the most signal in that "
            "combination are named, followed by '...'. Columns are not removed"))

    # ── How the figure looks ───────────────────────────────────────────

    def _add_format_boxes(self):
        box = self._box("Display")
        self._label_modes(box)
        self._check(box, "show_numbers", "Show numbers:")
        self._check(box, "show_colorbar", "Show colorbar:")
        if classifier_view.is_classifier_stream(self._input_data):
            self._check(box, "show_group_expression", "Show expression next to group label:", hint=(
                "GROUPS role only. Unclassified has no expression, so nothing is added to its label either way."))
        box = self._box("Colors")
        self._choice(box, "colorscale", "Color scale:", colorheatmap)
        self._check(box, "use_custom_range", "Custom range:")
        self._number(box, "vmin", "vmin:", -1e9, 1e9, decimals=3)
        self._number(box, "vmax", "vmax:", -1e9, 1e9, decimals=3)
        box = self._box("Cell Appearance")
        self._number(box, "x_rotation", "X label rotation:", 0, 90, suffix="°", hint=(
            "At 0° the labels are turned by the figure when they do not fit next to each other."))
        self._number(box, "annotation_fontsize", "Annotation font size:", 0, 24, at_lowest="Auto")
        self._number(box, "cell_linewidth", "Cell border width:", 0, 5, step=0.25, decimals=2, at_lowest="Off")
        self._add(SampleBox(self._cfg, self._input_data))
        self._font_and_export()
