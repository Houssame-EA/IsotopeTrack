"""Short figures about the ratio of two isotopes of one element: against nature, between samples, two values, saturation.

The ratio of a group of particles is that of its summed counts, so that the large, well-counted particles decide.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from results.figure_builder.core.estimates import estimate
from results.figure_builder.core.isotopes import natural_ratio
from results.insights.figures.context import FigureContext
from results.insights.figures.difference import (
    FEWEST,
    element_of,
    find_difference,
    raised,
)
from results.insights.figures.pairs import (
    Said,
    _by_sample,
    _start,
    _text,
    _where,
    number,
    percent,
)
from results.insights.figures.ratio_window import (
    bias_of,
    corrected,
    in_window,
    ratio_value,
    window_rule,
)
from results.insights.figures.short import (
    BLUE,
    MOST_NAMED,
    PLAIN,
    between,
    listed,
    short_page,
    two_groups,
)
from results.insights.figures.third_element import VARIES
from results.insights.figures.view import View
from results.insights.statistics import detect_bimodality

OFF_NATURE = 0.2
"""Relative distance from the natural ratio that is reported. The mass bias of an instrument is a few percent."""

SEEN = 0.8
"""Share of the particles that should show the rarer isotope; with fewer, only those that read high are counted."""

ANOTHER = 0.02
"""Smallest relative difference of the ratio between samples that is reported."""

CLEAR_ERRORS = 3.0
"""How many times its standard error a difference between samples must be."""

FEWEST_IN_RUN = 10
"""Particles a run needs before its ratio counts."""

TWO_VALUES = 0.01
"""Smallest distance between two values of a ratio, in powers of ten."""

MOST_WRITTEN = 4
"""How many isotopes that saturate are written in the text."""

SAME_EVERYWHERE = ("The isotopes of {} are normally the same everywhere: check for an overlap on one mass, saturation or "
                   "an enriched isotope first.")


@dataclass(frozen=True)
class Two(Said):
    """A ratio with two values.

    Attributes:
        cut (float): The ratio between them.
    """

    cut: float = 0.0


def _exact(value) -> str:
    """An isotope ratio in a sentence, with the digits that matter: ``1.124``, ``0.0643``."""
    return f"{value:.3f}" if value >= 0.1 else f"{value:.3g}"


def _reason(num) -> str:
    """What another ratio of an element can mean."""
    element = element_of(num)
    return f"The {element} itself is different, whatever its amount." if element in VARIES else SAME_EVERYWHERE.format(element)


def against_nature(view: View, num, den, window=None, bias=1.0) -> Said | None:
    """Whether an isotope ratio is far from the natural one, and what the particles say about the reason.

    Args:
        view: The particles.
        num: The isotope on top of the ratio.
        den: The isotope below.
        window: ``(isotope, lowest, highest)`` counts between which the ratio is trusted, see
            :func:`~results.insights.searches.isotope_values.ratio_cut`.
        bias: The factor that corrects the ratio for mass bias.

    Returns:
        What was found, or None when the ratio is near the natural one or not known.
    """
    natural = natural_ratio(num, den)
    a, b, use = in_window(view, num, den, window, bias)
    if not natural or use.sum() < FEWEST:
        return None
    ratio = float(a[use].sum() / b[use].sum())
    off = np.log(ratio / natural)
    if abs(np.expm1(off)) < OFF_NATURE:
        return None
    looked_at = [name for name, mine in view.samples.items() if (mine & use).sum() >= FEWEST]
    clear = [name for name in looked_at
             if np.log(a[view.samples[name] & use].sum() / b[view.samples[name] & use].sum() / natural) / off >= 0.5]
    times = ratio / natural
    headline = (f"{num} / {den} is {f'{number(times)} times' if times >= 1.95 else f'{abs(100 * (times - 1)):.0f}% ' + ('above' if times > 1 else 'below')} "
                f"the natural ratio{_where(clear, looked_at, view)}")
    measured = f"It is {_exact(ratio)}, in nature {_exact(natural)}. "
    major, minor, signal = (num, den, a) if a[use].sum() > b[use].sum() else (den, num, b)
    in_range = signal > 0
    if window and window[0] == major:
        in_range = (signal >= window[1]) & (signal < window[2] if len(window) > 2 and window[2] else True)
    seen = float(use.sum() / max(in_range.sum(), 1))
    edges = np.quantile(signal[use], (1 / 3, 2 / 3))
    small, large = use & (signal <= edges[0]), use & (signal >= edges[1])
    in_small, in_large = (float(a[mine].sum() / b[mine].sum()) for mine in (small, large))
    if seen < SEEN and (times > 1) == (minor == num):
        measured += (f"Only {percent(100 * seen)}% of the {major} particles of this size show {minor}, those in which it reads "
                     "high, so the ratio of the others is missed.")
    elif abs(np.log(in_large / natural)) < 0.6 * abs(np.log(in_small / natural)):
        measured += f"In the largest particles it is nearer to nature ({_exact(in_large)}), in the smallest {_exact(in_small)}."
    else:
        measured += (f"Small and large particles agree ({_exact(in_small)} and {_exact(in_large)}): check for an overlap on "
                     "one of the two masses.")
    return Said(headline, measured, tuple(clear) if len(clear) < len(view.samples) else (), natural)


def between_samples(view: View, num, den, window=None, bias=1.0) -> Said | None:
    """Whether an isotope ratio is another one in some samples.

    Args:
        view: The particles.
        num: The isotope on top of the ratio.
        den: The isotope below.
        window: Where the ratio is trusted, see :func:`against_nature`.
        bias: The factor that corrects the ratio for mass bias.

    Returns:
        What was found. For elements of which the ratio differs in nature (:data:`VARIES`) this also says when all
        samples have the same one; for others there is nothing to say then, and None is returned.
    """
    a, b, use = in_window(view, num, den, window, bias)
    runs, found = {}, {}
    for name, mine in view.samples.items():
        mine = mine & use
        whole = estimate(a[mine] / b[mine], b[mine]) if mine.sum() >= FEWEST else None
        if whole is None:
            continue
        found[name] = whole
        values = [a[run & use].sum() / b[run & use].sum() for run in view.runs[name] if (run & use).sum() >= FEWEST_IN_RUN]
        runs[name] = np.array(values or [whole.value])
    if not found:
        return None
    different = find_difference(runs)
    if different is not None and different.apart:
        rest = [name for name in found if name not in different.names]
        near = min(((one, other) for one in different.names for other in rest),
                   key=lambda pair: abs(np.log(found[pair[0]].value / found[pair[1]].value)))
        one, other = (found[name] for name in near)
        step = abs(one.value - other.value)
        if step >= ANOTHER * other.value and step >= CLEAR_ERRORS * np.hypot(one.se, other.se):
            mine, others = ([found[name].value for name in names] for names in (different.names, rest))
            return Said(f"{num} / {den} is different in {listed(different.names)}",
                        f"It is {between(mine, _exact)}, in {'the other samples' if len(rest) > 1 else rest[0]} "
                        f"{between(others, _exact)}. {_reason(num)}", different.names)
    if element_of(num) not in VARIES:
        return None
    middle = [one.value for one in found.values()]
    values = f"It is {between(middle, _exact)}" + (f" (± {100 * max(one.half / one.value for one in found.values()):.1f}% or less)")
    if len(found) < 2:
        return Said(f"{num} / {den} is {_exact(middle[0])}", f"This is the ratio of {int(use.sum()):,} particles with a "
                    f"strong signal, ± {100 * next(iter(found.values())).half / middle[0]:.1f}%.")
    return Said(f"No sample has a clearly different {num} / {den}", f"{values}.")


def two_values(view: View, num, den, window=None, bias=1.0) -> Two | None:
    """Whether the particles of a sample have two values of an isotope ratio.

    Args:
        view: The particles.
        num: The isotope on top of the ratio.
        den: The isotope below.
        window: Where the ratio is trusted, see :func:`against_nature`.
        bias: The factor that corrects the ratio for mass bias.

    Returns:
        What was found, or None when each sample has one value.
    """
    a, b, use = in_window(view, num, den, window, bias)
    ratio = np.divide(a, b, out=np.zeros(len(a)), where=use)
    looked_at = [name for name, mine in view.samples.items() if (mine & use).sum() >= 5 * FEWEST]
    splits = {name: detect_bimodality(ratio[view.samples[name] & use], TWO_VALUES) for name in looked_at}
    clear = [name for name in looked_at if splits[name] is not None]
    if not clear:
        return None
    best = splits[max(clear, key=lambda name: splits[name]["valley_depth"])]
    cut, (low, high) = float(best["split"]), best["modes"]
    mine = np.logical_or.reduce([view.samples[name] for name in clear]) & use
    share = 100.0 * float((ratio[mine] >= cut).mean())
    return Two(f"{num} / {den} has two values{_where(clear, looked_at, view)}",
               f"{percent(share)}% of the {mine.sum():,} particles are around {_exact(high)}, the others around "
               f"{_exact(low)}. {_reason(num)}", tuple(clear) if len(clear) < len(view.samples) else (),
               only=tuple(clear) if len(clear) < len(view.samples) else (), cut=cut)


def _cloud(num, den, window, natural=None, bias=1.0, **settings) -> dict:
    """The ratio of every particle against the signal of the larger isotope."""
    major = window[0] if window else den
    return {"kind": "scatter", "title": f"{num} / {den} of each particle", "x": f"counts:{major}", "y": ratio_value(num, den, bias),
            "log_x": True, "log_y": True, "marker_size": 7, "alpha": 0.4, "edge_width": 0, "trend": "median",
            "x_label": f"{major} (counts)", "y_label": f"{num} / {den}", "filter": window_rule(num, den, window), "color": BLUE,
            **({"hlines": f"{natural:.6g}"} if natural else {}), **PLAIN, **settings}


def _estimates(num, den, window, names, blue, title, natural=None, bias=1.0) -> dict:
    """The ratio of each sample with its 95 % interval."""
    look = _by_sample(names, blue)
    if len(names) > MOST_NAMED:
        look["group_labels"] = {}
    return {"kind": "estimate", "title": title, "value": ratio_value(num, den, bias), "filter": window_rule(num, den, window),
            "est_median": False, "annotate": False, "x_label": f"{num} / {den} (± 95%)",
            **({"vlines": f"{natural:.6g}"} if natural else {}), **look}


def nature_figure(s, ctx: FigureContext) -> dict | None:
    """The ratio of every particle against its signal, and of each sample, with the natural ratio as a line."""
    start, window = _start(s, ctx, 2), (s.facts or {}).get("ratio_cut")
    bias = bias_of(ctx, *s.elements) if start else 1.0
    said = start and against_nature(start[0], *s.elements, window, bias)
    if not said:
        return None
    (_view, names, _unit), (num, den) = start, s.elements
    panels = [_cloud(num, den, window, said.value, bias, title=f"{num} / {den} of each particle (line: nature)"),
              _estimates(num, den, window, names, said.blue or names, "Each sample (line: nature)", said.value, bias)]
    return short_page(panels, _text(said) + corrected(bias), ctx, (1.2, 1.0))


def samples_figure(s, ctx: FigureContext) -> dict | None:
    """The ratio of each sample with its 95 % interval, and of every particle against its signal."""
    start, window = _start(s, ctx, 2), (s.facts or {}).get("ratio_cut")
    bias = bias_of(ctx, *s.elements) if start else 1.0
    said = start and between_samples(start[0], *s.elements, window, bias)
    if not said:
        return None
    (_view, names, _unit), (num, den) = start, s.elements
    look = {"color": BLUE}
    if said.blue:
        look = two_groups(_only(said.blue), listed(said.blue), "all other samples")
    panels = [_estimates(num, den, window, names, said.blue, f"{num} / {den} of each sample", bias=bias),
              _cloud(num, den, window, bias=bias, **look)]
    return short_page(panels, _text(said) + corrected(bias), ctx)


def _only(names) -> str:
    """The rule for some samples."""
    import json
    return " or ".join(f"sample == {json.dumps(name)}" for name in names)


def values_figure(s, ctx: FigureContext) -> dict | None:
    """The histogram of the ratio, the ratio against the signal, and how many particles of each sample have the higher one."""
    start, window = _start(s, ctx, 2), (s.facts or {}).get("ratio_cut")
    bias = bias_of(ctx, *s.elements) if start else 1.0
    said = start and two_values(start[0], *s.elements, window, bias)
    if not said:
        return None
    (view, names, _unit), (num, den) = start, s.elements
    value, used = ratio_value(num, den, bias), window_rule(num, den, window)
    mine = f"({used}) and ({_only(said.only)})" if said.only else used
    groups = two_groups(f"{value} >= {said.cut:.6g}", "higher ratio", "lower ratio")
    panels = [{"kind": "histogram", "title": f"{num} / {den} of each particle", "value": value, "bins": 45, "alpha": 0.6,
               "x_label": f"{num} / {den}", "y_label": "Particles", "filter": mine, **groups},
              _cloud(num, den, window, bias=bias, title="The ratio and the signal", **{**groups, "filter": mine, "trend": "none"})]
    if len(names) >= 2:
        repeated = max(map(len, view.runs.values())) >= 2
        panels.append({"kind": "bar", "title": "How many have the higher ratio?", "value": f"{value} >= {said.cut:.6g}",
                       "agg": "detect_pct", "filter": used, "error": "none", "bar_rep_dots": repeated,
                       "horizontal": len(names) <= MOST_NAMED, "edge_width": 0,
                       "y_label": "% of these particles" + (" (a dot is one run)" if repeated else ""),
                       **_by_sample(names, said.blue)})
    return short_page(panels, _text(said), ctx)


def saturated(limits) -> Said | None:
    """What is said about the isotopes that the detector under-counts in the largest particles.

    Args:
        limits: ``{isotope: (counts, change, isotope on top, isotope below)}``, see
            :func:`~results.insights.searches.isotope_saturation.analyse_isotope_saturation`.
    """
    if not limits:
        return None
    order = sorted(limits, key=lambda isotope: -abs(limits[isotope][1]))
    parts = [f"{isotope} above {limits[isotope][0]:,.0f} counts ({limits[isotope][2]} / {limits[isotope][3]} changes by "
             f"{100 * abs(limits[isotope][1]):.0f}%)" for isotope in order[:MOST_WRITTEN]]
    more = len(order) - len(parts)
    headline = (f"The largest particles have too much {order[0]} for the detector" if len(order) == 1 else
                f"The largest particles have too much signal for the detector in {len(order)} isotopes")
    return Said(headline, f"{'; '.join(parts)}{f'; and {more} more' if more else ''}. Their real amount is higher. The figures "
                "of isotope ratios leave these particles out.")


def saturation_figure(s, ctx: FigureContext) -> dict | None:
    """A ratio that leaves its flat part at high signals, and how many particles of each isotope are too large."""
    facts, table = s.facts or {}, ctx.table
    limits = {isotope: tuple(found) for isotope, found in (facts.get("saturated") or {}).items()
              if table is not None and {isotope, found[2], found[3]} <= set(table.labels)}
    said = saturated(limits)
    if not said:
        return None
    order = sorted(limits, key=lambda isotope: -abs(limits[isotope][1]))
    worst = order[0]
    limit, _change, num, den = limits[worst]
    lowest = (facts.get("lowest") or {}).get(worst, 0.0)
    clear = {**two_groups(f"counts:{worst} >= {limit:.6g}", "too large", "used"), "legend_loc": "best", "legend_cols": 1}
    bars = {f"100 * (counts:{isotope} >= {limits[isotope][0]:.6g}) / (counts:{isotope} > 0)": isotope for isotope in order[:8]}
    panels = [_cloud(num, den, (worst, lowest), natural_ratio(num, den), title=f"{num} / {den} against the signal (line: nature)",
                     **{**clear, "vlines": f"{limit:.6g}"}),
              {"kind": "bar", "title": "How many particles are too large?", "value": ", ".join(bars),
               "item_labels": {rule: f"{raised(isotope)} above {limits[isotope][0]:,.0f}" for rule, isotope in bars.items()},
               "agg": "mean", "error": "none", "drop_zeros": False, "bar_swap": True, "horizontal": True, "group_by": "none",
               "color": BLUE, "edge_width": 0, "y_label": "% of the particles with this isotope", **PLAIN}]
    return short_page(panels, _text(said), ctx)


