"""Figures about the groups of a Clustering node: all of them, and the story of one group."""

from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np

from results.figure_builder.core.ordering import natural_key
from results.insights.figures.context import FigureContext, expression_of, unit_of
from results.insights.figures.difference import (
    FEWEST,
    element_of,
    find_difference,
    raised,
)
from results.insights.figures.pairs import (
    CLEAR_R,
    FEWEST_PAIRS,
    Said,
    _text,
    _unit_text,
    number,
    percent,
)
from results.insights.figures.populations import _r, partners_of
from results.insights.figures.runs import run_rule
from results.insights.figures.short import (
    BLUE,
    GREY,
    MOST_NAMED,
    PLAIN,
    WITH_LEGEND,
    between,
    left_out,
    listed,
    story_page,
    two_groups,
)
from results.insights.figures.view import View, view_of_table

USUAL = 0.5
"""Share of the particles of a group that must have an isotope before the group is described by it."""

MOST_SHOWN = 10
"""How many isotopes, and how many groups, are drawn."""

OTHER_GROUPS = "all other particles"


@dataclass(frozen=True)
class Group(Said):
    """What is said about one group.

    Attributes:
        isotopes (tuple[str]): The usual isotopes of its particles, one for each element, the most frequent first.
        shares (dict): Sample -> percentage of the particles of each run that are in the group.
    """

    isotopes: tuple = ()
    shares: dict = None


def places_of(view: View):
    """The real samples behind the groups, each with its runs.

    Returns:
        dict[str, list[tuple[str, np.ndarray]]]: Sample -> its runs, as ``(name, particles)``.
    """
    runs = {}
    for name, masks in view.runs.items():
        for called, mask in zip(view.run_names[name], masks):
            place = view.places.get(called, ("", str(called)))
            runs[place] = runs[place] | mask if place in runs else mask
    found = {}
    for sample, called in sorted(runs, key=lambda place: natural_key(" ".join(place))):
        found.setdefault(sample, []).append((called, runs[sample, called]))
    return found


def usual_isotopes(view: View, mine) -> tuple:
    """The isotopes that at least half of some particles have, one for each element, the most frequent first."""
    shares = {name: float(view.has(name)[mine].mean()) for name in view.isotopes} if mine.any() else {}
    best = {}
    for name in sorted(shares, key=shares.get, reverse=True):
        if shares[name] >= USUAL or (not best and shares[name] > 0):
            best.setdefault(element_of(name), name)
    return tuple(best.values())


def about_group(view: View, name) -> Group | None:
    """What the particles of a group are, in which samples they are, and what makes them unlike all others.

    Args:
        view: The particles, with the groups as samples.
        name: The group.
    """
    mine = view.samples.get(name)
    if mine is None or not mine.any():
        return None
    everything = np.logical_or.reduce(list(view.samples.values()))
    shares = {}
    for sample, runs in places_of(view).items():
        values = [100.0 * float((mine & run).sum() / (everything & run).sum()) for _called, run in runs if (everything & run).sum() >= FEWEST]
        if values:
            shares[sample] = np.array(values)
    isotopes = usual_isotopes(view, mine)
    found = find_difference(shares)
    whole = 100.0 * float(mine.sum() / everything.sum())
    blue = ()
    if found is not None and found.apart:
        here = between([found.middle[one] for one in found.names], percent)
        headline = f"{listed(found.names)} {'have' if len(found.names) > 1 else 'has'} {'more' if found.more else 'fewer'} {name} particles"
        measured = f"They are {here}% of its particles" if len(found.names) == 1 else f"They are {here}% of their particles"
        measured += f", in the other samples {between(found.others, percent)}%."
        blue = found.names
    elif len(shares) > 1:
        headline = f"The {name} particles are in every sample" if min(map(np.median, shares.values())) > 0 else f"{name} particles"
        measured = f"They are {between([np.median(one) for one in shares.values()], percent)}% of the particles of each sample. No sample is clearly different."
    else:
        headline, measured = f"{percent(whole)}% of the particles are {name}", f"The group has {int(mine.sum()):,} particles."
    if isotopes:
        inside = ", ".join(f"{percent(100 * float(view.has(one)[mine].mean()))}% have {one}" for one in isotopes[:4])
        measured += f" {inside[0].upper()}{inside[1:]}."
        amount = view.amount(isotopes[0])
        here, rest = amount[mine & (amount > 0)], amount[everything & ~mine & (amount > 0)]
        if min(here.size, rest.size) >= FEWEST:
            times = float(np.median(here) / np.median(rest))
            measured += (f" They have about as much {isotopes[0]} as other particles with it." if 1 / 1.3 < times < 1.3 else
                         f" They have {number(times if times > 1 else 1 / times)} times {'more' if times > 1 else 'less'} {isotopes[0]} than other particles with it.")
    if len(isotopes) > 1:
        one, other = (view.amount(isotope) * mine for isotope in isotopes[:2])
        if ((one > 0) & (other > 0)).sum() >= FEWEST_PAIRS:
            r = _r(one, other)
            measured += (f" {isotopes[0]} and {isotopes[1]} rise together in them (r = {r:.2f})." if r >= CLEAR_R else
                         f" {isotopes[0]} and {isotopes[1]} do not rise together (r = {r:.2f}).")
    return Group(headline, measured, blue, whole, isotopes=isotopes, shares=shares)


