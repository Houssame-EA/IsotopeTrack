"""What the Heatmap shows, worked out from the particles.

A row stands for the particles that hold the same isotopes, or for a group of a
classifier. It is a dictionary with

- ``particle_count``: the number of its particles,
- ``pml``: the number of its particles in a mL of the sample,
- ``total_values``: isotope → its amount in each particle, NaN where it is not
  known, such as the mass of an isotope without a calibration.
"""

import re

import numpy as np

from results import classifier_view
from results.detected import detected_amounts
from results.figures.base.defaults import EXPORT, FONT
from results.figures.base.names import chosen_number
from results.particle_reader import as_dicts
from results.utils_sort import sort_elements_by_mass
from utils.notation import kind_of_name

SUBPLOTS, SIDE_BY_SIDE, COMBINED = "Individual Subplots", "Side by Side Subplots", "Combined Heatmap"
DISPLAY_MODES = (SUBPLOTS, SIDE_BY_SIDE, COMBINED)

BY_NUMBER, BY_SHARE, BY_TOTAL, BY_MEAN = (
    "Particle count", "Mass share (%)", "Total of one element", "Mean of one element")
SORTS = (BY_NUMBER, BY_SHARE, BY_TOTAL, BY_MEAN)
"""What the rows are ranked by; the last two need the name of an element."""

CENTERS = ("Mean", "Median", "Mode", "Geometric Mean")
"""What a cell shows of the amounts in the particles of its row."""

UNKNOWN = "–"
"""What a cell shows of an isotope that was detected but has no mass."""

SPREADS = ("None", "SD", "SEM", "IQR (Q1–Q3)", "Min–Max", "CV %")
"""What a cell shows of how much these amounts differ."""

PANEL_GROUP_CONFIG_KEY = "classifier_panel_group"
"""Setting: the group of the classifier that is shown, with several samples."""

UNDERLINE_CONFIG_KEY = "underlined_combos"
"""Setting: the rows that the user underlined, with their colour."""

OLD_UNDERLINE_CONFIG_KEY = "highlighted_combos"
"""The same setting in the projects of older versions."""

DEFAULT_UNDERLINE_COLOR = "#000000"

DEFAULT_CONFIG = {
    "data_type_display": "Counts",
    "y_axis_unit": "count",
    "search_element": "",
    "highlight_matches": True,
    "filter_combinations": False,
    "filter_exact_match": False,
    UNDERLINE_CONFIG_KEY: {},
    "start_range": 1,
    "end_range": 10,
    "filter_zeros": True,
    "min_particles": 1,
    "sort_by": BY_NUMBER,
    "sort_element": "",
    "min_mass_percent": 0.0,
    "max_label_elements": 0,
    "label_mode": "Mass + Symbol",
    "colorscale": "YlGnBu",
    "show_numbers": True,
    "show_colorbar": True,
    "display_mode": SUBPLOTS,
    "sample_name_mappings": {},
    **FONT,
    "font_size": 12,
    "use_custom_range": False,
    "vmin": 0.0,
    "vmax": 100.0,
    "log_scale": False,
    "x_rotation": 0,
    "annotation_fontsize": 0,
    "cell_linewidth": 0.5,
    "cell_stat": "Mean",
    "cell_spread": "None",
    "classifier_group_denominator": "whole_group",
    "show_group_expression": False,
    **EXPORT,
    "figsize_w": 16.0,
    "figsize_h": 10.0,
}


# ── The rows ───────────────────────────────────────────────────────────


def combination_rows(particles, field, factor=0.0):
    """A row for each combination of isotopes that were detected together.

    What was detected is told by the counts, so that the rows and their numbers
    of particles are the same for every kind of data.

    Args:
        particles (ParticleTable): The particles of a sample.
        field (str): The field that holds the values.
        factor (float): How many particles per mL one particle stands for.

    Returns:
        dict: Combination, with its isotopes by mass → its row.
    """
    return {", ".join(sort_elements_by_mass(list(one.labels))): {
        "particle_count": one.count, "pml": factor * one.count, "total_values": one.values}
        for one in detected_amounts(particles, field, raw=True).combinations()}


