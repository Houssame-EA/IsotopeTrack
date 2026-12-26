"""The settings of the Isotope Ratio figure."""

from results import classifier_view, mass_bias
from results.figures.base.boxes import FontBox, SampleOrder
from results.figures.base.layouts import LAYOUTS
from results.figures.base.marks import SAVED_BANDS
from results.figures.base.particles import is_multi, isotopes, sample_names
from results.figures.base.settings import SettingsWindow
from results.figures.base.window import FORMAT, QUANTITIES
from results.figures.isotope_ratio.correction import EXPONENTIAL
from results.figures.isotope_ratio.data import DEFAULT_CONFIG, KINDS
from results.mass_bias_widget import MassBiasSetupWidget, gather
from results.particle_reader import sample_names as names_of_particles

CORRECTION = "correction"
"""The settings of the correction for mass bias, which open from the right-click menu."""


class IsotopeRatioSettings(SettingsWindow):
    """What the Isotope Ratio figure shows and how it looks."""

    TITLES = {FORMAT: "Isotopic ratio plot format settings", QUANTITIES: "Isotopic ratio quantities configuration",
              CORRECTION: "Isotopic ratio isotope correction"}
    DEFAULTS = DEFAULT_CONFIG

    def __init__(self, config, input_data, parent=None, scope=QUANTITIES, all_isotopes=(), windows=()):
        """Make the window.

        Args:
            config (dict): The settings as they are now.
            input_data (dict | None): The particles that the figure shows.
            parent (QWidget | None): The window of the figure.
            scope (str): ``FORMAT``, ``QUANTITIES`` or ``CORRECTION``.
            all_isotopes (Iterable[str]): All isotopes that were measured, for
                the reference of the correction.
            windows (Iterable): The main windows, for the signals of the samples.
        """
        self._all_isotopes, self._windows = list(all_isotopes), list(windows)
        super().__init__(config, input_data, parent, scope)

    def _add_boxes(self):
        if self._scope == CORRECTION:
            self._add(CorrectionBox(self._cfg, self._input_data, self._all_isotopes, self._windows))
            self.resize(760, 700)
        else:
            super()._add_boxes()

    def _add_format_boxes(self):
        self._add(FontBox(self._cfg))
        box = self._box("Reference Lines")
        self._check(box, "show_natural_line", "Natural Abundance Line:")
        self._check(box, "show_standard_line", "Standard Ratio Line:", "The ratio of the two calibrations")
        self._check(box, "show_mean_line", "Mean Ratio Line:")
        self._check(box, "show_median_line", "Median Ratio Line:")
        self._check(box, "show_mode_line", "Mode Ratio Line:", (
            "The most common ratio: where a smooth curve through the ratios is highest"))
        self._check(box, "show_confidence_intervals", "Poisson 95 % CI (±2σ):", (
            "Where 95 % of the ratios are expected from the counting statistics alone"))

        box = self._box("Plot Options")
        self._label_modes(box)
        self._markers(box)
        if not is_multi(self._input_data):
            self._color(box, "single_sample_color", "Marker Color:")
        self._frame(box)
        self._grid()
        self._band(self._box("Horizontal Band"), SAVED_BANDS, "Band:")
        self._limit()
        self._sample_colors()

    def _add_quantity_boxes(self):
        self._add_classifier(classifier_view.ARITY_MULTI_KEY)
        names = isotopes(self._input_data)
        box = self._box("Isotopes")
        self._choice(box, "element1", "Numerator (A):", names)
        self._choice(box, "element2", "Denominator (B):", names)
        self._choice(box, "x_axis_element", "X-axis Isotope:", names)
        self._choice(box, "data_type_display", "X-axis Data:", KINDS, quantities=True)
        self._choice(box, "color_element", "Color by (3rd):", {"": "None", **{name: name for name in names}})
        if is_multi(self._input_data):
            self._choice(self._box("Multiple Sample Display"), "display_mode", "Display Mode:", LAYOUTS)
        box = self._box("Filtering")
        self._outliers(box)
        self._saturation(box)
        self._add_axis_boxes("Log X-axis:", "Log Y-axis:", cut=False)
        if is_multi(self._input_data):
            self._add(SampleOrder(self._cfg, sample_names(self._input_data)))


class CorrectionBox:
    """The correction for mass bias, with the reference of every measured sample.

    Args:
        config (dict): The settings of the figure.
        input_data (dict | None): The particles that the figure shows.
        all_isotopes (list[str]): The isotopes that can be the reference.
        windows (list): The main windows, for the signals of the samples.
    """

    def __init__(self, config, input_data, all_isotopes, windows):
        self._config, self._input_data = config, input_data or {}
        self._isotopes, self._windows = all_isotopes, windows
        self._widget = None

    def build(self):
        """Make the box; the reference of an older project is typed in."""
        setup = mass_bias.setup_of(self._config)
        if "mass_bias" not in self._config and self._config.get("correction_method") == EXPONENTIAL:
            setup.update(method="exponential", mode="value", ref_num=self._config.get("ref_isotope_num") or "",
                         ref_den=self._config.get("ref_isotope_den") or "",
                         certified=float(self._config.get("ref_certified_ratio") or 0),
                         typed=float(self._config.get("ref_measured_ratio") or 0))
        samples, groups = self._measured()
        means, times = gather(samples, self._input_data.get("mean_signal"), self._windows)
        self._widget = MassBiasSetupWidget(
            setup, self._isotopes, samples, groups, means, times,
            ratio=(self._config.get("element1") or "", self._config.get("element2") or ""))
        return self._widget

    def _measured(self):
        """The measured samples behind the particles, and the plotted ones that are several of them.

        Returns:
            tuple[list, dict]: The names of the measured samples, and name of a
            plotted sample → those of the measured ones.
        """
        samples, groups = [], {}
        particles = self._input_data.get("particle_data")
        pairs = zip(*names_of_particles(particles)) if particles else ()
        for plotted, measured in dict.fromkeys(pairs):
            if measured:
                groups.setdefault(plotted, []).append(measured)
                samples.append(measured)
        return list(dict.fromkeys(samples)), {
            plotted: measured for plotted, measured in groups.items() if measured != [plotted]}

    def collect(self):
        """The setup, which takes the place of the settings of an older project."""
        return {"mass_bias": self._widget.setup(), "per_sample_correction": False, "correction_method": "None"}
