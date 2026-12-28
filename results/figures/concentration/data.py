"""What the Concentration figure shows, worked out from the particles."""

import numpy as np

from results.detected import detected
from results.figures.base.defaults import EXPORT, FONT
from results.figures.base.names import get_display_name
from results.figures.base.particles import by_sample, isotopes
from results.figures.base.quantities import axis_label, field_of
from utils.unit import units

AVERAGES = ("Mean", "Median", "Geometric Mean")

COLORS = (
    "#3B82F6", "#EF4444", "#10B981", "#F59E0B", "#8B5CF6",
    "#EC4899", "#06B6D4", "#F97316", "#84CC16", "#6366F1",
)
"""The colours of the samples, one after the other."""

DEFAULT_CONFIG = {
    "data_type_display": "Counts",
    "aggregation": "Mean",
    "log_scale": True,
    "show_individual": True,
    "show_mean_circle": True,
    "show_values": True,
    "dot_size": 5,
    "dot_alpha": 0.4,
    "circle_size": 120,
    "jitter": 0.15,
    "label_mode": "Symbol",
    **FONT,
    "sample_colors": {},
    "mean_marker_colors": {},
    "sample_name_mappings": {},
    **EXPORT,
    "figsize_w": 12.0,
}


def average(values, method):
    """The average of the amounts above 0, or 0 without any.

    Args:
        values (list): The amount in each particle.
        method (str): One of :data:`AVERAGES`.
    """
    amounts = np.asarray(values, dtype=float)
    amounts = amounts[amounts > 0]
    if not len(amounts):
        return 0
    if method == "Median":
        return float(np.median(amounts))
    if method == "Geometric Mean":
        return float(np.exp(np.mean(np.log(amounts))))
    return float(np.mean(amounts))


def comparison(input_data, config):
    """The amounts of every isotope in the particles of each sample.

    Args:
        input_data (dict | None): The particles of one or several samples.
        config (dict): The settings of the figure.

    Returns:
        dict | None: ``elements``, the isotopes by mass; ``groups``, for every
        sample its ``values`` and their average ``agg`` by isotope, its
        ``color`` and ``mean_color``; and the ``title``, ``subtitle`` and
        ``unit`` to write. None without particles.
    """
    samples = by_sample(input_data)
    elements = isotopes(input_data) if samples else []
    kind, method = config.get("data_type_display", "Counts"), config.get("aggregation", "Mean")
    groups = {}
    for place, (name, mine) in enumerate(samples.items()):
        if not elements or not mine:
            continue
        color = config.get("sample_colors", {}).get(name, COLORS[place % len(COLORS)])
        found = detected(mine, field_of(config)).by_isotope()
        values = {element: found.get(element, []) for element in elements}
        groups[name] = {
            "color": color,
            "mean_color": config.get("mean_marker_colors", {}).get(name, color),
            "values": values,
            "agg": {element: average(amounts, method) for element, amounts in values.items()},
        }
    if not groups:
        return None
    unit = units.relabel(axis_label(kind).replace("Element ", ""))
    names = " vs ".join(get_display_name(name, config) for name in groups)
    return {
        "elements": elements,
        "groups": groups,
        "title": f"{method} — {names}",
        "subtitle": f"Open circle = {method.lower()}, dots = individual · {unit}",
        "unit": unit,
    }
