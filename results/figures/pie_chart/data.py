"""What the Pie Chart shows, worked out from the particles."""

from results.detected import detected
from results.figures.base.defaults import EXPORT, FONT, PIE
from results.figures.base.names import get_display_name, isotope_name
from results.figures.base.palette import isotope_colors
from results.figures.base.particles import by_sample, is_multi
from results.figures.base.per_ml import per_ml_active, per_ml_factor
from results.figures.base.pies import Pie
from results.figures.base.quantities import field_of
from results.figures.base.shares import Share, largest_first, slices_of, together
from results.utils_sort import sort_elements_by_mass

AMOUNTS, PARTICLES = "Element Distribution", "Particle Count Distribution"
CHARTS = (AMOUNTS, PARTICLES)
"""What the slices compare: how much there is of each isotope, or how many particles hold it."""

SUBPLOTS, SIDE_BY_SIDE, COMBINED = "Individual Subplots", "Side by Side Subplots", "Combined Distribution"
DISPLAY_MODES = (SUBPLOTS, SIDE_BY_SIDE, COMBINED)

DEFAULT_CONFIG = {
    "chart_type": AMOUNTS,
    "data_type_display": "Counts",
    "y_axis_unit": "count",
    "threshold": 1.0,
    "filter_zeros": True,
    "display_mode": SUBPLOTS,
    "element_colors": {},
    "sample_name_mappings": {},
    "show_counts": True,
    "show_data_values": False,
    "show_percentages": True,
    "label_mode": "Symbol",
    "explode": {},
    **PIE,
    **FONT,
    **EXPORT,
}


def isotope_shares(input_data, config):
    """How much there is of each isotope in the particles of each sample.

    Args:
        input_data (dict | None): The particles of one or several samples.
        config (dict): The settings of the figure.

    Returns:
        dict | None: Sample → isotope → its :class:`Share`, without isotopes
        that no particle holds. None when nothing was detected.
    """
    field, found = field_of(config), {}
    for name, particles in by_sample(input_data).items():
        values = detected(particles, field).by_isotope()
        factor = per_ml_factor(input_data, name)
        found[name] = {isotope: _share(amounts, config.get("chart_type") == PARTICLES, factor)
                       for isotope, amounts in values.items()}
    return found if any(found.values()) else None


def _share(amounts, count, factor):
    """The share of an isotope with these amounts: their number (*count*), or their sum."""
    number = len(amounts)
    whole = None if count else sum(amounts)
    return Share(number if count else whole, number, whole, number * factor)


def slice_colors(shares, input_data, config, chosen=True):
    """The colour of each isotope, the same in the pies of all samples.

    Args:
        shares (dict): What :func:`isotope_shares` gives.
        input_data (dict): The particles; a classifier can give colours with them.
        config (dict): The settings of the figure.
        chosen (bool): Whether the colours that the user chose count.

    Returns:
        dict: Isotope → its colour, by mass.
    """
    names = sort_elements_by_mass(list(dict.fromkeys(isotope for mine in shares.values() for isotope in mine)))
    return isotope_colors(names, input_data, config, chosen)


def pies(shares, input_data, config):
    """The pies of the figure.

    Args:
        shares (dict): What :func:`isotope_shares` gives.
        input_data (dict): The particles of one or several samples.
        config (dict): The settings of the figure.

    Returns:
        list[Pie]: One for each sample, or one for all together.
    """
    colors, several = slice_colors(shares, input_data, config), is_multi(input_data)
    if several and config.get("display_mode") == COMBINED:
        parts = [("combined", "Combined", together(shares.values()))]
    else:
        parts = [(name if several else "default", get_display_name(name, config), mine)
                 for name, mine in shares.items()]
    return [Pie(key, title, slices_of(largest_first(mine, config.get("threshold", 1.0)), config, isotope_name, colors,
                                      per_ml_active(config, input_data))) for key, title, mine in parts]
