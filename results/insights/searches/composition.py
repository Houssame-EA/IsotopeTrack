"""What an element is found with, when the user looks at one element."""

from __future__ import annotations

from results.insights.context import AnalysisContext
from results.insights.figures.kinds import company_said
from results.insights.figures.view import view_of_search
from results.insights.isotope_names import symbol_of
from results.insights.searches.common import say
from results.insights.suggestion import Suggestion


def analyse_company(ctx: AnalysisContext, progress=None) -> list[Suggestion]:
    """Say what the chosen element comes with.

    Args:
        ctx: Context over the whole scope.
        progress: Optional callable receiving status strings.

    Returns:
        list[Suggestion]: One card when one element is chosen, otherwise none.
    """
    if not ctx.focus:
        return []
    say(progress, "Counting element combinations…")
    isotope = next((name for name in ctx.elements_by_abundance() if symbol_of(name) == ctx.focus), None)
    said = isotope and company_said(view_of_search(ctx), isotope)
    if not said:
        return []
    return [Suggestion(
        title=said.headline, reasoning=said.measured, category="composition", explain_key="composition", confidence=0.6,
        node_type="heatmap_plot", config={"search_element": isotope, "filter_combinations": True}, elements=(isotope,),
        details=[("Isotope", isotope)])]
