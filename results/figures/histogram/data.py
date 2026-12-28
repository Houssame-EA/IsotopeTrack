"""The values that the Histogram figure shows."""

from results.figures.base.defaults import FONT, PLOT
from results.figures.base.histograms import LOG_NORMAL, NORMAL, SMOOTH
from results.figures.base.layouts import OVERLAID
from results.figures.base.marks import BAND, LIMIT, LINES
from results.figures.base.quantities import AMOUNTS
from results.figures.base.values import values_by_sample

CURVES = (SMOOTH, LOG_NORMAL, NORMAL)

GEOMETRIC_WIDTH = 0.1
"""Width of the bins that are even on a logarithmic axis, in powers of ten."""

DEFAULT_CONFIG = {
    "data_type_display": "Counts",
    "y_axis_unit": "count",
    "element_groups": [],
    "element_name_mappings": {},
    "show_curve": True,
    "curve_type": SMOOTH,
    "curve_color": "#2C3E50",
    "show_median": True,
    **LINES,
    "bin_width": 20,
    "bin_mode": "geometric",
    "show_values": False,
    "alpha": 0.7,
    "log_x": True,
    "log_y": False,
    "show_stats": False,
    **BAND,
    "auto_det_limits": True,
    "det_limit_overrides": {},
    **LIMIT,
    "x_min": 0,
    "x_max": 1000,
    "auto_x": True,
    "y_min": 0,
    "y_max": 100,
    "auto_y": True,
    "element_colors": {},
    "display_mode": OVERLAID,
    "sample_colors": {},
    "sample_name_mappings": {},
    "custom_titles": {},
    "custom_axis_labels": {},
    **PLOT,
    **FONT,
    "font_size": 18,
    "label_mode": "Symbol",
}


def groups_of(config):
    """The groups whose isotopes are added up in each particle.

    Args:
        config (dict): The settings of the figure.

    Returns:
        dict: Isotope → its group. Empty for a kind of data that cannot be added up.
    """
    if config.get("data_type_display", "Counts") not in AMOUNTS:
        return {}
    return {isotope: group["name"] for group in config.get("element_groups") or []
            for isotope in group.get("elements") or []}


def values_of(input_data, config):
    """The values of each isotope or group in each sample.

    Args:
        input_data (dict | None): The particles.
        config (dict): The settings of the figure.

    Returns:
        dict: See :func:`~results.figures.base.values.values_by_sample`.
    """
    return values_by_sample(input_data, config, groups_of(config))
