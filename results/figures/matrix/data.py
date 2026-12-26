"""What the Correlation Matrix shows, worked out from the particles."""

import numpy as np

from results import classifier_view
from results.figures.base.defaults import EXPORT, FONT
from results.figures.pairs import (
    ZERO_MODE_ALL,
    ZERO_MODE_BOTH,
    ZERO_MODE_EITHER,
    clean_value,
)
from results.particle_reader import as_dicts

COLORMAPS = ("RdBu_r", "coolwarm", "seismic", "BrBG", "PiYG", "PRGn", "RdYlBu", "Spectral", "bwr")

SIDE_BY_SIDE, SUBPLOTS, DIFFERENCE = "Side by Side", "Individual Subplots", "Difference Matrix"
DISPLAY_MODES = (SIDE_BY_SIDE, SUBPLOTS, DIFFERENCE)

CELL_R, CELL_COUNT, CELL_BOTH = "r value", "Particle count", "Both"
CELL_LABELS = (CELL_R, CELL_COUNT, CELL_BOTH)

DEFAULT_HIGHLIGHT_COLOR = "#000000"

TRIVIALITY_MARKER = "*"
"""Marks a correlation that is arithmetic rather than evidence.

On its own, in place of the value: the correlation is fixed by construction
and says nothing, such as the diagonal, or a group with a single isotope
against that isotope. Behind a value (``0.87*``): the number is real but
inflated, because one side is a sum that contains the other.

A matrix full of guaranteed 1s teaches the eye to skip strong values. With the
mark, an r of 1 between two things that have nothing to do with each other by
definition stands out as a finding.
"""

ZERO_MODE_CONFIG_KEY = "zero_handling"
ZERO_MODE_LABELS = {
    ZERO_MODE_BOTH: "Both present - only particles carrying both (default)",
    ZERO_MODE_EITHER: "Either present - particles carrying at least one",
    ZERO_MODE_ALL: "All particles - absences count as zero",
}
"""Which particles a pair is correlated over, as the user reads it."""

PANEL_GROUP_CONFIG_KEY = "classifier_panel_group"
"""Setting: the group of the classifier that is shown, with several samples."""

PART_WHOLE_IN_STATS_KEY = "part_whole_in_stats"
"""Setting: whether the inflated values count in the mean |r| above the figure."""

UNSUMMABLE_FIELDS = ("element_diameter_nm", "particle_diameter_nm")
"""Fields that a group has no value for, since diameters cannot be added up."""

DEFAULT_CONFIG = {
    "data_type_display": "Counts",
    "min_particles": 5,
    "cell_label": CELL_R,
    "r_threshold": 0.0,
    "show_values": True,
    "show_diagonal": True,
    ZERO_MODE_CONFIG_KEY: ZERO_MODE_BOTH,
    PART_WHOLE_IN_STATS_KEY: False,
    PANEL_GROUP_CONFIG_KEY: None,
    "colormap": "RdBu_r",
    "display_mode": SIDE_BY_SIDE,
    **FONT,
    "sample_colors": {},
    "sample_name_mappings": {},
    "highlighted_elements": {},
    "label_mode": "Symbol",
    "x_rotation": 0,
    **EXPORT,
}


def effective_zero_mode(config):
    """Which particles a pair is correlated over; an older project has "both"."""
    mode = (config or {}).get(ZERO_MODE_CONFIG_KEY)
    return mode if mode in ZERO_MODE_LABELS else ZERO_MODE_BOTH


def effective_min_particles(config):
    """How many particles a pair needs, at least 2."""
    try:
        return max(2, int(config.get("min_particles", 5)))
    except (TypeError, ValueError):
        return 5


def highlighted_rows(config):
    """The rows that the user marked, with their colour; an older project has a list."""
    marked = config.get("highlighted_elements") or {}
    return dict(marked) if isinstance(marked, dict) else dict.fromkeys(marked, DEFAULT_HIGHLIGHT_COLOR)


def group_axis_names(groups, isotopes):
    """What the groups of the classifier are called on the axes.

    Args:
        groups (list): The names of the groups.
        isotopes (list): The isotopes on the same axes.

    Returns:
        dict: Group → its name on the axes. A group with the name of an isotope
        gets ``" (group)"`` added, so that the two stay apart.
    """
    return {group: f"{group} (group)" if group in set(isotopes) else group for group in groups}


def copies_by_particle(particles, field="elements"):
    """The copies that a classifier made of each particle, together.

    A classifier that counts twice gives a particle once for every definition
    that it matches, each time with one group. Such copies are one particle:
    taken apart, no particle would ever be in two groups, and its isotopes
    would count twice.

    Args:
        particles (ParticleTable): The particles.
        field (str): The field that will be read.

    Returns:
        list[list[dict]]: The copies of each particle, in the order first met.
        Without a classifier every particle stands alone.
    """
    together = {}
    for particle in as_dicts(particles, field, *classifier_view.CLASSIFIER_KEYS):
        identity = classifier_view.particle_identity(particle)
        together.setdefault(id(particle) if identity is None else identity, []).append(particle)
    return list(together.values())


