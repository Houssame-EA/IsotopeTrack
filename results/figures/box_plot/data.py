"""The values that the Box Plot figure shows, and their order."""

import numpy as np

from results.figures.base.defaults import FONT, PLOT
from results.figures.base.marks import BAND, LIMIT
from results.figures.base.order import ALPHABETICAL, ASCENDING, DESCENDING, UNSORTED
from results.figures.box_plot.shapes import BOX

SIDE_BY_SIDE = "Side by Side"
"""All samples in one plot, next to each other for each isotope."""

BY_SAMPLE = "Subplots by sample"
"""A plot for each sample."""

BY_ISOTOPE = "Subplots by isotope"
"""A plot for each isotope."""

LAYOUTS = (SIDE_BY_SIDE, BY_SAMPLE, BY_ISOTOPE)

OLD_LAYOUTS = {
    "Individual Subplots": BY_SAMPLE,
    "Grouped by Element": BY_ISOTOPE,
    "By Sample (Ordered)": BY_ISOTOPE,
}
"""The names that older projects have for the ways to show several samples."""

DEFAULT_CONFIG = {
    "data_type_display": "Counts",
    "plot_shape": BOX,
    "violin_bandwidth": 0.2,
    "strip_jitter": 0.2,
    "show_outliers": True,
    "show_mean": True,
    "show_median": True,
    "alpha": 0.7,
    "log_y": False,
    "show_stats": False,
    "plot_width": 0.8,
    "y_min": 0,
    "y_max": 100,
    "auto_y": True,
    "filter_outliers": False,
    "outlier_percentile": 99.0,
    **BAND,
    "shade_min": 0.0,
    "shade_max": 1.0,
    **LIMIT,
    "element_colors": {},
    "element_name_mappings": {},
    "display_mode": SIDE_BY_SIDE,
    "sample_colors": {},
    "sample_name_mappings": {},
    "sample_order": [],
    "custom_titles": {},
    "custom_axis_labels": {},
    "sort_categories": UNSORTED,
    "label_mode": "Symbol",
    "min_particle_count": 0,
    **PLOT,
    "grid_alpha": 50,
    **FONT,
    "font_size": 18,
}


def layout_of(config):
    """The way in which several samples are shown."""
    chosen = config.get("display_mode")
    chosen = OLD_LAYOUTS.get(chosen, chosen)
    return chosen if chosen in LAYOUTS else SIDE_BY_SIDE


def shown_values(values, config):
    """The values that a box is made of, as they stand on the y axis.

    Args:
        values (numpy.ndarray): All values of an isotope in a sample.
        config (dict): The settings of the figure.

    Returns:
        numpy.ndarray | None: The values, their logarithm on a logarithmic
        axis; None when there are too few for a box.
    """
    if len(values) < config.get("min_particle_count", 0):
        return None
    values = values[values > 0]
    if config.get("filter_outliers", False) and len(values) > 3:
        highest = float(config.get("outlier_percentile", 99.0))
        low, high = np.percentile(values, [100 - highest, highest])
        values = values[(values >= low) & (values <= high)]
    if len(values) < 2:
        return None
    return np.log10(values) if config.get("log_y", False) else values


def samples_in_order(values, sorting, names):
    """The samples in the plot of an isotope in the order that the user chose.

    Args:
        values (dict): Sample → what is shown of it, or None, in the usual order.
        sorting (str): One of ``order.SORTINGS``. Ascending and descending go by
            the mean; a sample without values comes last.
        names (dict): Sample → what it is called in the figure.
    """
    if sorting == ALPHABETICAL:
        return sorted(values, key=lambda sample: (names[sample].casefold(), sample.casefold()))
    if sorting not in (ASCENDING, DESCENDING):
        return list(values)
    turn = -1 if sorting == DESCENDING else 1
    return sorted(values, key=lambda sample: (
        values[sample] is None, 0.0 if values[sample] is None else turn * float(np.mean(values[sample])),
        names[sample].casefold(), sample.casefold()))