def together(samples):
    """The rows of several samples as those of one.

    Args:
        samples (Iterable[dict]): The rows of each sample.
    """
    found = {}
    for rows in samples:
        for key, row in rows.items():
            whole = found.setdefault(key, {"particle_count": 0, "pml": 0.0, "total_values": {}})
            whole["particle_count"] += row["particle_count"]
            whole["pml"] += row["pml"]
            for isotope, values in row["total_values"].items():
                whole["total_values"].setdefault(isotope, []).extend(values)
    return found


def marked_rows(config):
    """The rows that the user underlined, with their colour; an old project has a list."""
    marked = config.get(UNDERLINE_CONFIG_KEY, config.get(OLD_UNDERLINE_CONFIG_KEY)) or {}
    return dict(marked) if isinstance(marked, dict) else dict.fromkeys(marked, DEFAULT_UNDERLINE_COLOR)


def group_colors(particles, field, input_data):
    """The colours of the classifier for the combinations whose particles it put in a group.

    Args:
        particles (ParticleTable): The particles that the rows are made of.
        field (str): The field that holds the values.
        input_data (dict): What the classifier gives, with the colours of its groups.

    Returns:
        dict: Combination → the colours of the groups of its particles.
    """
    members, names = {}, {}
    for particle in as_dicts(particles, field, *classifier_view.CLASSIFIER_KEYS):
        held = held_isotopes(particle, field)
        if held:
            if held not in names:
                names[held] = ", ".join(sort_elements_by_mass(list(held)))
            members.setdefault(names[held], []).append(particle)
    colors = {key: classifier_view.default_row_bucket_colors(input_data, mine) for key, mine in members.items()}
    return {key: found for key, found in colors.items() if found}


def held_isotopes(particle, field):
    """The isotopes of a particle with a value above 0, from before the classifier.

    Args:
        particle (dict): The particle.
        field (str): The field that holds the values.
    """
    values = classifier_view.composition(particle, field, collapsed=False)
    return frozenset(isotope for isotope, value in values.items() if value > 0)


# ── Which rows are shown ───────────────────────────────────────────────


def ranked(rows, config):
    """The rows that pass the filters of the figure, in their order.

    Args:
        rows (dict): The rows of a sample.
        config (dict): The settings of the figure.

    Returns:
        list[str]: What the rows stand for, the first rank first.
    """
    shares, element, how = signal_shares(rows), (config.get("sort_element") or "").strip(), config.get("sort_by")
    if element and how in (BY_TOTAL, BY_MEAN):
        amount = element_total if how == BY_TOTAL else element_mean
        rank = {key: amount(row, element) for key, row in rows.items()}
    elif how == BY_SHARE:
        rank = shares
    else:
        rank = {key: row["particle_count"] for key, row in rows.items()}
    searched = config.get("search_element", "").replace(",", " ").split()
    exact = config.get("filter_exact_match", False)
    if searched and (exact or config.get("filter_combinations", False)):
        rank = {key: value for key, value in rank.items() if holds(key, searched, exact)}
    least = float(config.get("min_mass_percent", 0.0) or 0.0)
    return [key for key in sorted(rank, key=lambda key: -rank[key])
            if rows[key]["particle_count"] >= config.get("min_particles", 1) and (least <= 0 or shares[key] >= least)]


def in_range(ranks, config):
    """The rows from the first to the last rank that the user chose.

    Args:
        ranks (list[str]): What :func:`ranked` gives.
        config (dict): The settings of the figure.

    Returns:
        tuple: The first rank that is shown, counted from 1, and the rows.
    """
    last = min(config.get("end_range", 10), len(ranks))
    first = max(1, min(config.get("start_range", 1), last))
    return first, ranks[first - 1:last]


