"""What the Composition figure shows, worked out from the particles."""

from results.detected import detected_amounts
from results.figures.base.defaults import EXPORT, FONT, PIE
from results.figures.base.names import combination_name, get_display_name
from results.figures.base.palette import color_at
from results.figures.base.particles import by_sample, is_multi
from results.figures.base.per_ml import per_ml_active, per_ml_factor
from results.figures.base.pies import Pie
from results.figures.base.quantities import field_of
from results.figures.base.shares import Share, largest_first, slices_of, together

SINGLE_MULTIPLE, COMBINATIONS = "Single vs Multiple Elements", "Specific Isotope Combinations"
ANALYSES = (SINGLE_MULTIPLE, COMBINATIONS)

SINGLE, MULTIPLE = "Single Elements", "Multiple Elements"

SUBPLOTS, SIDE_BY_SIDE, COMBINED = "Individual Subplots", "Side by Side Subplots", "Combined Analysis"
DISPLAY_MODES = (SUBPLOTS, SIDE_BY_SIDE, COMBINED)

DEFAULT_CONFIG = {
    "analysis_type": SINGLE_MULTIPLE,
    "data_type_display": "Counts",
    "y_axis_unit": "count",
    "particle_threshold": 10,
    "percentage_threshold": 1.0,
    "filter_zeros": True,
    "display_mode": SUBPLOTS,
    "combination_colors": {},
    "sample_name_mappings": {},
    "show_data_values": True,
    "show_counts": True,
    "show_percentages": True,
    "show_element_percentages": False,
    "label_mode": "Symbol",
    "explode": {},
    **PIE,
    **FONT,
    **EXPORT,
}


def combination_shares(input_data, config):
    """How many particles hold each combination of isotopes, and how much of them.

    With counts as the kind of data, the size of a slice is the number of its
    particles, else the amount that they hold. The counts tell what a particle
    holds, also for the other kinds.

    Args:
        input_data (dict | None): The particles of one or several samples.
        config (dict): The settings of the figure.

    Returns:
        dict | None: Sample → combination, such as ``"208Pb, 56Fe"`` → its
        :class:`Share`. None when nothing was detected.
    """
    field, by_number = field_of(config), config.get("data_type_display", "Counts") == "Counts"
    found = {}
    for name, particles in by_sample(input_data).items():
        factor = per_ml_factor(input_data, name)
        mine = {", ".join(sorted(one.labels)): Share(one.count if by_number else one.total, one.count, one.total,
                                                     one.count * factor, dict(one.sums))
                for one in detected_amounts(particles, field).combinations() if by_number or one.total > 0}
        if mine:
            found[name] = mine
    return found or None


def shown(shares, config):
    """What the pie of a sample shows: combinations, or those of one isotope against the others.

    Args:
        shares (dict): Combination → its :class:`Share`.
        config (dict): The settings of the figure.

    Returns:
        dict: What a slice stands for → its :class:`Share`, only from
        combinations with enough particles.
    """
    enough = {combination: share for combination, share in shares.items()
              if share.particles >= config.get("particle_threshold", 10)}
    if config.get("analysis_type", SINGLE_MULTIPLE) != SINGLE_MULTIPLE:
        return enough
    found = {SINGLE: Share(), MULTIPLE: Share()}
    for combination, share in enough.items():
        found[MULTIPLE if "," in combination else SINGLE] += share
    return {kind: Share(share.value, share.particles, share.amount, share.per_ml)
            for kind, share in found.items() if share.particles}


def slice_colors(shares, config, chosen=True):
    """The colour of each combination, the same in the pies of all samples.

    Args:
        shares (dict): What :func:`combination_shares` gives.
        config (dict): The settings of the figure.
        chosen (bool): Whether the colours that the user chose count.

    Returns:
        dict: What a slice stands for → its colour; those with the most
        particles first.
    """
    given = (config.get("combination_colors") or {}) if chosen else {}
    if config.get("analysis_type", SINGLE_MULTIPLE) == SINGLE_MULTIPLE:
        keys = [SINGLE, MULTIPLE]
    else:
        keys = [key for key, _ in sorted(together(shares.values()).items(), key=lambda item: -item[1].particles)]
    return {key: given.get(key) or color_at(place) for place, key in enumerate(keys)}


def pies(shares, input_data, config):
    """The pies of the figure.

    Args:
        shares (dict): What :func:`combination_shares` gives.
        input_data (dict): The particles of one or several samples.
        config (dict): The settings of the figure.

    Returns:
        list[Pie]: One for each sample, or one for all together.
    """
    colors, several = slice_colors(shares, config), is_multi(input_data)
    if several and config.get("display_mode") == COMBINED:
        parts = [("combined", "Combined", together(shares.values()))]
    else:
        parts = [(name if several else "default", get_display_name(name, config), mine)
                 for name, mine in shares.items()]
    least, per_ml = config.get("percentage_threshold", 1.0), per_ml_active(config, input_data)
    return [Pie(key, title, slices_of(largest_first(shown(mine, config), least), config, _name, colors, per_ml))
            for key, title, mine in parts]


def _name(key, config):
    """What is written for a slice."""
    return key if key in (SINGLE, MULTIPLE) else combination_name(key, config)
