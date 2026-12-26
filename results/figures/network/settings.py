"""The settings of the Network figure."""

from results import classifier_view
from results.figures.base import quantities
from results.figures.base.boxes import SampleBox
from results.figures.base.settings import SettingsWindow
from results.figures.base.window import FORMAT, QUANTITIES
from results.figures.network import data


class NetworkSettings(SettingsWindow):
    """The settings of the Network figure."""

    TITLES = {FORMAT: "Network plot format settings",
              QUANTITIES: "Network plot quantities configuration"}
    DEFAULTS = data.DEFAULT_CONFIG

    def _add_quantity_boxes(self):
        self._add_classifier(classifier_view.ARITY_MULTI_KEY)
        box = self._box("Data")
        self._choice(box, "data_type_display", "Data Type:", quantities.ABSOLUTE, quantities=True)
        self._number(box, "r_threshold", "|r| Threshold:", 0.0, 0.99, step=0.05, decimals=2)
        self._number(box, "min_particles", "Min Particles:", 2, 1000)
        box = self._box("Node Size")
        self._check(box, "scale_node_size_by_amount", "Scale node size by data amount:", hint=(
            "Uses log10 scaling within each sample. The smallest valid isotope amount keeps the base node radius."))
        self._choice(box, "node_size_aggregation", "Node Size Aggregation:", data.AMOUNTS, hint=(
            "Sum gives total burden; Mean gives typical contributing-event value.\n"
            "Mean is usually more interpretable for diameter-based data types."))
        low, high = data.GROWTH_LIMITS
        self._number(box, "node_size_max_scale", "Max Node Size Multiplier:", low, high, step=0.1, decimals=2, hint=(
            "Radius of the largest node as a multiple of the smallest (base) node. "
            f"Must be between {low:g}x and {high:g}x. Default {self.DEFAULTS['node_size_max_scale']:g}x."))

    def _add_format_boxes(self):
        box = self._box("Colors")
        self._color(box, "positive_color", "Positive (r>0):")
        self._color(box, "negative_color", "Negative (r<0):")
        self._color(box, "node_color", "Node Color:")
        box = self._box("Display")
        self._number(box, "edge_alpha", "Edge Transparency:", 0.1, 1.0, step=0.1, decimals=1)
        self._number(box, "edge_width_factor", "Edge Width Factor:", 0.5, 10.0, step=0.5, decimals=1)
        self._number(box, "node_radius", "Node Radius:", 0.02, 0.15, step=0.005, decimals=3)
        self._number(box, "layout_radius_factor", "Layout Radius:", 0.15, 0.48, step=0.01, decimals=2)
        self._check(box, "show_labels", "Labels Beside Nodes:", hint="Off: the labels stand in the nodes.")
        self._check(box, "show_edge_count", "Show Edge Count:")
        self._check(box, "show_sample_count", "Show Sample Count:")
        self._check(box, "show_mean_abs_r", "Show Mean |r|:")
        self._label_modes(box)
        self._add(SampleBox(self._cfg, self._input_data))
        self._font_and_export()
