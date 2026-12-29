"""Isotopes that are found more or less often from the first run of a sample to the last."""

from __future__ import annotations

from results.insights.context import AnalysisContext
from results.insights.figures.runs import along_runs
from results.insights.figures.view import view_of_search
from results.insights.isotope_names import symbol_of
from results.insights.searches.common import say
from results.insights.suggestion import Suggestion

MOST_CARDS = 2
"""Most of these cards, each about another element."""


def analyse_run_order(ctx: AnalysisContext, progress=None) -> list[Suggestion]:
    """Follow every isotope from the first run to the last, see :func:`~results.insights.figures.runs.along_runs`.

    Args:
        ctx: Context over the whole scope.
        progress: Optional callable receiving status strings.

    Returns:
        list[Suggestion]: At most :data:`MOST_CARDS`.
    """
    if not any(group.is_replicated for group in ctx.scope.groups):
        return []
    say(progress, "Following the isotopes from run to run…")
    view, out, seen = view_of_search(ctx), [], set()
    for isotope in ctx.elements_by_abundance():
        if symbol_of(isotope) in seen or not ctx.involves(isotope):
            continue
        said = along_runs(view, isotope)
        if said is None:
            continue
        seen.add(symbol_of(isotope))
        out.append(Suggestion(
            title=said.headline, reasoning=said.measured, category="replicate", explain_key="run_order", confidence=0.78,
            node_type="figure_builder", elements=(isotope,), details=[("Isotope", isotope)],
            config={"data_type": "Counts", "panels": [{"kind": "bar", "value": isotope, "agg": "detect_pct", "group_by": "sample"}]}))
    return out[:ctx.cap(MOST_CARDS)]
