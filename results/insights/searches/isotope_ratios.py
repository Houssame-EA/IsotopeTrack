"""Isotope ratios that are far from nature, different between samples, or that have two values in one sample."""

from __future__ import annotations

from results.insights.context import AnalysisContext
from results.insights.figures.isotope_ratios import (
    against_nature,
    between_samples,
    two_values,
)
from results.insights.figures.view import view_of_search
from results.insights.searches.common import say
from results.insights.searches.isotope_values import (
    isotope_pairs,
    ratio_config,
    ratio_facts,
)
from results.insights.suggestion import Suggestion

QUESTIONS = (("isotope_groups", between_samples, 0.86), ("isotope_two", two_values, 0.8), ("isotope_abundance", against_nature, 0.7))
"""What is asked about each ratio: the key of its explanation, the function that answers, and how important it is."""


def analyse_isotope_ratios(ctx: AnalysisContext, progress=None) -> list[Suggestion]:
    """Ask every question of :data:`QUESTIONS` about the isotope ratios.

    A ratio is measured in particles with a strong signal that is not saturated, see
    :func:`~results.insights.searches.isotope_values.ratio_cut`. Every question gives one card for each element, about
    the ratio with the most particles that has an answer.

    Args:
        ctx: Context over the whole scope.
        progress: Optional callable receiving status strings.

    Returns:
        list[Suggestion]: The cards. Nothing about ratios that are as expected.
    """
    pairs = [pair for pair in isotope_pairs(ctx) if ctx.involves(pair[1])]
    if not pairs:
        return []
    say(progress, "Examining isotope ratios…")
    view, found, answered = view_of_search(ctx), [], set()
    for symbol, num, den in sorted(pairs, key=lambda pair: -int((ctx.det_mask[pair[1]] & ctx.det_mask[pair[2]]).sum())):
        facts = ratio_facts(ctx, num, den)
        for key, question, weight in QUESTIONS:
            said = question(view, num, den, facts["ratio_cut"]) if (symbol, key) not in answered else None
            if said is None:
                continue
            answered.add((symbol, key))
            same = key == "isotope_groups" and not said.blue
            found.append(Suggestion(
                title=said.headline, reasoning=said.measured, category="isotope", explain_key="isotope" if same else key,
                confidence=0.5 if same else weight, node_type="isotopic_ratio_plot", config=ratio_config(num, den, den),
                elements=(num, den), facts=facts, details=[("Ratio", f"{num}/{den}")]))
    return found
