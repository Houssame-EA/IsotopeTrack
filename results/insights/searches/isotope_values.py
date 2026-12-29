"""The ratio of two isotopes in each particle, and the range of signals in which it can be trusted."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from results.insights.isotope_names import mass_symbol

CONVENTIONAL_RATIOS: dict[str, tuple[tuple[str, str], ...]] = {
    "Pb": (("206Pb", "207Pb"), ("208Pb", "206Pb"), ("206Pb", "204Pb")),
    "Sr": (("87Sr", "86Sr"),),
    "Nd": (("143Nd", "144Nd"),),
    "U": (("235U", "238U"),),
    "Os": (("187Os", "188Os"),),
    "Hf": (("176Hf", "177Hf"),),
    "B": (("11B", "10B"),),
    "Li": (("7Li", "6Li"),),
    "Cu": (("65Cu", "63Cu"),),
    "Zn": (("66Zn", "64Zn"),),
    "Ag": (("107Ag", "109Ag"),),
    "Hg": (("202Hg", "200Hg"),),
}
"""Ratios written the way the literature writes them, used when both isotopes are measured."""

ISOTOPE_MIN_PARTICLES = 20
"""Particles carrying both isotopes before a ratio is worth reporting."""


def isotope_pairs(ctx, max_per_element: int = 3) -> list[tuple[str, str, str]]:
    """List the isotope ratios to examine: two isotopes of the same element.

    A ratio between two different elements is never listed here; that is a
    fixed or molar ratio, not an isotope ratio. Conventional ratios are used
    where both isotopes are measured (²⁰⁶Pb/²⁰⁷Pb, ⁸⁷Sr/⁸⁶Sr…); otherwise each
    isotope is put over the element's most often detected isotope.

    Args:
        ctx: Analysis context.
        max_per_element: Most ratios per element.

    Returns:
        ``(symbol, numerator, denominator)`` triples.
    """
    by_symbol: dict[str, list[str]] = {}
    for label in ctx.elements_by_abundance():
        mass, symbol = mass_symbol(label)
        if mass and ctx.det_counts.get(label, 0) >= ISOTOPE_MIN_PARTICLES:
            by_symbol.setdefault(symbol, []).append(label)
    pairs = []
    for symbol, labels in by_symbol.items():
        if len(labels) < 2:
            continue
        present = set(labels)
        chosen = [(n, d) for n, d in CONVENTIONAL_RATIOS.get(symbol, ())
                  if n in present and d in present]
        if not chosen:
            reference = labels[0]
            ordered = sorted(labels[1:], key=lambda x: mass_symbol(x)[0])
            chosen = [(other, reference) for other in ordered]
        pairs.extend((symbol, n, d) for n, d in chosen[:max_per_element])
    return pairs


SHOWN = 0.95
"""Share of the particles of a signal class that must show the rarer isotope. Below, it is only seen when it reads high,
and the ratio of the particles that have both comes out too high."""

CLASS_STEP = 1.2
"""How many times the signal grows from one class to the next."""

CLASS_PARTICLES = 40
"""Particles a signal class needs; classes with fewer are joined with the next one."""

FLAT_SHARE = 0.2
"""Share of the particles, from the weakest signal up, in which the ratio is taken as right."""

CHANGE = 0.03
"""Smallest relative change of the ratio at high signals that counts as saturation."""

CHANGE_ERRORS = 3.0
"""How many standard errors that change must reach."""


@dataclass(frozen=True)
class SignalRange:
    """Where an isotope ratio can be trusted.

    Attributes:
        major (str): The isotope with more particles, whose counts are looked at.
        low (float): Its lowest counts: above, nearly every particle shows the other isotope too.
        high (float): Its highest counts: above, the detector under-counts it. None without such a limit.
        change (float): By how much the ratio changes above the limit.
    """

    major: str
    low: float
    high: float | None = None
    change: float = 0.0


def signal_range(ctx, num: str, den: str) -> SignalRange | None:
    """Where the ratio of two isotopes neither misses the rarer one nor under-counts the other.

    Above its range a detector under-counts the more abundant isotope (on a ToF whose analog-to-digital converter
    integrates each ion's pulse, the pulses clip at the converter's ceiling), so that the ratio moves away in one
    direction and keeps going. This belongs to the instrument, and is therefore measured over all samples at once.

    Args:
        ctx: Analysis context, of a group or of the whole scope.
        num: Isotope on top of the ratio.
        den: Isotope below.

    Returns:
        The range, or None when fewer than two particles have both.
    """
    whole = getattr(ctx, "whole", None) or ctx
    key = ("signal_range", num, den)
    if key not in whole.cache:
        whole.cache[key] = _signal_range(whole, num, den)
    return whole.cache[key]


def _signal_range(ctx, num: str, den: str) -> SignalRange | None:
    """Work out :func:`signal_range` on one context."""
    if num not in ctx.det_mask or den not in ctx.det_mask:
        return None
    joint = ctx.det_mask[num] & ctx.det_mask[den]
    if int(joint.sum()) < 2:
        return None
    major, minor = (num, den) if ctx.det_counts[num] >= ctx.det_counts[den] else (den, num)
    held = ctx.det_mask[major]
    signal, other = ctx.matrix[major][held], ctx.matrix[minor][held]
    middle = float(np.median(ctx.matrix[major][joint]))
    edges = _class_edges(signal)
    if edges is None:
        return SignalRange(major, middle)
    place = np.searchsorted(edges[1:-1], signal, side="right")
    count = len(edges) - 1
    first = next((k for k in range(count) if (other[place == k] > 0).mean() >= SHOWN
                  and (other[place >= k] > 0).mean() >= SHOWN), None)
    if first is None:
        return SignalRange(major, middle)
    found = _leaves(signal, other, place, first, count)
    low = float(edges[first])
    return SignalRange(major, low) if found is None else SignalRange(major, low, float(edges[found[0]]), (
        found[1] if minor == num else 1 / (1 + found[1]) - 1))


def _class_edges(signal):
    """Edges of classes on a log scale, each with enough particles, or None when there are too few for two classes."""
    order = np.sort(signal)
    if len(order) < 2 * CLASS_PARTICLES:
        return None
    edges = [float(order[0])]
    while True:
        start = int(np.searchsorted(order, edges[-1], side="left"))
        if start + CLASS_PARTICLES >= len(order):
            break
        at = max(edges[-1] * CLASS_STEP, float(order[start + CLASS_PARTICLES]))
        if len(order) - np.searchsorted(order, at, side="left") < CLASS_PARTICLES or at <= edges[-1]:
            break
        edges.append(at)
    return np.array([*edges, np.inf]) if len(edges) > 1 else None


def _leaves(signal, other, place, first, count):
    """The first class from which the ratio stays higher than in the weakest ones, and by how much in all of them.

    Returns:
        tuple: The class and the relative change, or None when the largest particles agree with the others.
    """
    from results.figure_builder.core.estimates import estimate
    both = other > 0
    used = both & (place >= first)

    def ratio(mine):
        return estimate(other[mine] / signal[mine], signal[mine])
    least, flat = max(FLAT_SHARE * used.sum(), 2 * CLASS_PARTICLES), first
    while flat < count and (used & (place <= flat)).sum() < least:
        flat += 1
    reference = ratio(used & (place <= flat)) if flat < count - 1 else None
    if reference is None or not reference.value > 0:
        return None
    start = None
    for k in range(count - 1, flat, -1):
        mine = ratio(used & (place == k))
        if mine is None or mine.value < (1 + CHANGE) * reference.value:
            break
        start = k
    if start is None:
        return None
    above = ratio(used & (place >= start))
    change = above.value / reference.value - 1
    if above.value - reference.value < CHANGE_ERRORS * np.hypot(above.se, reference.se):
        return None
    return start, float(change)


def ratio_cut(ctx, num: str, den: str) -> tuple[str, float, float | None] | None:
    """The signals between which a ratio is measured: ``(isotope, lowest, highest)`` counts, see :func:`signal_range`."""
    found = signal_range(ctx, num, den)
    return found and (found.major, found.low, found.high)


def ratio_facts(ctx, num: str, den: str) -> dict:
    """The facts an isotope finding records about its signal window."""
    return {"ratio_cut": ratio_cut(ctx, num, den)}


def natural_ratio(num: str, den: str) -> float | None:
    """Natural abundance ratio of two isotopes, or ``None`` when unknown."""
    try:
        from results.figure_builder.core.isotopes import natural_ratio
        return natural_ratio(num, den)
    except Exception:
        return None


def ratio_config(num: str, den: str, x_axis: str) -> dict:
    """Isotopic ratio plot settings for one ratio."""
    return {"element1": num, "element2": den, "x_axis_element": x_axis,
            "show_natural_line": natural_ratio(num, den) is not None}
