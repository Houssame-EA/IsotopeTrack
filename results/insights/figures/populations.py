"""Short figures about two populations of particles: two sizes, or two kinds of which only one goes with another isotope."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from results.insights.evidence import TWO_PEAKS_SEPARATION, TWO_PEAKS_SHARE, ratio_peaks
from results.insights.figures.context import FigureContext, expression_of
from results.insights.figures.difference import CLEAR, element_of, nothing_else
from results.insights.figures.pairs import (
    CLEAR_R,
    Said,
    _by_sample,
    _start,
    _text,
    _unit_text,
    _where,
    number,
    percent,
    rising_figure,
    rising_together,
)
from results.insights.figures.short import (
    MOST_NAMED,
    WITH_LEGEND,
    between,
    short_page,
    two_groups,
)
from results.insights.figures.view import View
from results.insights.statistics import detect_bimodality

RIGHT = "#e8743b"
"""Colour of the second Y axis."""

FEWEST_OF_A_KIND = 50
"""Particles that each of two populations needs in a sample."""

MOST_PARTNERS = 6
"""How many other isotopes are looked at to tell two populations apart."""

OTHER_KIND = 0.2
"""Share of the particles large enough to show the second isotope that must have none of it, and that must have it."""

ALSO = 0.5
"""How much of :data:`OTHER_KIND` is enough in the other samples once one sample clearly has two kinds, so that a
sample just below the limit is not called different."""

ALSO_R = 0.4
"""The same for the correlation."""

SAME_AMOUNT = 1.3
"""Factor between two medians below which the amounts are called about the same."""


@dataclass(frozen=True)
class Split(Said):
    """What was found about two populations.

    Attributes:
        cut (float): The amount between a small and a large population.
        partner (str): The isotope that is mostly found in one of them, or an empty text.
    """

    cut: float = 0.0
    partner: str = ""


def _r(one, other) -> float:
    """The correlation of two amounts on a log scale, 0 when there are too few particles."""
    both = (one > 0) & (other > 0)
    if both.sum() < FEWEST_OF_A_KIND:
        return 0.0
    one, other = np.log(one[both]), np.log(other[both])
    return float(np.corrcoef(one, other)[0, 1]) if np.ptp(one) > 0 and np.ptp(other) > 0 else 0.0


def _amount(view: View, value) -> str:
    from utils.unit import units
    return f"{number(value)} {units.unit('mass') if view.prefix == 'mass' else 'counts'}"


def large_enough(x, y):
    """Which particles would show the second isotope if they were like those that have it.

    A small particle can seem to be without an isotope only because it has too little of it to be detected. The
    isotope is expected in a particle when a low ratio of the particles that have both (their 10th percentile) puts
    its amount above the smallest amounts that were found (their 10th percentile).

    Args:
        x (np.ndarray): Amounts of the first isotope.
        y (np.ndarray): Amounts of the second one, 0 where it was not found.

    Returns:
        np.ndarray: One yes or no for each particle; all no when no particle has both.
    """
    both = (x > 0) & (y > 0)
    if not both.any():
        return np.zeros(len(x), dtype=bool)
    return x * np.percentile(y[both] / x[both], 10) >= np.percentile(y[both], 10)


def _kinds(x, y):
    """Share of the large enough particles without the second isotope and the correlation of the others, or None."""
    shown = large_enough(x, y)
    with_it, without = shown & (y > 0), shown & (y <= 0)
    if min(with_it.sum(), without.sum()) < FEWEST_OF_A_KIND:
        return None
    return float(without.sum() / shown.sum()), _r(x, y)


def two_kinds(view: View, a, b) -> Split | None:
    """Whether the particles with an isotope are of two kinds: with another one that rises with it, and without it.

    Args:
        view: The particles.
        a: The isotope that both kinds have.
        b: The isotope that only one kind has.

    Returns:
        What was found, or None when no sample has two kinds.
    """
    x, y = view.amount(a), view.amount(b)
    looked_at = {}
    for name, mine in view.samples.items():
        mine = mine & (x > 0)
        found = _kinds(x[mine], y[mine])
        if found is not None:
            looked_at[name] = found
    if not any(OTHER_KIND <= share <= 1 - OTHER_KIND and r >= CLEAR_R for share, r in looked_at.values()):
        return None
    clear = [name for name, (share, r) in looked_at.items()
             if ALSO * OTHER_KIND <= share <= 1 - ALSO * OTHER_KIND and r >= ALSO_R]
    mine = np.logical_or.reduce([view.samples[name] for name in clear]) & (x > 0)
    with_it, without = float(np.median(x[mine & (y > 0)])), float(np.median(x[mine & (y <= 0)]))
    rises = between([looked_at[name][1] for name in clear], lambda r: f"{r:.2f}")
    alone = between([100 * looked_at[name][0] for name in clear], percent)
    if max(with_it, without) < SAME_AMOUNT * min(with_it, without):
        amounts = f"Both have about the same amount of {a} (median {_amount(view, float(np.median(x[mine])))})."
    else:
        amounts = (f"Those with {b} have {'more' if with_it > without else 'less'} {a}: median {_amount(view, with_it)}, "
                   f"without {b} {_amount(view, without)}.")
    only = tuple(clear) if len(clear) < len(view.samples) else ()
    return Split(f"There are two kinds of {a} particles{_where(clear, looked_at, view)}: with {b} and without",
                 f"In one kind {b} rises with {a} (r = {rises}). In the other there is no {b}: {alone}% of the particles "
                 f"with enough {a} to show it. {amounts}", only, only=only, partner=b)


def partners_of(view: View, isotope) -> list:
    """The isotopes of other elements most often found with an isotope, one for each element, the most frequent first."""
    mine, counts = view.has(isotope), {}
    for label in view.isotopes:
        if element_of(label) != element_of(isotope):
            counts[label] = int((view.has(label) & mine).sum())
    best = {}
    for label in sorted(counts, key=lambda label: (-counts[label], label)):
        if counts[label]:
            best.setdefault(element_of(label), label)
    return list(best.values())[:MOST_PARTNERS]


def _tells_apart(view: View, others, one, other):
    """The isotope whose share differs most between two groups, and its share in both; no name below :data:`CLEAR` points."""
    best = "", 0.0, 0.0
    for isotope in others:
        shares = [100.0 * float(view.has(isotope)[group].mean()) for group in (one, other)]
        if abs(shares[0] - shares[1]) >= max(CLEAR, abs(best[1] - best[2])):
            best = isotope, *shares
    return best


def two_ratios(view: View, a, b) -> Split | None:
    """Whether the particles with two isotopes have two ratios inside a sample, so that the cloud has two lines.

    Args:
        view: The particles.
        a: The isotope on top of the ratio.
        b: The isotope below.

    Returns:
        What was found, or None when most samples have one ratio.
    """
    x, y = view.amount(a), view.amount(b)
    both = (x > 0) & (y > 0)
    ratio = np.divide(x, y, out=np.zeros(len(x)), where=both)
    looked_at = {name: found for name, mine in view.samples.items() if (found := ratio_peaks(ratio[mine & both]))}
    if not any(found["two"] for found in looked_at.values()):
        return None
    clear = [name for name, found in looked_at.items() if found["two"] or (
        found["separation"] >= TWO_PEAKS_SEPARATION and min(found["shares"]) >= ALSO * TWO_PEAKS_SHARE)]
    if 2 * len(clear) < len(looked_at):
        return None
    mine = np.logical_or.reduce([view.samples[name] for name in clear]) & both
    found = ratio_peaks(ratio[mine])
    if not found["two"]:
        return None
    cut, middle = float(found["split"]), [number(value) for value in found["centres"]]
    high, low = mine & (ratio >= cut), mine & (ratio < cut)
    measured = (f"{percent(100.0 * low.sum() / mine.sum())}% of the {mine.sum():,} particles with both are around {middle[0]} "
                f"(r = {_r(x[low], y[low]):.2f}), the others around {middle[1]} (r = {_r(x[high], y[high]):.2f}).")
    others = [other for other in partners_of(view, a) if element_of(other) != element_of(b)]
    partner, in_high, in_low = _tells_apart(view, others, high, low)
    if partner:
        measured += (f" {percent(in_high)}% of those with the higher ratio also have {partner}, of the others "
                     f"{percent(in_low)}%.")
    only = tuple(clear) if len(clear) < len(view.samples) else ()
    where = _where(clear, looked_at, view)
    return Split(f"{a} / {b} has two values{where}: there are two kinds of these particles", measured, only,
                 only=only, cut=cut, partner=partner)


def two_ratios_or_one(view: View, a, b) -> Said | None:
    """What a correlation card says: two ratios when a sample has them, otherwise whether both isotopes rise together."""
    return two_ratios(view, a, b) or rising_together(view, a, b)


def two_sizes(view: View, isotope) -> Split | None:
    """Whether the amounts of an isotope fall into a small and a large population.

    Args:
        view: The particles.
        isotope: Such as ``"197Au"``.

    Returns:
        What was found, or None when there is one population in every sample.
    """
    amount = view.amount(isotope)
    looked_at = [name for name, mine in view.samples.items() if (mine & (amount > 0)).sum() >= 2 * FEWEST_OF_A_KIND]
    found = {name: detect_bimodality(amount[view.samples[name]]) for name in looked_at}
    clear = [name for name in looked_at if found[name] is not None]
    if not clear:
        return None
    mine = np.logical_or.reduce([view.samples[name] for name in clear])
    split = detect_bimodality(amount[mine])
    if split is None:
        clear = [max(clear, key=lambda name: found[name]["valley_depth"])]
        mine, split = view.samples[clear[0]], found[clear[0]]
    cut, (low, high) = float(split["split"]), split["modes"]
    small, large = mine & (amount > 0) & (amount < cut), mine & (amount >= cut)
    measured = (f"They are around {_amount(view, low)} and {_amount(view, high)}; "
                f"{percent(100.0 * large.sum() / (small | large).sum())}% are in the larger one.")
    partner, in_large, in_small = _tells_apart(view, partners_of(view, isotope), large, small)
    if partner:
        x, y = amount[small | large], view.amount(partner)[small | large]
        unsure = in_large > in_small and (large_enough(x, y) & (x < cut)).sum() < FEWEST_OF_A_KIND
        more, less, words = (in_large, in_small, ("larger", "smaller")) if in_large > in_small else (
            in_small, in_large, ("smaller", "larger"))
        measured += f" {percent(more)}% of the {words[0]} ones also have {partner}, of the {words[1]} ones {percent(less)}%."
        r = _r(amount[large if in_large > in_small else small], view.amount(partner)[large if in_large > in_small else small])
        if r >= CLEAR_R:
            measured += f" There, {isotope} and {partner} rise together (r = {r:.2f})."
        if unsure:
            measured += f" The smaller ones may have too little {isotope} to show {partner}."
    only = tuple(clear) if len(clear) < len(view.samples) else ()
    return Split(f"There are two populations of {isotope} particles{_where(clear, looked_at, view)}", measured, only,
                 only=only, cut=cut, partner=partner)


def _only(said) -> str:
    """The filter for the samples that have what was found, or an empty text for all."""
    import json
    return " or ".join(f"sample == {json.dumps(name)}" for name in said.only)


def _and(*rules) -> str:
    return " and ".join(f"({rule})" for rule in rules if rule)


def kinds_figure(s, ctx: FigureContext) -> dict | None:
    """The histogram of both kinds with the share of the other isotope on the right axis, both isotopes, and each sample."""
    start = _start(s, ctx, 2)
    said = start and two_kinds(start[0], *s.elements)
    if not said:
        return None
    (view, names, unit), (a, b) = start, s.elements
    what, value = _unit_text(ctx, unit), expression_of(unit, a)
    kinds = two_groups(f"{b} > 0", f"with {b}", f"without {b}")
    panels = [
        {"kind": "histogram", "title": f"How much {a} is in one particle?", "value": value, "log_x": True, "bins": 40,
         "alpha": 0.6, "x_label": f"{a} ({what})", "y_label": "Particles", "filter": _only(said), "y2": b,
         "y2_label": f"% of these particles with {b}", "y2_color": RIGHT, **kinds},
        {"kind": "density", "title": f"{a} and {b} in the same particle", "x": value, "y": expression_of(unit, b),
         "log_x": True, "log_y": True, "x_label": f"{a} ({what})", "y_label": f"{b} ({what})", "colormap": "Blues",
         "cbar_label": "Particles", "filter": _only(said), "legend": False, "frame": "open", "minor_ticks": False}]
    if len(names) >= 2:
        repeated = max(map(len, view.runs.values())) >= 2
        panels.append({"kind": "bar", "title": f"How many {a} particles have {b}?", "value": b, "agg": "detect_pct",
                       "filter": f"{a} > 0", "error": "none", "bar_rep_dots": repeated, "horizontal": len(names) <= MOST_NAMED,
                       "edge_width": 0, "y_label": f"% of the {a} particles" + (" (a dot is one run)" if repeated else ""),
                       **_by_sample(names, said.blue)})
    return short_page(panels, _text(said), ctx, (1.25, 1.15, 1.0)[:len(panels)])


def correlation_figure(s, ctx: FigureContext) -> dict | None:
    """Both isotopes and their ratio with each of two ratios in its own colour, or the figure of one ratio."""
    start = _start(s, ctx, 2)
    said = start and two_ratios(start[0], *s.elements)
    if not said:
        return rising_figure(s, ctx)
    (view, names, unit), (a, b) = start, s.elements
    what, x, y = _unit_text(ctx, unit), expression_of(unit, a), expression_of(unit, b)
    groups = {**two_groups(f"{x} / {y} >= {said.cut:.6g}", "higher ratio", "lower ratio"), **WITH_LEGEND}
    both = f"{a} > 0 and {b} > 0"
    panels = [
        {"kind": "scatter", "title": f"{a} and {b} in the same particle", "x": y, "y": x, "log_x": True, "log_y": True,
         "marker_size": 7, "alpha": 0.45, "edge_width": 0, "x_label": f"{b} ({what})", "y_label": f"{a} ({what})",
         "filter": _and(both, _only(said)), **groups},
        {"kind": "histogram", "title": f"{a} / {b} of each particle", "value": f"{x} / {y}", "log_x": True, "bins": 45,
         "alpha": 0.6, "x_label": f"{a} / {b}", "y_label": "Particles", "filter": _and(both, _only(said)),
         **({"y2": said.partner, "y2_label": f"% of these particles with {said.partner}", "y2_color": RIGHT}
            if said.partner else {}), **groups}]
    if len(names) >= 2:
        repeated = max(map(len, view.runs.values())) >= 2
        panels.append({"kind": "bar", "title": "How many have the higher ratio?", "value": f"{x} / {y} >= {said.cut:.6g}",
                       "agg": "detect_pct", "filter": both, "error": "none", "bar_rep_dots": repeated,
                       "horizontal": len(names) <= MOST_NAMED, "edge_width": 0,
                       "y_label": "% of the particles with both" + (" (a dot is one run)" if repeated else ""),
                       **_by_sample(names, said.blue)})
    return short_page(panels, _text(said), ctx, (1.1, 1.2, 1.0)[:len(panels)])


def sizes_figure(s, ctx: FigureContext) -> dict | None:
    """The histogram of both populations with the isotope that tells them apart on the right axis, and what else is in them."""
    start = _start(s, ctx, 1)
    if not start:
        return None
    (view, _names, unit), isotope = start, s.elements[0]
    said = two_sizes(view, isotope)
    if not said:
        return None
    what, value = _unit_text(ctx, unit), expression_of(unit, isotope)
    sizes = {**two_groups(f"{value} >= {said.cut:.6g}", "larger ones", "smaller ones"), **WITH_LEGEND}
    histogram = {"kind": "histogram", "title": f"How much {isotope} is in one particle?", "value": value, "log_x": True,
                 "bins": 50, "alpha": 0.6, "x_label": f"{isotope} ({what})", "y_label": "Particles", "filter": _only(said),
                 **sizes}
    alone = nothing_else(ctx.table, isotope)
    items = [alone, *partners_of(view, isotope)]
    with_it = {"kind": "bar", "title": "What else is in them?", "value": ", ".join(items), "item_labels": {alone: "nothing"},
               "agg": "detect_pct", "error": "none", "filter": _and(f"{isotope} > 0", _only(said)), "bar_swap": True,
               "edge_width": 0, "y_label": "% of each population", **sizes}
    panels = [histogram, with_it]
    if said.partner:
        histogram.update(y2=said.partner, y2_label=f"% of these particles with {said.partner}", y2_color=RIGHT)
        panels.insert(1, {"kind": "scatter", "title": f"{isotope} and {said.partner} in the same particle", "x": value,
                          "y": expression_of(unit, said.partner), "log_x": True, "log_y": True, "marker_size": 8, "alpha": 0.5,
                          "edge_width": 0, "x_label": f"{isotope} ({what})", "y_label": f"{said.partner} ({what})",
                          "filter": _only(said), **sizes})
    return short_page(panels, _text(said), ctx, (1.25, 1.0, 1.1) if len(panels) == 3 else None)
