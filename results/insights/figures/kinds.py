"""Short figures about kinds of particles: types by composition, rare particles, and what an element comes with."""

from __future__ import annotations

import json

import numpy as np

from results.insights.figures.context import FigureContext, expression_of, unit_of
from results.insights.figures.difference import element_of, nothing_else, raised
from results.insights.figures.pairs import (
    Said,
    _by_sample,
    _start,
    _text,
    _unit_text,
    percent,
)
from results.insights.figures.populations import partners_of
from results.insights.figures.short import (
    MOST_NAMED,
    PLAIN,
    short_page,
    two_groups,
)
from results.insights.figures.view import View, view_of_table

SAME_COMPANY = 0.5
"""Share of rare particles that must have the same other isotope, so that they are one kind and not chance."""

MORE_THAN_USUAL = 2.0
"""How many times more often than in all particles that isotope must be found."""

ONLY_HERE = 0.8
"""Share of rare particles in one sample from which they are said to be there."""


def rare_kind(view: View, isotope) -> Said | None:
    """Whether the few particles with an isotope are one kind, because they have the same other isotopes.

    Args:
        view: The particles.
        isotope: Such as ``"45Sc"``.

    Returns:
        What was found, or None when they have nothing else in common.
    """
    mine = view.has(isotope)
    count = int(mine.sum())
    if not count:
        return None
    together = []
    for other in partners_of(view, isotope):
        held = view.has(other)
        share = float(held[mine].mean())
        if share >= SAME_COMPANY and share >= MORE_THAN_USUAL * float(held.mean()):
            together.append((other, share))
    if not together:
        return None
    places = {name: int((mine & samples).sum()) for name, samples in view.samples.items()}
    most = max(places, key=places.get)
    here = len(places) > 1 and places[most] >= ONLY_HERE * count
    companions = " and ".join(f"{other} ({percent(100 * share)}%)" for other, share in sorted(together, key=lambda one: -one[1])[:2])
    where = "" if not here else f", {'all' if places[most] == count else f'{places[most]:,}'} in {most}"
    return Said(f"A rare kind of particle has {isotope}: {count:,} of {len(mine):,}{where}",
                f"They also have {companions}, more often than other particles. The same elements each time: this is not chance.",
                (most,) if here else ())


def _company(ctx, view, isotope, rule, name, others) -> dict:
    """What else is in some particles and in the others."""
    alone = nothing_else(ctx.table, isotope)
    items = [alone, *partners_of(view, isotope)]
    return {"kind": "bar", "value": ", ".join(items), "item_labels": {alone: "nothing", **{name: raised(name) for name in items[1:]}}, "agg": "detect_pct", "error": "none",
            "bar_swap": True, "edge_width": 0, "y_label": "% of each group", **two_groups(rule, name, others)}


def rare_figure(s, ctx: FigureContext) -> dict | None:
    """In which samples the rare particles are, and what else is in them."""
    if ctx.table is None or not s.elements or s.elements[0] not in ctx.table.labels:
        return None
    view, isotope = view_of_table(ctx), s.elements[0]
    said = rare_kind(view, isotope)
    if not said:
        return None
    names = list(view.samples)
    company = {**_company(ctx, view, isotope, f"{isotope} > 0", f"with {isotope}", "all others"), "title": "What else is in them?"}
    where = {"kind": "bar", "title": f"Particles with {isotope}", "value": isotope, "agg": "detect", "error": "none", "edge_width": 0,
             "horizontal": len(names) <= MOST_NAMED, "y_label": "Particles", **_by_sample(names, said.blue or names)}
    return short_page([where, company] if len(names) > 1 else [company], _text(said), ctx)


def company_said(view: View, isotope) -> Said | None:
    """What an element is found with.

    Args:
        view: The particles.
        isotope: The most frequent isotope of the element.
    """
    mine = view.has(isotope)
    if not mine.any():
        return None
    same = [view.has(other) for other in view.isotopes if element_of(other) != element_of(isotope)]
    alone = 100.0 * float((~np.logical_or.reduce(same))[mine].mean()) if same else 100.0
    others = [(other, 100.0 * float(view.has(other)[mine].mean())) for other in partners_of(view, isotope)]
    first = others[0] if others else None
    headline = (f"{isotope} is mostly alone in its particles" if alone >= 50 or not first else
                f"{isotope} is mostly found with {first[0]}" if first[1] >= 50 else f"{isotope} is found with several other elements")
    with_it = ", ".join(f"{other} {percent(share)}%" for other, share in others[:4])
    return Said(headline, f"{int(mine.sum()):,} particles have it; {percent(alone)}% have no other element."
                f"{f' The others are found with it in this share of the particles: {with_it}.' if with_it else ''}")


