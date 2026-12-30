"""Short figures about two isotopes in the same particles: rising together, found together, a fixed ratio, a ratio that splits.

Each has a function that says what was found, used for the card and for the figure, and one that makes the panels.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np

from results.insights.figures.context import FigureContext, expression_of, unit_of
from results.insights.figures.difference import FEWEST, find_difference
from results.insights.figures.short import (
    BLUE,
    MOST_NAMED,
    PLAIN,
    WITH_LEGEND,
    between,
    colors_of,
    labels_of,
    listed,
    short_page,
    two_groups,
)
from results.insights.figures.view import View, view_of_table

CLEAR_R = 0.5
"""Correlation from which two isotopes rise together."""

FEWEST_PAIRS = 30
"""Particles with both isotopes that a sample needs before its correlation counts."""

NARROW = 0.2
"""Largest spread of a ratio around its median, in powers of ten, that is nearly one value."""

SEVERAL = (BLUE, "#e8743b", "#1f9e89")
"""Colours of samples that each have a ratio of their own."""

MOST_COLORS = len(SEVERAL)
"""How many of them are told apart by colour."""

ANOTHER_RATIO = 1.3
"""Factor by which the ratio of a sample has to be away from the others to be written in the text."""

SPLIT = 2.0
"""Factor between the ratio with and without a third isotope that makes two kinds of ratio."""

LIFT = 1.5
"""How much more often an isotope is found with the other one than without it, to come with it."""


@dataclass(frozen=True)
class Said:
    """What was found.

    Attributes:
        headline (str): The conclusion, in a few words.
        measured (str): The numbers, one or two sentences.
        blue (tuple[str]): The samples that are different, or that have what the headline says when others do not.
        value (float): A number that the figure draws, such as the ratio.
        only (tuple[str]): The samples that the first panel shows; all of them when empty.
    """

    headline: str
    measured: str
    blue: tuple = ()
    value: float = 0.0
    only: tuple = ()


def number(value) -> str:
    """A ratio in a sentence: ``0.13``, ``2.8``, ``12``, ``1,300``."""
    if value >= 100:
        return f"{float(f'{value:.2g}'):,.0f}"
    return f"{value:.2g}"


def percent(value) -> str:
    """A percentage in a sentence, without its sign."""
    return f"{value:.0f}" if value >= 0.95 or value == 0 else f"{value:.1f}"


def _where(some, looked_at, view) -> str:
    """``in every sample``, ``in A6 and A7``, ``in all samples together`` when no sample shows it alone, or nothing for one sample.

    Args:
        some: The samples that have what was found.
        looked_at: The samples with enough particles.
        view (View): All samples.
    """
    if len(view.samples) < 2:
        return ""
    if not some:
        return " in all samples together"
    if len(some) < len(looked_at) or len(some) <= 3 and len(some) < len(view.samples):
        return f" in {listed(some)}"
    return " in every sample" if len(some) == len(view.samples) else f" in all {len(some)} samples with enough particles"


def _ratios(view: View, a, b, runs=False):
    """The ratios of the particles with both isotopes, for each sample or for each run of each sample."""
    x, y = view.amount(a), view.amount(b)
    both = (x > 0) & (y > 0)

    def of(mine):
        mine = mine & both
        return x[mine] / y[mine]
    if runs:
        return {name: [of(run) for run in found] for name, found in view.runs.items()}
    return {name: of(mine) for name, mine in view.samples.items()}


def rising_together(view: View, a, b) -> Said | None:
    """Whether two isotopes rise and fall together in the particles that have both, in each sample.

    Args:
        view: The particles.
        a: An isotope.
        b: The other one.

    Returns:
        What was found, or None when no sample has a clear correlation.
    """
    x, y = view.amount(a), view.amount(b)
    both, found = (x > 0) & (y > 0), {}
    for name, mine in view.samples.items():
        mine = mine & both
        if mine.sum() >= FEWEST_PAIRS:
            one, other = np.log(x[mine]), np.log(y[mine])
            if np.ptp(one) > 0 and np.ptp(other) > 0:
                found[name] = (float(np.corrcoef(one, other)[0, 1]), int(mine.sum()))
    up = [name for name, (r, _n) in found.items() if r >= CLEAR_R]
    down = [name for name, (r, _n) in found.items() if r <= -CLEAR_R]
    clear, rises = (up, True) if len(up) >= len(down) else (down, False)
    if not clear:
        return None
    count = sum(found[name][1] for name in clear)
    headline = (f"{a} and {b} rise together" if rises else f"{a} falls when {b} rises") + _where(clear, found, view)
    measured = (f"r = {between([found[name][0] for name in clear], lambda r: f'{r:.2f}')} (log scale), "
                f"{count:,} particles have both.")
    runs = {name: np.array([np.median(run) for run in ratios if run.size >= 5])
            for name, ratios in _ratios(view, a, b, True).items() if name in clear}
    different = find_difference({name: values for name, values in runs.items() if values.size})
    only = tuple(clear) if len(clear) < len(view.samples) else ()
    if different is None:
        return Said(headline, measured, only, only=only)
    middle = different.middle
    step = _step(different)
    if different.apart and different.repeated and step >= ANOTHER_RATIO:
        measured += (f" {listed(different.names)} {'have' if len(different.names) > 1 else 'has'} another {a} / {b}: "
                     f"{between([middle[name] for name in different.names], number)}, "
                     f"in the other samples {between(different.others, number)}.")
        return Said(headline, measured, different.names, only=only)
    measured += f" The median {a} / {b} is {between(middle.values(), number)} in these samples."
    return Said(headline, measured, only, only=only)


def _step(different) -> float:
    """How many times the different samples are away from the nearest other one."""
    mine = [different.middle[name] for name in different.names]
    high, low = (min(mine), max(different.others)) if different.more else (min(different.others), max(mine))
    return high / low if low > 0 else np.inf


def found_together(view: View, a, b) -> Said | None:
    """How often an isotope is found in the particles with another one, and in those without it.

    Args:
        view: The particles.
        a: The isotope that splits the particles in two.
        b: The isotope that is looked for in both.

    Returns:
        What was found, or None when it makes no clear difference.
    """
    one, other = view.has(a), view.has(b)

    def share(mine):
        return 100.0 * float(other[mine].mean())
    used = {name: mine for name, mine in view.samples.items() if (mine & one).sum() >= FEWEST and (mine & ~one).any()}
    if not used:
        return None
    with_it = {name: share(mine & one) for name, mine in used.items()}
    without = {name: share(mine & ~one) for name, mine in used.items()}
    more = [name for name in used if with_it[name] >= LIFT * without[name] and with_it[name] >= 5]
    less = [name for name in used if LIFT * with_it[name] <= without[name] and without[name] >= 5]
    clear, comes = (more, True) if len(more) >= len(less) else (less, False)
    if not clear:
        return None
    runs = {name: np.array([share(run & one) for run in view.runs[name] if (run & one).sum() >= 5]) for name in clear}
    different = find_difference({name: values for name, values in runs.items() if values.size})
    apart = different is not None and different.apart and different.repeated and _step(different) >= LIFT
    names = different.names if apart else ()
    usual = [name for name in clear if name not in names]
    headline = (f"{b} comes with {a}" if comes else f"{a} and {b} are rarely in one particle") + _where(clear, used, view)
    measured = (f"{between([with_it[name] for name in usual], percent)}% of the particles with {a} also have {b}, "
                f"without {a} it is {between([without[name] for name in usual], percent)}%.")
    if names:
        measured += (f" {listed(names)} {'are' if len(names) > 1 else 'is'} different: "
                     f"{between([with_it[name] for name in names], percent)}% of the particles with {a}.")
    return Said(headline, measured, names or (tuple(clear) if len(clear) < len(view.samples) else ()))


def _width(values) -> float:
    """How wide a ratio is spread around its median, in powers of ten; a few far particles do not count."""
    logs = np.log10(values)
    return 1.4826 * float(np.median(np.abs(logs - np.median(logs))))


def fixed_ratio(view: View, a, b) -> Said | None:
    """Whether the particles with both isotopes have nearly the same ratio, in each sample.

    Args:
        view: The particles.
        a: The isotope on top of the ratio.
        b: The isotope below.

    Returns:
        What was found, or None when the ratio is spread widely in every sample.
    """
    ratios = {name: values for name, values in _ratios(view, a, b).items() if values.size >= FEWEST_PAIRS}
    narrow = [name for name, values in ratios.items() if _width(values) <= NARROW]
    if not narrow:
        return None
    middle = {name: float(np.median(ratios[name])) for name in narrow}
    everywhere, many = len(narrow) == len(ratios), len(narrow) > 1
    headline = f"{a} / {b} is nearly fixed{_where(narrow, ratios, view)}"
    if many and max(middle.values()) >= ANOTHER_RATIO * min(middle.values()):
        headline = f"{a} / {b} is nearly fixed in each of these samples, but not the same" if everywhere else (
            f"{a} / {b} is nearly fixed{_where(narrow, ratios, view)}, but not the same")
        order = sorted(narrow, key=middle.get)
        said = ([f"{number(middle[name])} in {name}" for name in order] if len(narrow) <= MOST_COLORS else
                [f"from {number(middle[order[0]])} in {order[0]} to {number(middle[order[-1]])} in {order[-1]}"])
        measured = f"The median is {', '.join(said[:-1])}{' and ' if len(said) > 1 else ''}{said[-1]}."
    else:
        mine = np.concatenate([ratios[name] for name in narrow])
        low, high = np.percentile(mine, (25, 75))
        measured = f"Half of the {mine.size:,} particles with both are between {number(low)} and {number(high)}."
    if not everywhere:
        measured += " In the other samples the ratio is spread wider."
    return Said(headline, measured, tuple(narrow) if len(view.samples) > 1 else (),
                float(np.median(list(middle.values()))))


def split_ratio(view: View, a, b, third) -> Said | None:
    """Whether a ratio is another one in the particles that also have a third isotope.

    Args:
        view: The particles.
        a: The isotope on top of the ratio.
        b: The isotope below.
        third: The isotope that splits the particles in two.

    Returns:
        What was found, or None when no sample has two clearly different ratios.
    """
    x, y, extra = view.amount(a), view.amount(b), view.has(third)
    both = (x > 0) & (y > 0)

    def middle(mine):
        return float(np.median(x[mine] / y[mine])) if mine.sum() >= FEWEST else None
    found = {name: (middle(mine & both & extra), middle(mine & both & ~extra)) for name, mine in view.samples.items()}
    found = {name: pair for name, pair in found.items() if None not in pair}
    high = [name for name, (with_it, without) in found.items() if with_it >= SPLIT * without]
    low = [name for name, (with_it, without) in found.items() if without >= SPLIT * with_it]
    clear = high if len(high) >= len(low) else low
    if not clear:
        return None
    mine = np.logical_or.reduce([view.samples[name] for name in clear]) & both
    with_it, without = middle(mine & extra), middle(mine & ~extra)
    times = max(with_it, without) / min(with_it, without)
    return Said(f"{a} / {b} is {'higher' if with_it > without else 'lower'} when the particle also has {third}",
                f"The median is {number(with_it)} with {third} and {number(without)} without it, about {number(times)} "
                f"times{' less' if with_it < without else ' more'}{_where(clear, found, view)}.")


def _text(said: Said) -> str:
    return f"**{said.headline}.** {said.measured}"


def _by_sample(names, blue, **settings) -> dict:
    """What the panels with one bar or box for each sample have in common."""
    return {"group_by": "sample", "group_order": names, "group_colors": colors_of(names, blue),
            "group_labels": labels_of(names, blue), "show_n": False, **settings, **PLAIN}


def _start(s, ctx: FigureContext, count):
    """The view and the names of the samples, or None when the finding is not about *count* measured isotopes."""
    if ctx.table is None or len(s.elements) != count or not set(s.elements) <= set(ctx.table.labels):
        return None
    view = view_of_table(ctx)
    return view, list(view.samples), unit_of(ctx)


def _unit_text(ctx, unit) -> str:
    from utils.unit import units
    return units.unit("mass") if unit == "mass" else "counts"


def rising_figure(s, ctx: FigureContext) -> dict | None:
    """Both isotopes in every particle, and their ratio in each sample."""
    start = _start(s, ctx, 2)
    said = start and rising_together(start[0], *s.elements)
    if not said:
        return None
    (_view, names, unit), (a, b) = start, s.elements
    what = _unit_text(ctx, unit)
    x, y = expression_of(unit, a), expression_of(unit, b)
    cloud = {"kind": "density", "title": f"{a} and {b} in the same particle", "x": x, "y": y, "log_x": True, "log_y": True,
             "filter": " or ".join(f"sample == {json.dumps(name)}" for name in said.only),
             "x_label": f"{a} ({what})", "y_label": f"{b} ({what})", "colormap": "Blues", "cbar_label": "Particles", **PLAIN}
    if len(names) < 2:
        ratio = {"kind": "histogram", "title": f"{a} / {b} of each particle", "value": f"{x} / {y}", "log_x": True,
                 "bins": 40, "color": BLUE, "x_label": f"{a} / {b}", "y_label": "Particles", **PLAIN}
    else:
        ratio = {"kind": "box", "title": f"{a} / {b} in each sample", "value": f"{x} / {y}", "log_y": True,
                 "show_outliers": False, "rep_medians": len(names) <= MOST_NAMED, "y_label": f"{a} / {b}",
                 **_by_sample(names, said.blue)}
    return short_page([cloud, ratio], _text(said), ctx, (1.0, 1.2))


def together_figure(s, ctx: FigureContext) -> dict | None:
    """How often one isotope is found with the other, and without it, in each sample."""
    start = _start(s, ctx, 2)
    said = start and found_together(start[0], *s.elements)
    if not said:
        return None
    (view, names, _unit), (a, b) = start, s.elements
    repeated = max(map(len, view.runs.values())) >= 2
    level = len(names) <= MOST_NAMED
    axis = f"% of these particles with {b}" + (" (a dot is one run)" if repeated else "")
    panels = [{"kind": "bar", "title": title, "value": b, "agg": "detect_pct", "filter": rule, "error": "none",
               "bar_rep_dots": repeated, "horizontal": level, "edge_width": 0, "y_label": axis, "bar_values": not repeated,
               **({"x_min": "0", "x_max": "100"} if level else {"y_min": "0", "y_max": "100"}),
               **_by_sample(names, blue)}
              for title, rule, blue in ((f"Particles with {a}", f"{a} > 0", said.blue or names),
                                        (f"Particles without {a}", f"{a} == 0", ()))]
    return short_page(panels, _text(said), ctx)


def fixed_figure(s, ctx: FigureContext) -> dict | None:
    """Both isotopes in every particle, and how wide the ratio is spread, in the samples where it is nearly fixed."""
    start = _start(s, ctx, 2)
    said = start and fixed_ratio(start[0], *s.elements)
    if not said:
        return None
    (_view, names, unit), (a, b) = start, s.elements
    what = _unit_text(ctx, unit)
    x, y = expression_of(unit, b), expression_of(unit, a)
    rules = [f"sample == {json.dumps(name)}" for name in said.blue]
    look = {"color": BLUE, **PLAIN}
    if rules and len(rules) < len(names):
        look = two_groups(" or ".join(rules), listed(said.blue), "all other samples")
    if 1 < len(rules) <= MOST_COLORS:
        look = {**look, **WITH_LEGEND, "group_by": "rules", "show_other": len(rules) < len(names),
                "rules": [{"name": name, "when": rule, "color": color}
                          for name, rule, color in zip(said.blue, rules, SEVERAL)]}
    cloud = {"kind": "scatter", "title": f"{a} and {b} in the same particle", "x": x, "y": y, "log_x": True, "log_y": True,
             "marker_size": 7, "alpha": 0.45, "edge_width": 0, "x_label": f"{b} ({what})", "y_label": f"{a} ({what})",
             **({"ratio_lines": f"{said.value:.4g}"} if len(rules) < 2 else {}),
             **look, "show_other": False, "filter": " or ".join(rules)}
    spread = {"kind": "histogram", "title": f"{a} / {b} of each particle", "value": f"{y} / {x}", "log_x": True,
              "hist_percent": True, "bins": 45, "alpha": 0.6, "x_label": f"{a} / {b}", "y_label": "% of the particles with both",
              **look}
    return short_page([cloud, spread], _text(said), ctx)


def split_figure(s, ctx: FigureContext) -> dict | None:
    """The ratio with and without the third isotope, in all particles and in each sample."""
    start = _start(s, ctx, 3)
    said = start and split_ratio(start[0], *s.elements)
    if not said:
        return None
    (view, names, unit), (a, b, third) = start, s.elements
    value = f"{expression_of(unit, a)} / {expression_of(unit, b)}"
    panels = [{"kind": "histogram", "title": f"{a} / {b} of each particle", "value": value, "log_x": True, "hist_percent": True,
               "bins": 45, "alpha": 0.6, "x_label": f"{a} / {b}", "y_label": "% of the group",
               **two_groups(f"{third} > 0", f"with {third}", f"without {third}")}]
    if len(names) >= 2:
        ratios = np.concatenate(list(_ratios(view, a, b).values()))
        low, high = np.percentile(ratios, (1, 99))
        panels += [{"kind": "box", "title": f"{title} {third}, in each sample", "value": value, "filter": rule, "log_y": True,
                    "show_outliers": False, "y_label": f"{a} / {b}", "y_min": f"{low:.3g}", "y_max": f"{high:.3g}",
                    **_by_sample(names, blue)}
                   for title, rule, blue in (("With", f"{third} > 0", names), ("Without", f"{third} == 0", ()))]
        panels[1]["group_labels"] = panels[2]["group_labels"] = labels_of(names, ())
    return short_page(panels, _text(said), ctx)

