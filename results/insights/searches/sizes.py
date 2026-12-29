"""Findings about the amounts in the particles: cut by the detection limit, or held by a few."""

from __future__ import annotations

from results.insights.context import AnalysisContext
from results.insights.figures.amounts import (
    few_hold_most,
    near_limit,
)
from results.insights.figures.pairs import percent
from results.insights.figures.view import view_of_search
from results.insights.searches.common import say
from results.insights.suggestion import Suggestion


def _about_amounts(said, category, key, confidence) -> list[Suggestion]:
    """One card for a finding about the amounts of several isotopes."""
    if said is None:
        return []
    isotopes = [name for name, _share, _cut in said.shares]
    return [Suggestion(
        title=said.headline, reasoning=said.measured, category=category, explain_key=key, confidence=confidence,
        node_type="histogram_plot", config={"element": isotopes[0]}, elements=tuple(isotopes[:4]),
        details=[(name, f"{percent(share)}%") for name, share, _cut in said.shares[:8]])]


def analyse_detection_limit(ctx: AnalysisContext, progress=None) -> list[Suggestion]:
    """Say of which isotopes the smaller particles are missed, see :func:`~results.insights.figures.amounts.near_limit`.

    Args:
        ctx: Context over the whole scope.
        progress: Optional callable receiving status strings.

    Returns:
        At most one card.
    """
    say(progress, "Checking for detection-limit cut-offs…")
    return _about_amounts(near_limit(view_of_search(ctx)), "quality", "quality", 0.7)


def analyse_large_particles(ctx: AnalysisContext, progress=None) -> list[Suggestion]:
    """Say of which isotopes a few particles hold most, see :func:`~results.insights.figures.amounts.few_hold_most`.

    Args:
        ctx: Context over the whole scope.
        progress: Optional callable receiving status strings.

    Returns:
        At most one card.
    """
    say(progress, "Looking for large particles…")
    return _about_amounts(few_hold_most(view_of_search(ctx)), "outlier", "outlier", 0.72)
