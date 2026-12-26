"""The settings of the Correlation Matrix figure."""

from PySide6.QtWidgets import QLabel

from results import classifier_view
from results.figures.base import quantities
from results.figures.base.particles import is_multi
from results.figures.base.settings import SettingsWindow
from results.figures.base.window import FORMAT, QUANTITIES
from results.figures.matrix import data

NOT_COLORS = ("work in progress - a matrix cell is an aggregate, not a particle, "
              "so there is nothing to colour yet")
"""Why the groups of a classifier cannot colour the cells: a cell stands for many particles."""


class MatrixSettings(SettingsWindow):
    """The settings of the Correlation Matrix figure."""

    TITLES = {FORMAT: "Correlation matrix plot format settings",
              QUANTITIES: "Correlation matrix plot quantities configuration"}
    DEFAULTS = data.DEFAULT_CONFIG

    def _add_format_boxes(self):
        box = self._box("Display")
        self._check(box, "show_values", "Show r Values:")
        self._check(box, "show_diagonal", "Show Diagonal:")
        self._choice(box, "colormap", "Colormap:", data.COLORMAPS)
        self._label_modes(box)
        self._number(box, "x_rotation", "X Label Rotation:", 0, 90, suffix="°")
        self._font_and_export()

    def _add_quantity_boxes(self):
        self._add_classifier(classifier_view.ARITY_MATRIX, disabled_roles={classifier_view.ROLE_ENCODE: NOT_COLORS})
        role = self.classifier.role_combo
        box = self._box("Zero Handling")
        self._choice(box, data.ZERO_MODE_CONFIG_KEY, "Correlate over:", data.ZERO_MODE_LABELS, hint=(
            "Which particles a pair is correlated over.\n\n"
            "This changes the QUESTION, not just the filtering: once\n"
            "zeros are included, Pearson r increasingly measures whether\n"
            "two things OCCUR TOGETHER rather than whether their amounts\n"
            "scale together. Both are legitimate; they are not the same."))
        box = self._box("Data")
        self._choice(box, "data_type_display", "Data Type:", quantities.ABSOLUTE, quantities=True)
        self._number(box, "min_particles", "Min Particles:", 2, 10_000_000, hint=(
            "A pair is only correlated when both elements are detected together\n"
            "in at least this many particles. Pairs below the cut-off stay blank.\n"
            "The plot header reports how many pairs survive."))
        self._number(box, "r_threshold", "|r| Threshold:", 0.0, 0.99, step=0.05, decimals=2)
        self._choice(box, "cell_label", "Cell Label:", data.CELL_LABELS, hint=(
            "What each cell prints when Show r Values is on.\n"
            "Particle count shows how many particles carry both elements,\n"
            "which is the number Min Particles is compared against."))
        if role is not None:
            self._add_classifier_boxes(role)
        if is_multi(self._input_data):
            self._add_samples_box(role)

    def _add_classifier_boxes(self, role):
        """Add what the groups of a classifier need.

        Args:
            role (QComboBox): How the groups are shown.
        """
        box = self._box("Classifier Cells")
        self._check(box, data.PART_WHOLE_IN_STATS_KEY, "Count part-whole cells toward mean |r|:", hint=(
            "A group's value is a sum over isotopes, so correlating it\n"
            "against one of its own components is inflated by\n"
            f"construction (marked '{data.TRIVIALITY_MARKER}' on the plot).\n"
            "Off by default so the header's mean |r| reflects findings\n"
            "rather than arithmetic."))
        names = list(classifier_view.bucket_registry(self._input_data))
        if is_multi(self._input_data) and names:
            box = self._box("Panel Group")
            box.addRow(QLabel("Which classifier group to show, one matrix per sample:"))
            group = self._choice(box, data.PANEL_GROUP_CONFIG_KEY, "Group:", {name: name for name in names})
            self._only_with(role, group, lambda shown: shown == classifier_view.ROLE_FACET, (
                "Only applies under PANELS -- other roles don't show one classifier group at a time."))

    def _add_samples_box(self, role):
        """Add how several samples are arranged.

        Args:
            role (QComboBox | None): How the groups of a classifier are shown.
        """
        box = self._box("Multi-Sample Display")
        mode = self._choice(box, "display_mode", "Display Mode:", data.DISPLAY_MODES)
        if role is not None:
            self._only_with(role, mode, lambda shown: shown != classifier_view.ROLE_FACET, (
                "Unavailable under PANELS — that role already lays the figure out as one matrix "
                "per sample for the selected group."))