def _map_or_tree(ctx, tree, colors=None) -> dict:
    """The dendrogram of a hierarchical clustering, or the map of the others."""
    look = {"group_by": "cluster" if ctx.table.clusters() else "sample", "hidden_groups": left_out(ctx.table), **PLAIN}
    if colors:
        look["group_colors"] = colors
    if tree:
        return {"kind": "cluster_tree", "title": "The tree of the groups", "x_label": "Branches of particles", **look}
    return {"kind": "pca", "title": "Particles that are alike are near each other", "marker_size": 6, "alpha": 0.5, **look}


def _isotopes_to_show(view: View) -> list:
    """The most frequent isotope of each element, at most :data:`MOST_SHOWN`."""
    counts, best = {name: int(view.has(name).sum()) for name in view.isotopes}, {}
    for name in sorted(counts, key=counts.get, reverse=True):
        if counts[name]:
            best.setdefault(element_of(name), name)
    return list(best.values())[:MOST_SHOWN]


def _made_of(ctx, view, names) -> dict:
    """How many particles of each group have each isotope."""
    return {"kind": "heatmap", "title": "What is in each group?", "isotopes": ", ".join(_isotopes_to_show(view)), "heat_rows": "groups",
            "group_by": "cluster" if ctx.table.clusters() else "sample", "hidden_groups": left_out(ctx.table), "group_order": names,
            "heat_value": "detect", "annotate": False, "xtick_rotation": 90, "colormap": "Blues", "cbar_label": "% of the particles of the group", "frame": "open",
            "minor_ticks": False}


def groups_said(view: View, how="") -> Said | None:
    """What is said about all groups together.

    Args:
        view: The particles, with the groups as samples.
        how: How they were made, such as ``"Hierarchical on PCA"``.
    """
    if not view.samples:
        return None
    total = sum(int(mine.sum()) for mine in view.samples.values())
    order = sorted(view.samples, key=lambda name: -view.samples[name].sum())
    largest = ", ".join(f"{name} {percent(100.0 * view.samples[name].sum() / total)}%" for name in order[:3])
    return Said(f"There are {len(order)} groups of particles", f"The largest are {largest}.{f' Made by {how}.' if how else ''}")


def groups_figure(s, ctx: FigureContext) -> dict | None:
    """The tree or the map of the groups, what is in each, and how many particles each has."""
    if ctx.table is None or not ctx.clusters:
        return None
    view, facts = view_of_table(ctx), s.facts or {}
    said = groups_said(view, facts.get("how") or "")
    if not said:
        return None
    names = sorted(view.samples, key=lambda name: -view.samples[name].sum())
    grouped = "cluster" if ctx.table.clusters() else "sample"
    many = {"kind": "bar", "title": "How many particles?", "value": "n_elements", "agg": "count", "error": "none", "horizontal": True,
            "group_by": grouped, "group_order": names, "hidden_groups": left_out(ctx.table), "group_colors": dict.fromkeys(names, BLUE),
            "edge_width": 0, "show_n": False, "y_label": "Particles", **PLAIN}
    first = [_map_or_tree(ctx, facts.get("tree"))] if facts.get("tree") or facts.get("map") else []
    return story_page([([*first, _made_of(ctx, view, names), many], (1.0, 1.4, 1.1)[-len(first) - 2:])], _text(said), ctx)


