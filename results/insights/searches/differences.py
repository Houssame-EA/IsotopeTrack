"""Gives the cards about different samples the words of their figure, so that both always say the same."""

from __future__ import annotations

import numpy as np

from results.insights.context import AnalysisContext
from results.insights.figures.difference import (
    FEWEST,
    FEWEST_AMOUNTS,
    find_difference,
    said_of_amounts,
    said_of_shares,
)
from results.insights.searches.comparison import comparison_groups
from utils.unit import units

MASS = "element_mass_fg"


def _runs(ctx: AnalysisContext, measure):
    """One value for each run of each group, like :func:`results.insights.figures.difference.runs_of`."""
    found = {}
    for group, indices in comparison_groups(ctx):
        values = [measure(ctx.sample_idx == place) for place in indices]
        values = [value for value in values if value is not None]
        if values:
            found[group.name] = np.asarray(values, dtype=float)
    return found


def said_again(ctx: AnalysisContext, found):
    """Compare all samples again for every finding that two of them differ in an isotope.

    The searches look at the highest and the lowest sample. What the user wants to know is which sample is unlike
    all others. Findings for which no sample is apart from the others are left out: they have no conclusion.

    Args:
        ctx: Context over the whole scope.
        found: Findings of any kind; only those of comparison and signature with one isotope are changed.

    Returns:
        list: The findings to show.
    """
    kept = []
    for s in found:
        if s.explain_key not in ("comparison", "signature") or len(s.elements) != 1:
            kept.append(s)
            continue
        isotope = s.elements[0]
        if s.explain_key == "signature":
            held = ctx.det_mask[isotope]
            difference = find_difference(_runs(
                ctx, lambda run: 100.0 * held[run].mean() if run.sum() >= FEWEST else None))
            words = difference and said_of_shares(difference, isotope)
        else:
            masses, _detected = ctx.matrix_for(MASS)
            prefix = "mass" if len(masses) else "counts"
            column = units.convert(masses[isotope], "mass") if isotope in masses else (
                None if prefix == "mass" else ctx.matrix[isotope])
            difference = None if column is None else find_difference(_runs(ctx, lambda run, c=column: _median(c[run])))
            words = difference and said_of_amounts(difference, isotope, prefix)
        if not difference or not difference.apart:
            continue
        s.title, measured, sure = words
        s.reasoning = f"{measured[0].upper()}{measured[1:]}. {sure}".strip()
        s.samples, s.sample_groups = (), {}
        kept.append(s)
    return kept


def _median(values):
    """The median of the particles that have the isotope, or None when there are too few."""
    mine = values[values > 0]
    return float(np.median(mine)) if mine.size >= FEWEST_AMOUNTS else None
