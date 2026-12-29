"""Short figure about an isotope ratio that is another one in the particles with more of a different element.

It is only looked for in elements whose isotopes really differ from one material to another (:data:`VARIES`). For all
others the ratio is the same everywhere, and a change with another element comes from the measurement.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np

from results.figure_builder.core.estimates import estimate
from results.insights.figures.context import FigureContext, expression_of
from results.insights.figures.pairs import (
    Said,
    _start,
    _text,
    _unit_text,
    _where,
    number,
)
from results.insights.figures.populations import RIGHT
from results.insights.figures.short import BLUE, GREY, PLAIN, short_page
from results.insights.figures.view import View

VARIES = frozenset({"Pb"})
"""Elements whose isotope ratio differs enough from one material to another to be seen in single particles."""

FEWEST_IN_GROUP = 50
"""Particles with and without more of the third element that are needed."""

FEWEST_IN_SAMPLE = 10
"""The same for one sample, before it is compared on its own."""

CLEAR_ERRORS = 4.0
"""How many times its standard error a difference must be. Many elements are tried, so 2 would not be enough."""

SMALLEST = 0.01
"""Smallest difference of the ratio that is reported, 1 %."""

SIZE_CLASSES = 5
"""Classes of the signal of both isotopes in which both groups are compared again, so that particle size cannot be the reason."""

MOST_SAMPLES = 8
"""Samples that the second panel shows; those with the most particles when there are more."""


@dataclass(frozen=True)
class Shift(Said):
    """A ratio that changes with a third element.

    Attributes:
        cut (float): The particles with more than this amount are compared with all others.
        errors (float): The difference divided by its standard error.
    """

    cut: float = 0.0
    errors: float = 0.0


def _in_window(view: View, num, den, window):
    """The particles whose ratio can be trusted: both isotopes found, and the larger one neither weak nor saturated."""
    a, b = view.amount_in_counts(num), view.amount_in_counts(den)
    use = (a > 0) & (b > 0)
    if window:
        signal = view.amount_in_counts(window[0])
        use &= signal >= window[1]
        if len(window) > 2 and window[2] is not None:
            use &= signal < window[2]
    return a, b, use


def _window_rule(num, den, window) -> str:
    """The same particles as a filter of the Figure Builder."""
    rule = f"counts:{num} > 0 and counts:{den} > 0"
    if window:
        rule += f" and counts:{window[0]} >= {window[1]:.6g}"
        if len(window) > 2 and window[2] is not None:
            rule += f" and counts:{window[0]} < {window[2]:.6g}"
    return rule


def _difference(a, b, more, less, classes):
    """The relative difference of a ratio between two groups, compared inside each class and then averaged.

    Returns:
        tuple: The difference and its standard error, or None when no class has enough particles.
    """
    found, weights = [], []
    for mine in classes:
        one, other = (estimate(a[mine & group] / b[mine & group], b[mine & group]) for group in (more, less))
        if one is None or other is None or not one.se > 0 or not other.se > 0:
            continue
        error = np.hypot(one.se / one.value, other.se / other.value)
        found.append(np.log(one.value / other.value))
        weights.append(error ** -2)
    if not found:
        return None
    return float(np.average(found, weights=weights)), float(np.sum(weights) ** -0.5)


def ratio_with(view: View, num, den, third, window=None) -> Shift | None:
    """Whether an isotope ratio is another one in the particles with more of a third element.

    The ratio of a group is that of its summed counts. The groups are compared inside each sample, so that a sample
    with another ratio and more of the element is not taken for a change inside the samples, and again for particles
    with about the same signal.

    Args:
        view: The particles.
        num: The isotope on top of the ratio.
        den: The isotope below.
        third: An isotope of another element.
        window: ``(isotope, lowest, highest)`` counts between which the ratio is trusted, see
            :func:`~results.insights.searches.isotope_values.ratio_cut`.

    Returns:
        What was found, or None when the ratio does not clearly change.
    """
    a, b, use = _in_window(view, num, den, window)
    amount = view.amount(third)
    held = use & (amount > 0)
    if held.sum() < FEWEST_IN_GROUP:
        return None
    best = None
    for cut in (0.0, float(np.median(amount[held]))):
        more, less = use & (amount > cut), use & (amount <= cut)
        if min(more.sum(), less.sum()) < FEWEST_IN_GROUP:
            continue
        found = _difference(a, b, more, less, view.samples.values())
        if found and (best is None or abs(found[0] / found[1]) > abs(best[1] / best[2])):
            best = cut, *found, more, less
    if best is None or abs(best[1] / best[2]) < CLEAR_ERRORS or abs(np.expm1(best[1])) < SMALLEST:
        return None
    cut, change, error, more, less = best
    signal = a + b
    edges = np.quantile(signal[use], np.linspace(0, 1, SIZE_CLASSES + 1)[1:-1])
    place = np.searchsorted(edges, signal)
    same_size = _difference(a, b, more, less, [place == one for one in range(SIZE_CLASSES)])
    if same_size is None or same_size[0] / change < 0.5:
        return None
    looked_at, same_way, agree = [], 0, []
    for name, mine in view.samples.items():
        if min((mine & more).sum(), (mine & less).sum()) >= FEWEST_IN_SAMPLE:
            looked_at.append(name)
            alone = _difference(a, b, more, less, [mine])
            along = alone[0] / alone[1] * np.sign(change) if alone else 0
            same_way += along > 0
            if along >= 1:
                agree.append(name)
    if looked_at and same_way < 0.75 * len(looked_at):
        return None
    high, low = (float(a[group].sum() / b[group].sum()) for group in (more, less))
    unit = "" if view.prefix != "mass" else f" {_mass_unit()}"
    amounts = (f"in particles with more than {number(cut)}{unit or ' counts'} of {third}", "with less or none") if cut else (
        f"in particles with {third}", "without it")
    where = _where(agree, looked_at or agree, view)
    return Shift(
        f"{num} / {den} is {'higher' if change > 0 else 'lower'} in particles with "
        f"{f'more {third}' if cut else third}{',' if where else ''}{where}",
        f"It is {high:.3f} {amounts[0]} and {low:.3f} {amounts[1]}, {abs(100 * np.expm1(change)):.1f}% "
        f"{'higher' if change > 0 else 'lower'} (± {196 * error:.1f}%). The change is there at the same {_element(num)} signal too, so particle size is not the "
        f"reason: the {_element(num)} itself is different.", tuple(agree) if len(agree) < len(view.samples) else (), cut=cut, errors=abs(change / error))


def _mass_unit() -> str:
    from utils.unit import units
    return units.unit("mass")


def _element(isotope) -> str:
    return isotope.lstrip("0123456789")


def third_figure(s, ctx: FigureContext) -> dict | None:
    """The amounts of the third element with the ratio on the right axis, and the ratio of both groups in each sample."""
    start = _start(s, ctx, 3)
    if not start:
        return None
    (view, names, unit), (num, den, third) = start, s.elements
    window = (s.facts or {}).get("ratio_cut")
    said = ratio_with(view, num, den, third, window)
    if not said:
        return None
    used, value = _window_rule(num, den, window), expression_of(unit, third)
    more = f"{value} > {said.cut:.6g}"
    words = (f"more {third}", f"less or no {third}") if said.cut else (f"with {third}", f"without {third}")
    groups = [{"name": words[0], "when": more, "color": BLUE}, {"name": words[1], "when": f"not ({more})", "color": GREY}]
    panels = [{"kind": "histogram", "title": f"How much {third} is in the {_element(num)} particles?", "value": value,
               "log_x": True, "bins": 8, "color": GREY, "filter": used, "x_label": f"{third} ({_unit_text(ctx, unit)})",
               "y_label": "Particles", "y2": f"{num} / {den}", "y2_mode": "mean", "y2_label": f"{num} / {den} (± 95%)",
               "y2_color": RIGHT, **PLAIN}]
    dark = "#4b5563"
    if len(names) < 2:
        rules = [{**group, "color": color} for group, color in zip(groups, (BLUE, dark))]
    else:
        a, b, use = _in_window(view, num, den, window)
        big = sorted(names, key=lambda name: -(view.samples[name] & use).sum())[:MOST_SAMPLES]
        rules = [{"name": f"{name}, {'more' if said.cut else 'with'}" if place == 0 else f"{'less' if said.cut else 'without'}",
                  "when": f"sample == {json.dumps(name)} and ({group['when']})", "color": (BLUE, dark)[place]}
                 for name in names if name in big for place, group in enumerate(groups)]
    panels.append({"kind": "estimate", "title": f"With {words[0]}, and with {words[1]}" if said.cut else f"{words[0].capitalize()}, and {words[1]}", "value": f"{num} / {den}",
                   "filter": used, "group_by": "rules", "rules": rules, "show_other": False, "est_median": False,
                   "est_replicates": False, "annotate": False, "show_n": False, "x_label": f"{num} / {den} (± 95%)", **PLAIN})
    return short_page(panels, _text(said), ctx, (1.1, 1.0))
