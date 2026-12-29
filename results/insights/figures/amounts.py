"""Short figures about how much is in a particle: amounts cut by the detection limit, and a few particles that hold most."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from results.insights.figures.context import (
    FigureContext,
    expression_of,
    limit_line,
    unit_of,
)
from results.insights.figures.difference import element_of, raised
from results.insights.figures.pairs import (
    Said,
    _text,
    _unit_text,
    percent,
)
from results.insights.figures.short import (
    BLUE,
    PLAIN,
    short_page,
    two_groups,
)
from results.insights.figures.view import View, view_of_table

FEWEST_FOR_SHAPE = 100
"""Particles of an isotope that a sample needs before the shape of its amounts is looked at."""

NEAR = 2.0
"""An amount is near the limit when it is less than this many times the smallest one."""

MUST_BE_NEAR = 0.6
"""Share of the particles near the limit from which the smaller ones are said to be missed."""

LARGEST = 0.01
"""The largest particles: this share of all that have the isotope."""

HOLD = 0.5
"""Share of the total amount in the largest particles that is reported."""

FEWEST_FOR_TOTAL = 300
"""Particles of an isotope that are needed to ask who holds its total amount."""

MOST_ISOTOPES = 8
"""How many isotopes the bars show."""


@dataclass(frozen=True)
class Shares(Said):
    """A finding about several isotopes.

    Attributes:
        shares (tuple[tuple[str, float, float]]): Isotope, percentage and the amount that parts its particles, the
            highest percentage first.
    """

    shares: tuple = ()


def _one_each(found) -> tuple:
    """The highest percentage of each element."""
    best = {}
    for one in sorted(found, key=lambda one: -one[1]):
        best.setdefault(element_of(one[0]), one)
    return tuple(best.values())


def _names(shares, most=3) -> str:
    names = [name for name, _share, _cut in shares]
    return " and ".join(filter(None, (", ".join(names[:-1]), names[-1]))) if len(names) <= most else f"{len(names)} elements"


def _shape_cut(values) -> bool:
    """Whether a histogram of amounts starts at its highest point, as when its left part is missing."""
    logs = np.log10(values)
    low, high = np.percentile(logs, (0.5, 99.5))
    if high - low < 0.3:
        return False
    counts, _edges = np.histogram(logs, bins=20, range=(low, high))
    return int(np.argmax(counts)) <= 2


def near_limit(view: View) -> Shares | None:
    """The isotopes of which the smaller particles are missed, so that their medians are too high.

    An isotope counts when the amounts of most samples start at their most frequent value and are mostly near the
    smallest one.

    Args:
        view: The particles.

    Returns:
        What was found, one isotope for each element, or None.
    """
    found = []
    for isotope in view.isotopes:
        amount, looked_at, cut = view.amount(isotope), 0, []
        for mine in view.samples.values():
            values = amount[mine]
            values = values[values > 0]
            if values.size < FEWEST_FOR_SHAPE:
                continue
            looked_at += 1
            smallest = float(np.percentile(values, 1))
            share = float((values < NEAR * smallest).mean())
            if share >= MUST_BE_NEAR and _shape_cut(values):
                cut.append(share)
        if looked_at and 2 * len(cut) > looked_at:
            whole = amount[amount > 0]
            limit = NEAR * float(np.percentile(whole, 1))
            found.append((isotope, 100.0 * float((whole < limit).mean()), limit))
    shares = _one_each(found)
    if not shares:
        return None
    return Shares(f"Small particles of {_names(shares)} are missed", "Most of the particles that were found are just above the "
                  f"detection limit ({percent(shares[0][1])}% for {shares[0][0]}), so there are more below it. Medians are too high, and samples "
                  "with another limit cannot be compared by them.", shares=shares)


def few_hold_most(view: View) -> Shares | None:
    """The isotopes of which a few large particles hold most of the total amount.

    Args:
        view: The particles.

    Returns:
        What was found, one isotope for each element, or None.
    """
    found = []
    for isotope in view.isotopes:
        amount = view.amount(isotope)
        amount = np.sort(amount[amount > 0])
        if amount.size < FEWEST_FOR_TOTAL:
            continue
        cut = float(amount[-max(1, round(LARGEST * amount.size))])
        share = float(amount[amount >= cut].sum() / amount.sum())
        if share >= HOLD:
            found.append((isotope, 100.0 * share, cut))
    shares = _one_each(found)
    if not shares:
        return None
    listed = ", ".join(f"{percent(share)}% of {name}" for name, share, _cut in shares[:3])
    return Shares(f"A few large particles hold most of {_names(shares)}", f"The largest 1% of its particles hold {listed}. The total "
                  "amount depends on how many of these few arrive: compare totals only with many runs, and use medians.", shares=shares)


def _bars(shares, title, axis, rules) -> dict:
    """One bar for each isotope."""
    return {"kind": "bar", "title": title, "value": ", ".join(rules), "item_labels": dict(zip(rules, (raised(one[0]) for one in shares))),
            "agg": "mean", "error": "none", "drop_zeros": False, "bar_swap": True, "horizontal": len(shares) > 1, "group_by": "none",
            "color": BLUE, "edge_width": 0, "y_label": axis, "bar_values": True, **PLAIN}


def _amounts(ctx, isotope, unit, title, groups) -> dict:
    """The histogram of one isotope, in two colours."""
    return {"kind": "histogram", "title": title, "value": expression_of(unit, isotope), "log_x": True, "bins": 45, "alpha": 0.7,
            "x_label": f"{isotope} ({_unit_text(ctx, unit)})", "y_label": "Particles", **groups}


def limit_figure(s, ctx: FigureContext) -> dict | None:
    """The amounts of the isotope that is cut most, and the share near the limit for all that are cut."""
    said = ctx.table is not None and near_limit(view_of_table(ctx))
    if not said:
        return None
    unit, shares = unit_of(ctx), said.shares[:MOST_ISOTOPES]
    isotope, _share, cut = shares[0]
    value = {one[0]: expression_of(unit, one[0]) for one in shares}
    line = limit_line(ctx, unit, isotope) if ctx.limits.get((unit, isotope)) else {}
    panels = [_amounts(ctx, isotope, unit, f"{isotope} starts at the limit",
                       {**two_groups(f"{value[isotope]} < {cut:.6g}", "near the limit", "larger ones"), **line}),
              _bars(shares, "How many are near the limit?", "% of the particles with this isotope",
                    [f"100 * ({value[name]} < {limit:.6g}) / ({value[name]} > 0)" for name, _part, limit in shares])]
    return short_page(panels, _text(said), ctx)


def few_figure(s, ctx: FigureContext) -> dict | None:
    """The amounts of the isotope with the most uneven particles, and the share of the largest ones for all isotopes."""
    said = ctx.table is not None and few_hold_most(view_of_table(ctx))
    if not said:
        return None
    unit, shares, view = unit_of(ctx), said.shares[:MOST_ISOTOPES], view_of_table(ctx)
    isotope, _share, cut = shares[0]
    value = {one[0]: expression_of(unit, one[0]) for one in shares}
    rules = []
    for name, _part, limit in shares:
        amount = view.amount(name)
        per_particle = 100.0 * len(amount) / float(amount.sum())
        rules.append(f"{per_particle:.8g} * {value[name]} * ({value[name]} >= {limit:.6g})")
    look = {**two_groups(f"{value[isotope]} >= {cut:.6g}", "largest 1%", "all others"), "vlines": f"{cut:.4g}"}
    panels = [_amounts(ctx, isotope, unit, f"How much {isotope} is in one particle?", look),
              _bars(shares, "What the largest 1% of the particles hold", "% of the total amount", rules)]
    return short_page(panels, _text(said), ctx)