def build_mixed_columns(particles, isotopes, groups, field, scope):
    """A value per particle for each isotope and for each group of the classifier.

    The value of an isotope is the real one, from before the classifier. That
    of a group is the sum of the isotopes that *scope* counts when the particle
    is in the group, and 0 when it is not.

    Args:
        particles (ParticleTable): The particles of a sample.
        isotopes (list): The isotopes.
        groups (list): The groups.
        field (str): The field that holds the values.
        scope (str): A ``classifier_view.SCOPE_…``: by its definition, a group
            counts the isotopes that the definition names; else all isotopes
            of the particle.

    Returns:
        tuple: The values by isotope and group, and for each group the set of
        isotopes that its values come from, which :func:`triviality_masks`
        needs. Groups go by their name from :func:`group_axis_names`.
    """
    names = group_axis_names(groups, isotopes)
    columns = {label: [] for label in (*isotopes, *names.values())}
    contributing = {name: set() for name in names.values()}
    for copies in copies_by_particle(particles, field):
        raw = classifier_view.composition(copies[0], field, collapsed=False)
        for isotope in isotopes:
            columns[isotope].append(clean_value(raw.get(isotope, 0), field))
        amounts = dict.fromkeys(groups, 0)
        for particle in copies:
            group = classifier_view.bucket_of(particle)
            if group not in amounts:
                continue
            items = classifier_view.composition_items_for_role(
                particle, field, classifier_view.ROLE_SERIES, scope)
            amounts[group] = sum(clean_value(value, field) for label, value in items if label == group)
            contributing[names[group]] |= classifier_view.scope_isotopes(particle, scope) & set(raw)
        for group, amount in amounts.items():
            columns[names[group]].append(amount)
    return columns, contributing


def triviality_masks(labels, isotopes, groups, contributing, scope=None, zero_mode=None):
    """The cells whose correlation is arithmetic rather than evidence.

    - *exact*: the value is fixed. A group that a single isotope feeds is the
      column of that isotope, so that r is always 1.
    - *partial*: the value is real but inflated. A group that several isotopes
      feed is a sum that contains each of them.

    Two groups that count all isotopes of a particle have the same value for
    every particle that is in both. Correlated over just those particles, r is
    always 1 (exact). With the other particles, r is a real measure of how
    often they occur together, only inflated (partial). Two groups that count
    the isotopes of their definitions sum different isotopes and are not
    marked. The diagonal is not included.

    Args:
        labels (list): The labels in the order of the axes.
        isotopes (list): The isotopes among them.
        groups (list): The groups among them.
        contributing (dict): Group → the isotopes that its values come from.
        scope (str | None): A ``classifier_view.SCOPE_…``.
        zero_mode (str | None): One of the ``ZERO_MODE_…``, else "both".

    Returns:
        tuple: Two matrices with True for the cells: exact and partial.
    """
    size = len(labels)
    exact = np.zeros((size, size), dtype=bool)
    partial = np.zeros((size, size), dtype=bool)
    place = {label: k for k, label in enumerate(labels)}
    if scope == classifier_view.SCOPE_TOTAL_PARTICLE:
        shared = exact if (zero_mode or ZERO_MODE_BOTH) == ZERO_MODE_BOTH else partial
        for one in groups:
            for other in groups:
                if one != other and one in place and other in place:
                    shared[place[one], place[other]] = True
    for group in groups:
        fed_by = contributing.get(group) or set()
        for isotope in fed_by:
            if group in place and isotope in place:
                marked = exact if len(fed_by) == 1 else partial
                marked[place[group], place[isotope]] = marked[place[isotope], place[group]] = True
    return exact, partial


def matrix_summary(r_values, exclude=None):
    """The mean |r| and the share of strong pairs, without the diagonal.

    Args:
        r_values (numpy.ndarray): The matrix with r.
        exclude (numpy.ndarray | None): True for the cells to leave out, such
            as those that are inflated by construction.
    """
    left_out = np.eye(len(r_values), dtype=bool) | np.isnan(r_values)
    if exclude is not None:
        left_out |= np.asarray(exclude, dtype=bool)
    strength = np.abs(r_values[~left_out])
    if not len(strength):
        return "No valid correlations"
    return f"mean|r|={np.mean(strength):.3f}  ·  {np.mean(strength > 0.7) * 100:.0f}% pairs >0.7"


def pair_count_summary(counts, min_particles):
    """How many pairs have enough particles, or an empty text without pairs.

    Args:
        counts (numpy.ndarray | None): The particles used for each pair.
        min_particles (int): How many particles a pair needs.
    """
    if counts is None or len(counts) < 2:
        return ""
    pairs = counts[np.triu_indices(len(counts), k=1)]
    kept = int(np.sum(pairs >= max(2, int(min_particles))))
    return (f"min particles {int(min_particles)} keeps {kept}/{pairs.size} pairs "
            f"(pair overlap median {int(np.median(pairs))}, max {int(pairs.max())})")


def difference(first, second):
    """The r of one sample minus that of another, for the isotopes of both.

    Args:
        first (dict): What the node gives for a sample.
        second (dict): The same for the other sample.

    Returns:
        tuple: The isotopes and the matrix with the differences.
    """
    common = [element for element in first["elements"] if element in second["elements"]]
    cut = []
    for sample in (first, second):
        places = [sample["elements"].index(element) for element in common]
        cut.append(sample["matrix"][np.ix_(places, places)])
    return common, cut[0] - cut[1]
