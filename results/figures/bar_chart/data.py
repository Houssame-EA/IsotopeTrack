"""The numbers of particles that the Element Bar Chart figure shows."""

from results import classifier_view
from results.detected import detected
from results.figures.base.defaults import FONT, PLOT
from results.figures.base.layouts import ONE_ROW, SUBPLOTS
from results.figures.base.marks import LIMIT
from results.figures.base.order import UNSORTED
from results.figures.base.particles import by_sample

GROUPED = "Grouped Bars (Side by Side)"
"""One plot with a bar for each sample beside each other, for every isotope."""

BY_SAMPLE = "By Sample (Element Colors)"
"""One plot with a bar for each isotope beside each other, for every sample."""

STACKED = "Stacked Bars"
"""One plot with the bars of the samples on each other, for every isotope."""

LAYOUTS = (GROUPED, BY_SAMPLE, SUBPLOTS, ONE_ROW, STACKED)

DEFAULT_CONFIG = {
    "show_values": True,
    "sort_bars": UNSORTED,
    "y_axis_unit": "count",
    "log_x": False,
    "log_y": False,
    "y_min": 0,
    "y_max": 100,
    "auto_y": True,
    **LIMIT,
    "element_colors": {},
    "element_name_mappings": {},
    "display_mode": GROUPED,
    "sample_colors": {},
    "sample_name_mappings": {},
    "sample_order": [],
    "custom_titles": {},
    "custom_axis_labels": {},
    "plot_format_settings": {},
    **PLOT,
    **FONT,
    "font_size": 18,
    "label_mode": "Symbol",
    "min_particle_count": 10,
}


def layout_of(config):
    """The way in which several samples are shown."""
    chosen = config.get("display_mode")
    return chosen if chosen in LAYOUTS else GROUPED


def particles_with(input_data, role):
    """How many particles of each sample hold each isotope.

    Args:
        input_data (dict | None): The particles.
        role (str): How the groups of a classifier are shown; the isotopes are
            counted themselves with ``classifier_view.ROLE_OFF``.

    Returns:
        dict: Name of a sample → isotope or group → the number of particles. A
        sample without any is left out.
    """
    raw = role == classifier_view.ROLE_OFF
    found = {sample: detected(particles, "elements", raw=raw).particles_per_isotope()
             for sample, particles in by_sample(input_data).items() if len(particles)}
    return {sample: numbers for sample, numbers in found.items() if numbers}
