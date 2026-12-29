"""The figure of a finding that one sample, or a few, differ from all others in one isotope.

It asks three questions: how many particles have the isotope, how much of it is in one particle, and what else is
in these particles. The runs of each sample decide whether it is different: all of its runs have to be apart from
all runs of the other samples.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np

from core.model import Isotope
from results.insights import evidence as ev
from results.insights.figures.context import (
    KINDS,
    FigureContext,
    amount_label,
    amount_of,
    limit_line,
    unit_of,
)
from results.insights.figures.short import (
    GREY,
    MOST_NAMED,
    PLAIN,
    between,
    colors_of,
    labels_of,
    listed,
    short_page,
    two_groups,
)
from results.insights.series import series_order
from utils.unit import units

FEWEST = 20
"""Particles a run needs before it counts, so that a nearly empty run does not decide."""

FEWEST_AMOUNTS = 5
"""Particles with the isotope a run needs before its median counts."""

MOST_DIFFERENT = 3
"""How many samples can be different together; with more, it is not a few against the others."""

COMPANIONS = 5
"""How many other isotopes the last panel shows."""

CLEAR = 15.0
"""Percentage points by which the particles have to differ in what else they hold, to be written in the text."""

OTHERS = "all other samples"


@dataclass(frozen=True)
class Difference:
    """Which samples differ from the others.

    Attributes:
        names (tuple[str]): The samples, the most different first.
        more (bool): They have more than the others, not less.
        apart (bool): All of their runs are apart from all runs of the others.
        repeated (bool): Every sample that is compared has two runs or more.
        middle (dict[str, float]): The median of the runs of each sample.
    """

    names: tuple
    more: bool
    apart: bool
    repeated: bool
    middle: dict

    @property
    def others(self):
        """The values of the samples that are not different."""
        return [value for name, value in self.middle.items() if name not in self.names]


def runs_of(table, measure):
    """One value for each run of each sample.

    Args:
        table: The particles of the figure.
        measure: Gets the mask of the particles of a run, and returns its value or None.

    Returns:
        dict[str, np.ndarray]: Sample -> the values of its runs, for the samples that have any.
    """
    samples, runs = table.column("sample"), table.column("replicate")
    found = {}
    for name in map(str, table.samples()):
        mine = samples == name
        values = [measure(mine & (runs == run)) for run in dict.fromkeys(runs[mine].tolist())]
        values = [value for value in values if value is not None]
        if values:
            found[name] = np.asarray(values, dtype=float)
    return found


def share_of_runs(table, isotope):
    """The percentage of the particles of each run that have the isotope, see :func:`runs_of`."""
    held = np.nan_to_num(ev._eval(table, isotope)) > 0
    return runs_of(table, lambda run: 100.0 * held[run].mean() if run.sum() >= FEWEST else None)


def median_of_runs(table, value):
    """The median of a quantity in the particles of each run that have it, see :func:`runs_of`."""
    amounts = np.nan_to_num(ev._eval(table, value))

    def median(run):
        """The median of the particles of one run, or None when it has too few."""
        mine = amounts[run]
        mine = mine[mine > 0]
        return float(np.median(mine)) if mine.size >= FEWEST_AMOUNTS else None
    return runs_of(table, median)


def find_difference(runs) -> Difference | None:
    """The samples that are most different from the others.

    Args:
        runs (dict[str, np.ndarray]): Sample -> the values of its runs.

    Returns:
        The samples whose runs are all above, or all below, the runs of the others, with the largest step between
        them. When no sample is apart, the highest one. None with fewer than two samples.
    """
    if len(runs) < 2:
        return None
    middle = {name: float(np.median(values)) for name, values in runs.items()}
    repeated = min(map(len, runs.values())) >= 2
    order = sorted(middle, key=middle.get, reverse=True)
    best, step = None, 0.0
    for count in range(1, min(MOST_DIFFERENT, len(order) // 2) + 1):
        for more, few, rest in ((True, order[:count], order[count:]), (False, order[-count:][::-1], order[:-count])):
            high, low = (few, rest) if more else (rest, few)
            if min(runs[name].min() for name in high) <= max(runs[name].max() for name in low):
                continue
            above, below = min(middle[name] for name in high), max(middle[name] for name in low)
            wide = above / below if below > 0 else np.inf
            if wide > step * 1.05:
                best, step = (tuple(few), more), wide
    if best is None:
        return Difference((order[0],), True, False, repeated, middle)
    return Difference(*best, True, repeated, middle)


def companions(table, isotope):
    """The isotopes of other elements that are most often found with an isotope, one for each element.

    Args:
        table: The particles of the figure.
        isotope (str): Such as ``"48Ti"``.

    Returns:
        list[str]: The most frequent first, at most :data:`COMPANIONS`.
    """
    mine = np.nan_to_num(ev._eval(table, isotope)) > 0
    counts = {}
    for label in table.labels:
        if element_of(label) != element_of(isotope):
            counts[label] = int((np.nan_to_num(ev._eval(table, label))[mine] > 0).sum())
    chosen, seen = [], set()
    for label in sorted(counts, key=counts.get, reverse=True):
        if counts[label] and element_of(label) not in seen:
            seen.add(element_of(label))
            chosen.append(label)
    return chosen[:COMPANIONS]


def element_of(label) -> str:
    """The element of an isotope, or the label itself when it is not the name of one."""
    try:
        return Isotope.named(str(label)).element
    except ValueError:
        return str(label)


def _raised(label) -> str:
    """An isotope as it is written on plots, such as ``⁵⁶Fe``."""
    try:
        return Isotope.named(str(label)).superscript
    except ValueError:
        return str(label)


def nothing_else(table, isotope) -> str:
    """The expression that is true for particles without any other element than that of the isotope."""
    same = [label for label in table.labels if element_of(label) == element_of(isotope)]
    return f"(n_elements{''.join(f' - ({label} > 0)' for label in same)}) == 0"


def _percent(value) -> str:
    return f"{value:.0f}" if value >= 9.95 else f"{value:.1f}".removesuffix(".0")


def _bars(names, found, runs, title, **settings) -> dict:
    """The bars of all samples, with a dot for each run."""
    order = series_order(names) or sorted(names, key=lambda name: -found.middle.get(name, 0.0))
    level = len(names) <= MOST_NAMED
    repeated = max(map(len, runs.values())) >= 2
    different = found.names if found.apart else ()
    return {"kind": "bar", "title": title, "group_by": "sample", "group_order": order, "horizontal": level,
            "group_colors": colors_of(names, different), "group_labels": labels_of(names, different),
            "bar_rep_dots": repeated, "show_n": False, "edge_width": 0, **settings, **PLAIN}


def said_of_shares(found, isotope):
    """What was found about how many particles have an isotope: a headline and a sentence, see :func:`_said`."""
    return _said(found, isotope, lambda several, value: f"{value} of {'their' if several else 'its'} particles have "
                                                        f"{isotope}", "%", _percent)


def said_of_amounts(found, isotope, prefix):
    """What was found about how much of an isotope is in a particle: a headline and a sentence, see :func:`_said`.

    Args:
        found (Difference): The samples, with values in the chosen unit.
        isotope (str): Such as ``"208Pb"``.
        prefix (str): ``"mass"`` or ``"counts"``.
    """
    kind = KINDS.get(prefix)
    return _said(found, isotope, lambda several, value: f"{'their' if several else 'its'} median {isotope} particle "
                                                        f"has {value}",
                 f" {units.unit(kind)}" if kind else " counts",
                 (lambda v: units.text(v, kind, ".2g")) if kind else (lambda v: f"{v:,.0f}"))


def _said(found, isotope, what, unit, text):
    """Which samples are different, by how much, and how sure it is.

    Args:
        found (Difference): The samples.
        isotope (str): What was compared.
        what: Gives the words for one sample or for several, and their value.
        unit: Written behind a value, such as ``%``.
        text: Writes one number.

    Returns:
        tuple[str, str, str]: The headline, what was measured, and how sure it is (or an empty text).
    """
    several = len(found.names) > 1
    mine = between([found.middle[name] for name in found.names], text) + unit
    if not found.apart:
        near = max((name for name in found.middle if name not in found.names), key=found.middle.get)
        return (f"No sample is clearly different in {isotope}",
                f"{found.names[0]} has the highest value ({mine}), but its runs overlap with those of {near} "
                f"({text(found.middle[near])}{unit})", "")
    where = "the other samples" if len(found.others) > 1 else next(
        name for name in found.middle if name not in found.names)
    return (f"{listed(found.names)} {'are' if several else 'is'} different in {isotope}",
            f"{what(several, mine)}, in {where} {between(found.others, text)}{unit}",
            "" if found.repeated else "There are samples with only one run: measure repeats to be sure.")


def _companion_sentence(table, isotope, names, items) -> str:
    """The largest difference in what else is in the particles, or an empty text when they are alike."""
    held = np.nan_to_num(ev._eval(table, isotope)) > 0
    mine = np.isin(table.column("sample"), names)
    if (held & mine).sum() < FEWEST or (held & ~mine).sum() < FEWEST:
        return ""
    best, gap = "", CLEAR
    for expression, name in items.items():
        has = np.nan_to_num(ev._eval(table, expression)) > 0
        one, other = 100.0 * has[held & mine].mean(), 100.0 * has[held & ~mine].mean()
        if abs(one - other) >= gap:
            gap = abs(one - other)
            also = "have no other element" if name is None else f"also have {name}"
            best = (f" {_percent(one)}% of {'these' if len(names) == 1 else 'their'} {isotope} particles {also}, "
                    f"in the other samples {_percent(other)}%.")
    return best


def difference_figure(s, ctx: FigureContext) -> dict | None:
    """The page of a finding that samples differ in an isotope, in how often it is found or in how much there is.

    Args:
        s: The finding; its first element is the isotope.
        ctx: What the data offers the figure.

    Returns:
        A Figure Builder spec, or None when there is nothing to compare.
    """
    table, isotope = ctx.table, s.elements[0] if s.elements else ""
    if table is None or len(s.elements) != 1 or isotope not in table.labels:
        return None
    about_amount = (s.explain_key or s.category) == "comparison"
    amount, unit = amount_of(ctx, isotope), unit_of(ctx)
    runs = median_of_runs(table, amount) if about_amount else share_of_runs(table, isotope)
    found = find_difference(runs)
    if found is None:
        return None
    names = [str(name) for name in table.samples()]
    rule = " or ".join(f"sample == {json.dumps(name)}" for name in found.names)
    called = listed(found.names)
    dot = " (a dot is one run)" if max(map(len, runs.values())) >= 2 else ""
    others = OTHERS if len(names) - len(found.names) > 1 else next(n for n in names if n not in found.names)
    groups = two_groups(rule, called, others)

    shares = found if not about_amount else find_difference(share_of_runs(table, isotope)) or found
    share_bars = _bars(names, shares if not about_amount else _same_samples(found, shares), runs,
                       f"How many particles have {isotope}?", value=isotope, agg="detect_pct",
                       y_label=f"% of particles{dot}", **({} if dot else {"error": "ci95"}))
    amounts = {"kind": "histogram", "title": f"How much {isotope} is in one particle?", "value": amount, "log_x": True,
               "hist_percent": True, "bins": 45, "alpha": 0.6, "x_label": amount_label(ctx, isotope),
               "y_label": f"% of the {isotope} particles",
               **(limit_line(ctx, unit, isotope) if ctx.limits.get((unit, isotope)) else {}),
               **(groups if found.apart else {"color": GREY, **PLAIN})}
    found_with = companions(table, isotope)
    alone = nothing_else(table, isotope)
    items = {alone: None, **{label: label for label in found_with}}
    with_it = {"kind": "bar", "title": f"What else is in the {isotope} particles?", "value": ", ".join(items),
               "item_labels": {label: _raised(name) if name else "nothing" for label, name in items.items()}, "agg": "detect_pct", "error": "none", "filter": f"{isotope} > 0",
               "bar_swap": True, "y_label": f"% of the {isotope} particles", "edge_width": 0,
               **(groups if found.apart else {"group_by": "none", "color": GREY, **PLAIN})}
    if about_amount:
        headline, measured, sure = said_of_amounts(found, isotope, unit)
        lead = _bars(names, found, runs, f"The median {isotope} particle of each sample", value=amount, agg="median",
                     y_label=f"{amount_label(ctx, isotope)}{dot}", **({} if dot else {"error": "none"}))
        panels = [lead, amounts, share_bars]
    else:
        headline, measured, sure = said_of_shares(found, isotope)
        panels = [share_bars, amounts, with_it]
    said = f"**{headline}: {measured}.** {sure}" if found.apart else f"**{headline}.** {measured}."
    if found.apart and not about_amount:
        said += _companion_sentence(table, isotope, found.names, items)
    return short_page(panels, said, ctx)


def _same_samples(found, other) -> Difference:
    """The second bars of a figure: the order of their own values, with the samples of the conclusion in blue."""
    return Difference(found.names, found.more, found.apart, other.repeated, other.middle)
