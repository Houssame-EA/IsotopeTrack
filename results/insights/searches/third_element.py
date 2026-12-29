"""Lead isotope ratios that change with another element."""

from __future__ import annotations

from results.insights.context import AnalysisContext
from results.insights.figures.difference import element_of
from results.insights.figures.third_element import VARIES, ratio_with
from results.insights.figures.view import view_of_search
from results.insights.searches.common import say
from results.insights.searches.isotope_values import (
    isotope_pairs,
    ratio_config,
    ratio_facts,
)
from results.insights.suggestion import Suggestion

MAX_CARDS = 2
"""Most of these cards from one search, each about another third element."""


def analyse_third_element(ctx: AnalysisContext, progress=None) -> list[Suggestion]:
    """Find isotope ratios that are another one in the particles with more of a different element.

    Args:
        ctx: Context over the whole scope.
        progress: Optional callable receiving status strings.

    Returns:
        list[Suggestion]: The clearest finding of each third element, at most :data:`MAX_CARDS`.
    """
    pairs = [(num, den) for symbol, num, den in isotope_pairs(ctx) if symbol in VARIES]
    if not pairs:
        return []
    say(progress, "Comparing lead isotope ratios with other elements…")
    view, best, seen = view_of_search(ctx), {}, set()
    for third in ctx.frequent_elements():
        element = element_of(third)
        if element in VARIES or element in seen:
            continue
        seen.add(element)
        for num, den in pairs:
            if not ctx.involves(num, third):
                continue
            said = ratio_with(view, num, den, third, ratio_facts(ctx, num, den)["ratio_cut"])
            if said and (element not in best or said.errors > best[element][0].errors):
                best[element] = said, num, den, third
    clearest = sorted(best.values(), key=lambda found: -found[0].errors)[:ctx.cap(MAX_CARDS)]
    return [Suggestion(
        title=said.headline, reasoning=said.measured, category="third_element", explain_key="isotope_track",
        confidence=min(0.6 + 0.04 * said.errors, 0.92), node_type="isotopic_ratio_plot",
        details=[("Ratio", f"{num}/{den}"), ("Compared with", third),
                 ("Difference over its error", f"{said.errors:.1f}")],
        config=ratio_config(num, den, third), elements=(num, den, third), facts=ratio_facts(ctx, num, den),
    ) for said, num, den, third in clearest]
