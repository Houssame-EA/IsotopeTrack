"""The ratios that the Isotope Ratio figure shows."""

from dataclasses import dataclass

import numpy as np
from scipy import stats

from results.figures.base.defaults import FONT, PLOT
from results.figures.base.layouts import OVERLAID
from results.figures.base.marks import BAND, LIMIT
from results.figures.base.quantities import field_of
from results.figures.base.values import not_saturated
from results.figures.isotope_ratio.correction import OLDER, factors_for
from results.figures.pairs import isotope_columns
from results.particle_reader import sample_names

KINDS = ("Counts", "Element Mass (fg)", "Particle Mass (fg)", "Element Moles (fmol)", "Particle Moles (fmol)")
"""The kinds of data that the x axis can show."""

DEFAULT_CONFIG = {
    "element1": "",
    "element2": "",
    "x_axis_element": "",
    "color_element": "",
    "label_mode": "Symbol",
    "element_name_mappings": {},
    "data_type_display": "Counts",
    **OLDER,
    "per_sample_correction": False,
    "sample_correction_configs": {},
    "show_equation": True,
    "natural_ratio": 1.0,
    "standard_ratio": 1.0,
    "show_natural_line": False,
    "show_standard_line": False,
    "show_mean_line": True,
    "show_median_line": False,
    "show_mode_line": False,
    "filter_zeros": True,
    "filter_outliers": False,
    "outlier_percentile": 99.0,
    "filter_saturated": False,
    "saturation_threshold": 9999999.0,
    "log_x": False,
    "log_y": False,
    "auto_x": True,
    "x_min": 0.0,
    "x_max": 99999999.0,
    "auto_y": True,
    "y_min": 0.0,
    "y_max": 100.0,
    "show_confidence_intervals": True,
    "marker_size": 8,
    "marker_alpha": 0.7,
    "single_sample_color": "#E74C3C",
    "display_mode": OVERLAID,
    **BAND,
    **LIMIT,
    "sample_colors": {},
    "sample_name_mappings": {},
    "sample_order": [],
    "custom_titles": {},
    "custom_axis_labels": {},
    **PLOT,
    **FONT,
    "font_size": 18,
}

MOST_FOR_MODE = 5000
"""Most ratios that the curve for the mode is fitted to."""


@dataclass(frozen=True)
class Ratios:
    """The particles of a sample that hold both isotopes. All arrays have an entry for each of them.

    Attributes:
        x (numpy.ndarray): What stands on the x axis.
        ratio (numpy.ndarray): The ratio, corrected for mass bias.
        counts (numpy.ndarray): The counts of the isotope below the line.
        factor (numpy.ndarray): What the measured ratio was multiplied by.
        amounts (numpy.ndarray | None): The amount of the isotope that gives the colour.
        rows (numpy.ndarray): The place of each particle in the sample.
        mean (float): The mean of the measured ratios, also of those particles
            that have no place on a logarithmic x axis.
    """

    x: np.ndarray
    ratio: np.ndarray
    counts: np.ndarray
    factor: np.ndarray
    amounts: np.ndarray | None
    rows: np.ndarray
    mean: float


def ratios_of(particles, config, sample=None, elsewhere=lambda *_: None):
    """The ratio of the two isotopes in each particle that holds both.

    The ratio is always one of counts. In mass or moles every isotope has a
    calibration of its own, which already holds its abundance in the standard.

    Args:
        particles (ParticleTable): The particles of a sample.
        config (dict): The settings of the figure.
        sample (str | None): The sample as it is plotted, for the correction.
        elsewhere (callable): See :func:`~results.figures.isotope_ratio.correction.factors_for`.

    Returns:
        Ratios | None: The ratios, or None without any.
    """
    above, below = config.get("element1"), config.get("element2")
    if not above or not below or above == below or not len(particles):
        return None
    counts = isotope_columns(particles, (above, below), "elements")
    rows = np.flatnonzero((counts[above] > 0) & (counts[below] > 0) & not_saturated(particles, config))
    measured = counts[above][rows] / counts[below][rows]
    if config.get("filter_outliers", False) and len(rows) > 3:
        highest = float(config.get("outlier_percentile", 99.0))
        low, high = np.percentile(measured, [100 - highest, highest])
        inside = (measured >= low) & (measured <= high)
        rows, measured = rows[inside], measured[inside]
    if not len(rows):
        return None

    def counts_of(isotope):
        return isotope_columns(particles, (isotope,), "elements")[isotope][rows]

    sources = np.array(sample_names(particles, sample or "")[1], dtype=object)[rows]
    factor = factors_for(config, sample, sources, counts_of, elsewhere)
    across, color = config.get("x_axis_element") or below, config.get("color_element")
    values = isotope_columns(particles, dict.fromkeys(filter(None, (across, color))), field_of(config))
    x = values[across][rows]
    shown = np.isfinite(x) & np.isfinite(factor) & ((x > 0) if config.get("log_x", False) else True)
    if not (x[shown] > 0).any():
        return None
    return Ratios(x[shown], (measured * factor)[shown], counts[below][rows][shown], factor[shown],
                  values[color][rows][shown] if color else None, rows[shown], float(np.mean(measured)))


def mode_of(ratios, log=False):
    """The most common ratio: where a smooth curve through the ratios is highest.

    The highest bar of a histogram would move with the width of the bins.

    Args:
        ratios (Iterable[float]): The ratios.
        log (bool): Whether the curve is fitted to their logarithm.

    Returns:
        float | None: The ratio, or None with fewer than five.
    """
    ratios = np.asarray(ratios, dtype=float)
    ratios = ratios[np.isfinite(ratios) & ((ratios > 0) if log else True)]
    if ratios.size < 5:
        return None
    values = np.log10(ratios) if log else ratios
    if np.ptp(values) == 0:
        return float(ratios[0])
    if values.size > MOST_FOR_MODE:
        values = np.random.default_rng(0).choice(values, MOST_FOR_MODE, replace=False)
    places = np.linspace(values.min(), values.max(), 512)
    highest = float(places[np.argmax(stats.gaussian_kde(values)(places))])
    return float(10 ** highest) if log else highest
