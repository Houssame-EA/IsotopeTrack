"""Isotopes that are in two kinds of particles: with another isotope that rises with it, and without it."""

from __future__ import annotations

import numpy as np

from results.insights.context import AnalysisContext
from results.insights.figures.difference import element_of
from results.insights.figures.populations import two_kinds
from results.insights.figures.view import view_of_search
from results.insights.searches.common import say
from results.insights.suggestion import Suggestion

MAX_CARDS = 3
"""Most of these cards from one search."""

MOST_ISOTOPES = 20
"""How many of the most frequent isotopes are compared with each other."""

LEAST_SHARE = 0.05
"""Share of the particles of the first isotope that must have the second one, and that must not."""


def _candidates(ctx: AnalysisContext):
    """Pairs of isotopes of different elements that are often, and often not, in one particle; the most even first."""
    isotopes = ctx.frequent_elements()[:MOST_ISOTOPES]
    held = np.array([ctx.det_mask[isotope] for isotope in isotopes], dtype=np.float32)
    if not len(isotopes):
        return []
    together = held @ held.T
    pairs = []
    for i, a in enumerate(isotopes):
        for j, b in enumerate(isotopes):
            if i != j and element_of(a) != element_of(b) and together[i, i]:
                share = float(together[i, j] / together[i, i])
                if LEAST_SHARE <= share <= 1 - LEAST_SHARE and (ctx.involves(a) or ctx.involves(b)):
                    pairs.append((abs(share - 0.5), a, b))
    return [(a, b) for _even, a, b in sorted(pairs)]


def analyse_populations(ctx: AnalysisContext, progress=None) -> list[Suggestion]:
    """Find isotopes with two kinds of particles.

    Args:
        ctx: Context over the whole scope.
        progress: Optional callable receiving status strings.

    Returns:
        list[Suggestion]: The clearest findings, at most :data:`MAX_CARDS`, each about another pair of elements.
    """
    say(progress, "Looking for two kinds of particles…")
    view, found = view_of_search(ctx), []
    for a, b in _candidates(ctx):
        said = two_kinds(view, a, b)
        if said is not None:
            found.append((len(said.only) or len(view.samples), said, a, b))
    found.sort(key=lambda one: -one[0])
    out, seen = [], set()
    for count, said, a, b in found:
        pair = element_of(a)
        if pair in seen or len(out) >= ctx.cap(MAX_CARDS):
            continue
        seen.add(pair)
        out.append(Suggestion(
            title=said.headline, reasoning=said.measured, category="two_kinds", explain_key="two_kinds",
            confidence=min(0.7 + 0.2 * count / len(view.samples), 0.9), node_type="figure_builder",
            details=[("Isotopes", f"{a}, {b}"), ("Samples", f"{count} of {len(view.samples)}")], elements=(a, b)))
    return out
