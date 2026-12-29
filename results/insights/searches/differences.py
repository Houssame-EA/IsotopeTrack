"""Gives the cards the words of their figure, so that both always say the same."""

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
from results.insights.figures.interference import made_by
from results.insights.figures.pairs import (
    fixed_ratio,
    found_together,
    split_ratio,
)
from results.insights.figures.populations import two_kinds, two_ratios_or_one, two_sizes
from results.insights.figures.short import listed, of_groups
from results.insights.figures.view import view_of_search
from results.insights.searches.comparison import comparison_groups
from utils.unit import units

MASS = "element_mass_fg"

PAIRS = {"correlation": (two_ratios_or_one, 2), "cooccurrence_with": (found_together, 2),
         "cooccurrence_avoid": (found_together, 2), "stoichiometry": (fixed_ratio, 2), "ratio_split": (split_ratio, 3),
         "two_kinds": (two_kinds, 2), "distribution_two": (two_sizes, 1)}
"""What says the conclusion of a finding about particles with one or more isotopes, and how many isotopes it is about."""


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
        found: Findings of any kind; those about one isotope in different samples, and about pairs of isotopes
            (:data:`PAIRS`), are changed.

    Returns:
        list: The findings to show.
    """
    kept, view = [], None
    for s in found:
        about_pairs = PAIRS.get(s.explain_key)
        if about_pairs:
            view = view or view_of_search(ctx)
            said = about_pairs[0](view, *s.elements) if len(s.elements) == about_pairs[1] else None
            if said is not None:
                words = of_groups if ctx.scope.clusters else str
                s.title, s.reasoning, s.samples, s.sample_groups = words(said.headline), words(said.measured), (), {}
                kept.append(s)
            continue
        if s.explain_key == "interference" and s.elements[0] in ctx.matrix and s.facts:
            view = view or view_of_search(ctx)
            said = made_by(view, *s.elements[:2], s.facts["species"], s.facts["note"], s.facts["least"])
            if said is not None:
                where = f" Seen in {listed(said.only)}." if said.only else ""
                s.reasoning, s.samples, s.sample_groups = " ".join(f"{said.measured} {s.facts['more']}{where}".split()), (), {}
                kept.append(s)
            continue
        if s.explain_key not in ("comparison", "signature"):
            kept.append(s)
            continue
        if len(s.elements) != 1:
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
