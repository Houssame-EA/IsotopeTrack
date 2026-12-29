"""Findings about whole samples: which are alike, enough particles or not, number and mass, two samples compared."""

from __future__ import annotations

from results.insights.context import AnalysisContext
from results.insights.figures.view import view_of_search
from results.insights.figures.whole_samples import (
    enough_particles,
    number_or_mass,
    two_compared,
    which_alike,
)
from results.insights.searches.common import figure_spec, say
from results.insights.suggestion import Suggestion


def _card(said, category, confidence, panel, key="") -> list[Suggestion]:
    """The card of a finding, or nothing."""
    if said is None:
        return []
    return [Suggestion(title=said.headline, reasoning=said.measured, category=category, explain_key=key or category, confidence=confidence,
                       node_type="figure_builder", config=figure_spec("Counts", **panel), details=list(said.numbers))]


def analyse_alike(ctx: AnalysisContext, progress=None) -> list[Suggestion]:
    """Say which samples are apart from the others, see :func:`~results.insights.figures.whole_samples.which_alike`."""
    if ctx.focus:
        return []
    say(progress, "Comparing whole samples…")
    return _card(which_alike(view_of_search(ctx)), "alike", 0.86, {"kind": "sample_tree", "group_by": "sample"})


def analyse_enough(ctx: AnalysisContext, progress=None) -> list[Suggestion]:
    """Say whether enough particles were measured, see :func:`~results.insights.figures.whole_samples.enough_particles`."""
    if ctx.focus:
        return []
    say(progress, "Counting the kinds of particles…")
    said = enough_particles(view_of_search(ctx))
    few = said is not None and said.short_of
    return _card(said, "enough", 0.8 if few else 0.5, {"kind": "enough", "group_by": "sample"}, "enough_not" if few else "enough")


def analyse_number_mass(ctx: AnalysisContext, progress=None) -> list[Suggestion]:
    """Say where number and mass disagree, see :func:`~results.insights.figures.whole_samples.number_or_mass`."""
    if ctx.focus:
        return []
    say(progress, "Comparing number and mass…")
    return _card(number_or_mass(view_of_search(ctx)), "number_mass", 0.6, {"kind": "number_mass"})


def analyse_two_samples(ctx: AnalysisContext, progress=None) -> list[Suggestion]:
    """Compare the two most different samples, see :func:`~results.insights.figures.whole_samples.two_compared`."""
    if ctx.focus:
        return []
    say(progress, "Comparing two samples…")
    said = two_compared(view_of_search(ctx))
    if said is None:
        return []
    others = [group.name for group in ctx.scope.groups if group.name not in said.pair]
    return _card(said, "two_samples", 0.83, {"kind": "change", "group_by": "sample", "group_order": list(said.pair), "hidden_groups": others})
