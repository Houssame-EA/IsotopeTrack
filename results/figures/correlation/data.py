"""The particles that the Correlation figure shows."""

from dataclasses import dataclass

import numpy as np

from results.figures.base.defaults import FONT, PLOT
from results.figures.base.layouts import OVERLAID
from results.figures.base.particles import isotopes
from results.figures.base.quantities import field_of
from results.figures.base.values import not_saturated
from results.figures.correlation.equations import work_out
from results.figures.pairs import correlate_columns, isotope_columns

SIMPLE, EQUATIONS = MODES = ("Simple Element Correlation", "Custom Mathematical Expressions")
"""What stands on the axes: an isotope each, or an equation each."""

KINDS = ("Counts", "Element Mass (fg)", "Particle Mass (fg)", "Element Moles (fmol)", "Particle Moles (fmol)")

NO_COLOR = "None"
"""The choice for dots that are not coloured by an isotope."""

MOST_PAIRS, LEAST_PARTICLES = 20, 10
"""How many pairs are suggested, and how many particles have to hold both isotopes."""

DEFAULT_CONFIG = {
    "mode": SIMPLE,
    "x_element": "",
    "y_element": "",
    "color_element": NO_COLOR,
    "x_equation": "",
    "y_equation": "",
    "x_label": "X-axis",
    "y_label": "Y-axis",
    "label_mode": "Symbol",
    "element_name_mappings": {},
    "data_type_display": "Counts",
    "filter_zeros": True,
    "filter_saturated": True,
    "filter_outliers": False,
    "outlier_percentile": 99.0,
    "saturation_threshold": 10000,
    "show_correlation": True,
    "show_trendline": True,
    "trend_lines": "1",
    "trend_color_points": False,
    "show_sd_band": False,
    "sd_band_color": "#3B82F6",
    "sd_band_alpha": 0.18,
    "show_ref_line": False,
    "ref_line_slope": 1.0,
    "ref_line_intercept": 0.0,
    "ref_line_color": "#A32D2D",
    "ref_line_style": "dash",
    "ref_line_width": 2,
    "ref_line_label": "",
    "log_x": False,
    "log_y": False,
    "auto_x": True,
    "x_min": 0.0,
    "x_max": 1000.0,
    "auto_y": True,
    "y_min": 0.0,
    "y_max": 1000.0,
    "marker_size": 6,
    "marker_alpha": 0.7,
    "single_sample_color": "#3B82F6",
    "display_mode": OVERLAID,
    "sample_colors": {},
    "sample_name_mappings": {},
    "sample_order": [],
    "show_r_per_sample": {},
    "custom_titles": {},
    "custom_axis_labels": {},
    **PLOT,
    **FONT,
    "font_size": 18,
}


@dataclass(frozen=True)
class Points:
    """The particles of a sample as they stand on the axes.

    Attributes:
        x (numpy.ndarray): Where each one is on the x axis; the logarithm on a
            logarithmic one.
        y (numpy.ndarray): The same for the y axis.
        amounts (numpy.ndarray | None): The amount of the isotope that gives the colour.
    """

    x: np.ndarray
    y: np.ndarray
    amounts: np.ndarray | None = None


def points_of(particles, config):
    """Where the particles stand that have a value above 0 on both axes.

    Args:
        particles (ParticleTable): The particles of a sample.
        config (dict): The settings of the figure.

    Returns:
        Points | None: The particles, or None without any.

    Raises:
        EquationError: When an equation of the user cannot be worked out.
    """
    if not len(particles):
        return None
    amounts = None
    if config.get("mode", SIMPLE) == EQUATIONS:
        columns = isotope_columns(particles, isotopes({"particle_data": particles}), field_of(config))
        x, y = (work_out(config.get(f"{axis}_equation") or "", columns) for axis in "xy")
    else:
        color = config.get("color_element") or NO_COLOR
        names = [config.get("x_element"), config.get("y_element"), color if color != NO_COLOR else None]
        columns = isotope_columns(particles, dict.fromkeys(filter(None, names)), field_of(config))
        x, y, amounts = (columns.get(name) for name in names)
    if x is None or y is None:
        return None
    shown = np.isfinite(x) & np.isfinite(y) & (x > 0) & (y > 0) & not_saturated(particles, config)
    x, y = (np.log10(values[shown]) if config.get(f"log_{axis}", False) else values[shown]
            for axis, values in (("x", x), ("y", y)))
    amounts = None if amounts is None else amounts[shown]
    if config.get("filter_outliers", False) and len(y) > 3:
        highest = float(config.get("outlier_percentile", 99.0))
        low, high = np.percentile(y, [100 - highest, highest])
        inside = (y >= low) & (y <= high)
        x, y, amounts = x[inside], y[inside], None if amounts is None else amounts[inside]
    return Points(x, y, amounts) if len(x) else None


def amounts_of(particles, names, config):
    """The amounts of some isotopes in the particles that are not saturated.

    Args:
        particles (ParticleTable): The particles.
        names (Iterable[str]): The isotopes.
        config (dict): The settings of the figure.

    Returns:
        dict: Isotope → its amount in each particle, 0 where it is not found.
    """
    kept = not_saturated(particles, config)
    return {name: values[kept] for name, values in isotope_columns(particles, names, field_of(config)).items()}


def top_pairs(particles, names, config):
    """The pairs of isotopes that go together best.

    Args:
        particles (ParticleTable): The particles of all samples.
        names (list[str]): The isotopes.
        config (dict): The settings of the figure.

    Returns:
        list[tuple]: Both isotopes, their r and the number of particles that
        hold both, from the strongest correlation.
    """
    r_values, _, counts = correlate_columns(amounts_of(particles, names, config), names, LEAST_PARTICLES)
    if r_values is None:
        return []
    pairs = [(first, second, float(r_values[i, j]), int(counts[i, j])) for i, first in enumerate(names)
             for j, second in enumerate(names) if j > i and np.isfinite(r_values[i, j])]
    return sorted(pairs, key=lambda pair: -abs(pair[2]))[:MOST_PAIRS]
