"""The ratios that the Molar Ratio figure shows."""

import numpy as np

from results.figures.base.defaults import FONT, PLOT
from results.figures.base.layouts import OVERLAID
from results.figures.base.marks import BAND, LINES
from results.particle_reader import isotope_values

KINDS = ("Element Moles (fmol)", "Particle Moles (fmol)")
"""The kinds of data of which the ratio can be."""

DEFAULT_CONFIG = {
    "data_type_display": "Element Moles (fmol)",
    "numerator_element": "",
    "denominator_element": "",
    "filter_outliers": True,
    "outlier_percentile": 99.0,
    "bin_width": 0.25,
    "bin_mode": "linear",
    "show_values": False,
    "alpha": 0.7,
    "bin_borders": True,
    "log_x": False,
    "log_y": False,
    "show_stats": False,
    "show_curve": True,
    **LINES,
    **BAND,
    "show_ref_line": False,
    "ref_line_value": 1.0,
    "ref_line_label": "",
    "ref_line_color": "#A32D2D",
    "ref_line_style": "dash",
    "ref_line_width": 2,
    "x_min": 0.01,
    "x_max": 100.0,
    "auto_x": True,
    "y_min": 0,
    "y_max": 100,
    "auto_y": True,
    "display_mode": OVERLAID,
    "sample_colors": {},
    "sample_name_mappings": {},
    "sample_order": [],
    "custom_titles": {},
    "custom_axis_labels": {},
    "y_axis_unit": "count",
    "label_mode": "Symbol",
    **PLOT,
    **FONT,
    "font_size": 18,
    "annotations": [],
}


def ratios_of(particles, field, numerator, denominator, middle=None):
    """How much of one isotope there is for another one, in each particle that holds both.

    Args:
        particles: The particles.
        field (str): The field that holds the kind of data, see
            :mod:`results.figures.base.quantities`.
        numerator (str): One isotope.
        denominator (str): The other one.
        middle (float | None): The percentile up to which the ratios are kept;
            as many are left out at the lower end. None keeps all of them.

    Returns:
        numpy.ndarray: The ratios; empty without any.
    """
    values = isotope_values(particles, field, (numerator, denominator))
    above, below = values.column(numerator), values.column(denominator)
    both = np.isfinite(above) & np.isfinite(below) & (above > 0) & (below > 0)
    with np.errstate(over="ignore"):
        ratios = above[both] / below[both]
    ratios = ratios[(ratios > 0) & np.isfinite(ratios)]
    if middle is None or not len(ratios):
        return ratios
    low, high = np.percentile(ratios, [100 - middle, middle])
    return ratios[(ratios >= low) & (ratios <= high)]