def company_figure(s, ctx: FigureContext) -> dict | None:
    """What else is in the particles of an element, and how much of it they have."""
    start = _start(s, ctx, 1)
    said = start and company_said(start[0], s.elements[0])
    if not said:
        return None
    (view, _names, unit), isotope = start, s.elements[0]
    alone = nothing_else(ctx.table, isotope)
    company = {**_company(ctx, view, isotope, f"{isotope} > 0", f"with {isotope}", "without it"), "title": f"What else is in the {isotope} particles?"}
    amounts = {"kind": "histogram", "title": f"How much {isotope} is in one particle?", "value": expression_of(unit, isotope), "log_x": True,
               "bins": 45, "alpha": 0.6, "filter": f"{isotope} > 0", "x_label": f"{isotope} ({_unit_text(ctx, unit)})", "y_label": "Particles",
               **two_groups(alone, "nothing else", "with other elements")}
    return short_page([company, amounts], _text(said), ctx)


def types_said(types, apart=()) -> Said | None:
    """What is said about types of particles.

    Args:
        types (dict[str, float]): Name of each type -> its percentage of the particles with several elements.
        apart: ``(type, sample, its percentage there, the highest percentage in the other samples)`` for types that
            are more frequent in one sample.
    """
    if not types:
        return None
    order = sorted(types, key=types.get, reverse=True)
    names = ", ".join(f"{name} {percent(types[name])}%" for name in order[:4])
    text = f"Particles with several elements, by what they are made of: {names}."
    if len(order) > 4:
        text = f"{text[:-1]} and {len(order) - 4} more."
    if apart:
        text += "".join(f" {name} is {percent(here)}% in {sample}, {percent(others)}% or less elsewhere." for name, sample, here, others in apart[:2])
    return Said(f"There are {len(order)} kinds of particles" if len(order) > 1 else f"One kind of particle stands out: {order[0]}", text,
                tuple(dict.fromkeys(sample for _name, sample, _here, _others in apart)))


def types_figure(s, ctx: FigureContext) -> dict | None:
    """The types on a map of the compositions, what they are made of, and how large they are."""
    facts = s.facts or {}
    said = types_said(facts.get("types"), facts.get("apart") or ())
    panels = (s.config or {}).get("panels") or []
    definition = next((panel["types"] for panel in panels if (panel.get("types") or {}).get("types")), None)
    if not said or not definition or ctx.table is None or not set(definition["elements"]) <= set(ctx.table.labels):
        return None
    prefix = definition.get("prefix") or "counts"
    types = {"group_by": "types", "types": json.loads(json.dumps(definition)), "show_other": False, "filter": "n_elements >= 2"}
    elements = ", ".join(f"{prefix}:{name}" for name in definition["elements"])
    return short_page([
        {**types, "kind": "pca", "title": "Particles that are alike are near each other", "isotopes": ", ".join(definition["elements"]),
         "pca_transform": "clr", "pca_loadings": True, "marker_size": 7, "alpha": 0.5, "frame": "open", "minor_ticks": False, "legend": False},
        {**types, "kind": "composition", "title": "What they are made of", "isotopes": elements,
         "item_labels": {f"{prefix}:{name}": raised(name) for name in definition["elements"]}, "horizontal": True, "frame": "open",
         "legend_loc": "below", "legend_cols": 4, "legend_frame": False},
        {**types, "kind": "box", "title": "How large they are", "value": "total", "log_y": True, "show_outliers": False, "show_n": False,
         "y_label": "All isotopes of a particle" + (f" ({_unit_text(ctx, 'mass')})" if unit_of(ctx) == "mass" else " (counts)"),
         "xtick_rotation": 30, **PLAIN}], _text(said), ctx, (1.1, 1.25, 0.9))


