"""Short figure about samples that form a series: what rises and what falls along it."""

from __future__ import annotations

from results.insights.figures.context import FigureContext
from results.insights.figures.pairs import Said, _text, percent
from results.insights.figures.short import short_page

MOST_LINES = 4
"""How many isotopes the bars show."""


def series_said(order, changes) -> Said | None:
    """What is said about isotopes that change along a series.

    Args:
        order: The samples from the first to the last.
        changes: ``(isotope, shape, percentages along the order)``, the largest change first. The shape is ``"rises"``,
            ``"falls"`` or ``"peak"``.
    """
    if not changes or not order:
        return None
    isotope, shape, shares = changes[0]
    first, last = percent(shares[0]), percent(shares[-1])
    if shape == "peak":
        top = max(range(len(order)), key=lambda place: shares[place])
        headline = f"{isotope} is found most in {order[top]}, less before and after"
        measured = f"It is in {percent(shares[top])}% of its particles, in {first}% in {order[0]} and in {last}% in {order[-1]}."
    else:
        headline = f"{isotope} {shape} from {order[0]} to {order[-1]}"
        measured = f"It is in {first}% of the particles of {order[0]} and in {last}% of {order[-1]}."
    words = {"rises": "rise", "falls": "fall", "peak": "are highest inside"}
    for way in ("rises", "falls", "peak"):
        names = [name for name, other, _shares in changes[1:MOST_LINES] if other == way]
        if names:
            verb = words[way] if len(names) > 1 else way if way != "peak" else "is highest inside"
            measured += f" {' and '.join(names)} {verb}{' too' if way == shape else ''}."
    return Said(headline, measured)


def series_figure(s, ctx: FigureContext) -> dict | None:
    """The isotopes that change most, and where along the series each isotope is highest."""
    facts = s.facts or {}
    order, changes = facts.get("order") or [], facts.get("changes") or ()
    said = series_said(order, changes)
    if not said or ctx.table is None or not set(order) <= set(map(str, ctx.table.samples())):
        return None
    isotopes = [name for name, *_rest in changes[:MOST_LINES] if name in ctx.table.labels]
    along = {"group_by": "sample", "group_order": list(order), "xtick_rotation": 45 if len(order) > 5 else 0, "show_n": False,
             "frame": "open", "minor_ticks": False}
    return short_page([
        {**along, "kind": "bar", "title": "What changes most", "value": ", ".join(isotopes), "agg": "detect_pct", "error": "none", "edge_width": 0,
         "y_label": "% of the particles", "legend_loc": "below", "legend_cols": 4, "legend_frame": False},
        {**along, "kind": "ordered_map", "title": "Where each isotope is found most", "isotopes": "", "omap_order": ", ".join(order),
         "omap_merge": False}], _text(said), ctx, (1.0, 1.15))