def holds(combination, searched, exact=False):
    """Whether a combination has all isotopes or elements that the user searches.

    Args:
        combination (str): The combination, such as ``"48Ti, 56Fe"``.
        searched (list[str]): What is searched, such as ``["Fe", "48Ti"]``.
        exact (bool): Whether it may have no other isotopes.
    """
    isotopes = [isotope.strip().lower() for isotope in combination.split(",")]
    if exact and len(isotopes) != len(searched):
        return False
    return all(any(_is_part(one.lower(), isotope) for isotope in isotopes) for one in searched)


def _is_part(searched, isotope):
    """Whether an isotope is meant by a text: it contains the text, or the element that the text names."""
    symbol = re.sub(r"\d+", "", searched)
    return searched in isotope or bool(symbol) and symbol in isotope


def element_symbol(label):
    """The element of a label such as ``"208Pb"``, ``"Pb208"`` or ``"Pb"``."""
    found = re.search(r"[A-Z][a-z]?", str(label or ""))
    return found.group(0) if found else str(label or "")


def _amounts_of(row, element):
    """The amounts of an element in the particles of a row, for each of its isotopes."""
    element = element.strip()
    return [np.asarray(values, dtype=float) for isotope, values in (row.get("total_values") or {}).items()
            if isotope == element or element_symbol(isotope) == element_symbol(element)]


def element_total(row, element):
    """How much of an element the particles of a row hold together.

    Args:
        row (dict): The row.
        element (str): An element such as ``"Pb"``, or an isotope of it.
    """
    return sum(float(np.nansum(np.clip(values, 0, None))) for values in _amounts_of(row, element))


def element_mean(row, element):
    """How much of an element a particle of the row holds on average.

    Only particles with some of it count, so that the mean does not depend on
    how many particles there are.

    Args:
        row (dict): The row.
        element (str): An element such as ``"Pb"``, or an isotope of it.
    """
    there = [values[np.isfinite(values) & (values > 0)] for values in _amounts_of(row, element)]
    particles = max((values.size for values in there), default=0)
    return sum(float(values.sum()) for values in there) / particles if particles else 0.0


def signal_shares(rows):
    """How much of the signal of the sample each row has, in percent.

    It is the share of the mass, of the moles or of the counts, by the kind of
    data that the figure shows.

    Args:
        rows (dict): The rows of a sample.
    """
    totals = {key: sum(float(np.nansum(values)) for values in (row.get("total_values") or {}).values() if len(values))
              for key, row in rows.items()}
    whole = sum(totals.values())
    return {key: total / whole * 100 if whole > 0 else 0.0 for key, total in totals.items()}


# ── The cells ──────────────────────────────────────────────────────────


def cells(rows, keys, isotopes, config):
    """The values of the cells, and what is written in them.

    Args:
        rows (dict): The rows of a sample.
        keys (list[str]): The rows that are shown.
        isotopes (list[str]): The columns.
        config (dict): The settings of the figure.

    Returns:
        tuple: An array with the values, NaN for an isotope that the particles
        of a row do not hold, and ``(row, column)`` → text.
    """
    values, texts = np.full((len(keys), len(isotopes)), np.nan), {}
    shown = config.get("data_type_display", "Counts")
    in_percent, kind = shown.endswith("%"), kind_of_name(shown)
    for place, key in enumerate(keys):
        amounts = rows[key]["total_values"]
        if in_percent:
            amounts = particle_shares(amounts) or sum_shares(amounts) or {}
        for column, isotope in enumerate(isotopes):
            mine = np.asarray(amounts.get(isotope, ()), dtype=float)
            middle = center(mine, config.get("cell_stat", "Mean")) if mine.size else 0.0
            if middle > 0:
                values[place, column] = middle
                texts[place, column] = number_text(middle, kind) + spread_text(
                    mine, config.get("cell_spread", "None"), kind)
            elif _is_unknown(rows[key]["total_values"].get(isotope)):
                texts[place, column] = UNKNOWN
    return values, texts


def _is_unknown(values):
    """Whether an isotope is in the particles of a row, but none of its amounts is known."""
    return values is not None and len(values) > 0 and bool(np.isnan(np.asarray(values, dtype=float)).all())


