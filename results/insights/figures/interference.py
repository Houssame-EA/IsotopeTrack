"""Short figure about a mass whose particles may be made by another element."""

from __future__ import annotations

import json

import numpy as np

from results.insights.figures.context import FigureContext
from results.insights.figures.difference import raised
from results.insights.figures.pairs import (
    Said,
    _start,
    _where,
    _width,
    percent,
)
from results.insights.figures.short import BLUE, GREY, PLAIN, listed, short_page
from results.insights.figures.view import View, view_of_table

FEWEST_SUSPECTS = 10
"""Particles of the mass that a sample needs before it is looked at."""

WITH_IT = 0.6
"""Share of them that must come with the other element, unless some are known to be real."""

SAME_RATIO = 0.3
"""Largest spread of the ratio, in powers of ten: an interference is always about the same part of the other element."""


def made_by(view: View, parent, child, species, note="", least=WITH_IT) -> Said | None:
    """Whether the particles at a mass may be made by another element.

    Args:
        view: The particles.
        parent: The isotope that may make the signal, such as ``"28Si"``.
        child: The isotope that it is taken for, such as ``"44Ca"``.
        species: What it may be, such as ``"SiO⁺"``.
        note: Whether the real element was checked on another isotope.
        least: Share of the particles at the mass that must have the other element too.

    Returns:
        What was found, or None when no sample has enough of these particles with the other element.
    """
    one, other = view.amount_in_counts(parent), view.amount_in_counts(child)
    looked_at = {name: mine & (other > 0) for name, mine in view.samples.items() if (mine & (other > 0)).sum() >= FEWEST_SUSPECTS}

    def holds(mine):
        both = mine & (one > 0)
        return both.sum() >= least * mine.sum() and _width(other[both] / one[both]) <= SAME_RATIO
    clear = [name for name, mine in looked_at.items() if holds(mine)]
    if not clear:
        return None
    mine = np.logical_or.reduce([view.samples[name] for name in clear]) & (other > 0)
    both = mine & (one > 0)
    share, ratio = 100.0 * both.sum() / mine.sum(), 100.0 * float(np.median(other[both] / one[both]))
    return Said(f"{child} may be {species} from {parent}{_where(clear, looked_at, view)}",
                f"{percent(share)}% of the {int(mine.sum()):,} particles with {child} also have {parent}, with about the same ratio each time "
                f"({ratio:.2g}%).{f' {note}' if note else ''}", tuple(clear) if len(clear) < len(view.samples) else (), ratio,
                tuple(clear) if len(clear) < len(view.samples) else ())


def interference_figure(s, ctx: FigureContext) -> dict | None:
    """Both masses in the same particles, and how often the suspect is seen the more of the other element there is."""
    facts = s.facts or {}
    start = _start(s, ctx, len(s.elements))
    if not start or len(s.elements) < 2:
        return None
    parent, child = s.elements[:2]
    view = view_of_table(ctx)
    said = made_by(view, parent, child, facts.get("species") or "an interference", facts.get("note") or "",
                   facts.get("least") or WITH_IT)
    if not said:
        return None
    only = " or ".join(f"sample == {json.dumps(name)}" for name in said.only)
    signal = view.amount_in_counts(parent)
    if said.only:
        signal = signal[np.logical_or.reduce([view.samples[name] for name in said.only])]
    held = signal[signal > 0]
    edges = np.unique(np.quantile(held, (0.5, 0.8, 0.95)))
    steps = [(f"no {raised(parent)}", f"counts:{parent} <= 0", GREY)]
    bounds = [0.0, *map(float, edges)]
    for low, high in zip(bounds, [*bounds[1:], None]):
        name = f"over {low:,.0f}" if high is None else f"{low:,.0f} to {high:,.0f}" if low else f"up to {high:,.0f}"
        rule = f"counts:{parent} > {low:.6g}" + (f" and counts:{parent} <= {high:.6g}" if high is not None else "")
        steps.append((name, rule, BLUE))
    where = f" Seen in {listed(said.only)}." if said.only else ""
    more = f" {facts['more']}" if facts.get("more") else ""
    return short_page([
        {"kind": "scatter", "title": f"{child} and {parent} in the same particle", "x": f"counts:{parent}", "y": f"counts:{child}", "log_x": True,
         "log_y": True, "filter": only, "marker_size": 10, "alpha": 0.5, "edge_width": 0, "x_label": f"{parent} (counts)", "y_label": f"{child} (counts)",
         "color": BLUE, "ratio_lines": f"{said.value / 100:.4g}", **PLAIN},
        {"kind": "bar", "title": f"The more {parent}, the more often {child}?", "value": child, "agg": "detect_pct", "filter": only, "group_by": "rules",
         "rules": [{"name": name, "when": rule, "color": color} for name, rule, color in steps], "show_other": False, "error": "ci95",
         "edge_width": 0, "show_n": False, "x_label": f"{parent} in the particle (counts)", "y_label": f"% of particles with {child}", **PLAIN,
         "xtick_rotation": 20}],
        f"**{facts.get('title') or said.headline}.** {said.measured}{more}{where}", ctx)