def _in_samples(view, said, rule) -> dict:
    """The percentage of the particles of each sample that are in the group."""
    places = places_of(view)
    rules = [{"name": name, "when": run_rule(called for called, _mask in runs), "color": BLUE if name in said.blue or not said.blue else GREY}
             for name, runs in places.items() if name in said.shares]
    return {"kind": "bar", "title": "In which samples are they?", "value": rule, "agg": "detect_pct", "group_by": "rules", "rules": rules, "show_other": False,
            "error": "none", "bar_rep_dots": max(map(len, said.shares.values())) >= 2, "horizontal": len(rules) <= MOST_NAMED, "edge_width": 0,
            "show_n": False, "y_label": "% of the particles of the sample", **PLAIN}


def group_figure(s, ctx: FigureContext) -> dict | None:
    """The story of one group: its place among the groups, what is in it, in which samples it is, and how much it has.

    The panels that need two usual isotopes, or several samples, are left out when there are none.
    """
    facts, table = s.facts or {}, ctx.table
    name = facts.get("group")
    if table is None or not ctx.clusters:
        return None
    view = view_of_table(ctx)
    said = about_group(view, name)
    if not said:
        return None
    unit, grouped = unit_of(ctx), "cluster" if table.clusters() else "sample"
    rule = f"{grouped} == {json.dumps(name)}"
    both = {**two_groups(rule, name, OTHER_GROUPS), **WITH_LEGEND}
    colors = {one: BLUE if one == name else GREY for one in view.samples}
    isotopes = list(said.isotopes)
    lead = isotopes[0] if isotopes else _isotopes_to_show(view)[0]
    mine = view.samples[name]
    others = sorted((one for one in _isotopes_to_show(view)), key=lambda one: -abs(float(view.has(one)[mine].mean()) - float(view.has(one)[~mine].mean())))
    items = list(dict.fromkeys([*isotopes, *others]))[:7]
    what = {"kind": "bar", "title": "What is in them?", "value": ", ".join(items), "item_labels": {one: raised(one) for one in items}, "agg": "detect_pct", "error": "none", "bar_swap": True, "edge_width": 0,
            "y_label": "% of each group of particles", **both}
    amount = {"kind": "histogram", "title": f"How much {lead} is in one particle?", "value": expression_of(unit, lead), "log_x": True, "bins": 40,
              "hist_percent": True, "alpha": 0.6, "x_label": f"{lead} ({_unit_text(ctx, unit)})", "y_label": f"% of the particles with {lead}", **both}
    top = [_map_or_tree(ctx, facts.get("tree"), colors)] if facts.get("tree") or facts.get("map") else []
    top.append(what)
    below = [_in_samples(view, said, rule)] if len(said.shares) > 1 else []
    below.append(amount)
    second = isotopes[1] if len(isotopes) > 1 else next((one for one in partners_of(view, lead) if (view.has(one) & mine).sum() >= FEWEST_PAIRS), None)
    if second:
        below.append({"kind": "scatter", "title": f"Do {lead} and {second} rise together?", "x": expression_of(unit, lead), "y": expression_of(unit, second), "log_x": True,
                      "log_y": True, "marker_size": 8, "alpha": 0.5, "edge_width": 0, "x_label": f"{lead} ({_unit_text(ctx, unit)})",
                      "y_label": f"{second} ({_unit_text(ctx, unit)})", **both})
    out = left_out(table)
    inside = " or ".join(f"{grouped} == {json.dumps(one)}" for one in out)
    for panel in (*top, *below):
        if inside and panel["kind"] not in ("cluster_tree", "pca"):
            panel["filter"] = f"not ({inside})"
    panels = [*top, *below]
    if len(panels) <= 3:
        rows = [(panels, None)]
    else:
        rows = [(panels[:2], (1.2, 1.0) if len(top) == 2 else None), (panels[2:], None)]
    return story_page(rows, _text(said), ctx)