def particle_shares(amounts):
    """How much of each particle every isotope is, in percent.

    Args:
        amounts (dict): Isotope → its amount in each particle of a row.

    Returns:
        dict | None: Isotope → its share in each particle. None when the
        amounts are not one for each particle, such as the mean of a cluster.
    """
    amounts = {isotope: np.nan_to_num(np.asarray(values, dtype=float), posinf=np.inf) for isotope, values in amounts.items()
               if len(values)}
    if not amounts or len({len(values) for values in amounts.values()}) != 1:
        return None
    whole = sum(amounts.values())
    there = whole > 0
    return {isotope: values[there] / whole[there] * 100 for isotope, values in amounts.items()} if there.any() else None


def sum_shares(amounts):
    """How much of the sum of all particles every isotope is, in percent, as a list with one value."""
    sums = {isotope: float(np.nansum(values)) for isotope, values in amounts.items() if len(values)}
    whole = sum(sums.values())
    return {isotope: [value / whole * 100] for isotope, value in sums.items()} if whole > 0 else None


def center(values, how):
    """The middle of some values, one of :data:`CENTERS`; 0 without any."""
    values = values[~np.isnan(values)]
    if not values.size:
        return 0.0
    if how == "Median":
        return float(np.median(values))
    if how == "Mode":
        return _densest(values)
    if how == "Geometric Mean":
        above = values[values > 0]
        return float(np.exp(np.mean(np.log(above)))) if above.size else 0.0
    return float(np.mean(values))


def _densest(values):
    """The middle of the bin of a histogram that has the most values."""
    if values.size == 1:
        return float(values[0])
    counts, edges = np.histogram(values, bins=min(50, max(5, int(np.sqrt(values.size)))))
    fullest = int(np.argmax(counts))
    return float((edges[fullest] + edges[fullest + 1]) / 2)


def spread_text(values, how, kind=None):
    """What a cell shows below its value about how much the values differ.

    Args:
        values (numpy.ndarray): The values of the particles.
        how (str): One of :data:`SPREADS`.
        kind (str | None): What they are, see :func:`number_text`.
    """
    values = values[~np.isnan(values)]
    if not values.size or how in ("None", None, ""):
        return ""
    if how.startswith("CV"):
        middle = float(np.mean(values))
        return f"\n({np.std(values) / middle * 100:.0f}%)" if middle else ""
    if how in ("SD", "SEM"):
        spread = float(np.std(values)) / (np.sqrt(values.size) if how == "SEM" else 1)
        return f"\n± {number_text(spread, kind)}"
    low, high = np.percentile(values, (25, 75)) if how.startswith("IQR") else (values.min(), values.max())
    return f"\n({number_text(low, kind)}–{number_text(high, kind)})"


def number_text(value, kind=None):
    """A value as it stands in a cell; below 0.01 two digits that count are kept, so that none reads 0.00.

    Args:
        value (float): The value.
        kind (str | None): What it is, see :func:`results.figures.base.names.chosen_number`.
    """
    usual = f"{value:.2g}" if 0 < value < 0.01 else (
        f"{value:.0f}" if value >= 1000 else f"{value:.1f}" if value >= 1 else f"{value:.2f}")
    return chosen_number(value, kind, usual)


def strongest_isotopes(combination, amounts, most):
    """A combination without its weakest isotopes, for a shorter name.

    Args:
        combination (str): The combination, such as ``"63Cu, 107Ag, 208Pb"``.
        amounts (dict): Isotope → its amount in each particle.
        most (int): How many isotopes to keep, or 0 for all.

    Returns:
        tuple: The combination, and whether isotopes were left out.
    """
    isotopes = [isotope.strip() for isotope in str(combination).split(",") if isotope.strip()]
    if most <= 0 or len(isotopes) <= most:
        return combination, False
    signal = {isotope: float(np.nansum(np.clip(np.asarray(amounts.get(isotope, []), dtype=float), 0, None)))
              for isotope in isotopes}
    kept = sorted(isotopes, key=lambda isotope: -signal[isotope])[:most]
    return ", ".join(isotope for isotope in isotopes if isotope in kept), True
