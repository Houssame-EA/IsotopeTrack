"""The figure of a finding: its panels, their places and the text below them."""

from __future__ import annotations

from results.insights.figures.context import FigureContext
from results.insights.figures.designs import DESIGNS


def figure_for(s, ctx: FigureContext) -> dict | None:
    """Build the figure that tells a finding.

    Args:
        s: The finding (:class:`~results.insights.suggestion.Suggestion`).
        ctx: What the data offers the figure.

    Returns:
        A full Figure Builder spec, or ``None`` when the finding has no figure or the particles do not show it.
    """
    design = DESIGNS.get(s.explain_key or s.category) or DESIGNS.get(s.category)
    return design(s, ctx) if design is not None and ctx.table is not None else None
