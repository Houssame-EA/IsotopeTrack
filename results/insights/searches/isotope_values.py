"""The ratio of two isotopes in each particle, and the range of signals in which it can be trusted."""

from __future__ import annotations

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


RATIO_TOP_BINS = 8
"""Signal classes, of equal size, the saturation check splits the well-counted particles into."""

RATIO_TOP_MIN_PARTICLES = 40
"""Particles each signal class needs before the saturation check runs."""

RATIO_TOP_MAX_BINS = 3
"""Most signal classes, from the top, the saturation check may leave out."""

RATIO_TOP_MIN_SHIFT = 0.005
"""Smallest relative change in the ratio of the biggest particles that counts as saturation."""

RATIO_TOP_Z = 3.0
"""How many standard errors that change must reach."""


def signal_bottom(ctx, num: str, den: str) -> tuple[str, float] | None:
    """The more abundant isotope and the median of its counts where both are detected."""
    joint = ctx.det_mask[num] & ctx.det_mask[den]
    if int(joint.sum()) < 2:
        return None
    major = num if ctx.det_counts[num] >= ctx.det_counts[den] else den
    return major, float(np.median(ctx.matrix[major][joint]))


def ratio_top(ctx, num: str, den: str) -> tuple[float, float] | None:
    """The signal above which the biggest particles' isotope ratio falls away.

    Above its linear range a detector under-counts the more abundant isotope
    (on a ToF whose analog-to-digital converter integrates each ion's pulse,
    the summed pulses of one mass clip at the converter's ceiling), so the
    biggest particles read a ratio that is off in one direction. This is a property of the instrument, so it is
    measured on every particle of the scope at once (``ctx.whole``), not on
    one group's few. The particles above the lower signal cut (see
    :func:`ratio_cut`) are split into :data:`RATIO_TOP_BINS` classes of the
    more abundant isotope's counts. Going down from the top, a class is
    left out while its ratio of summed counts differs from that of the
    lower half by at least :data:`RATIO_TOP_MIN_SHIFT` and
    :data:`RATIO_TOP_Z` standard errors, always in the same direction, and
    at most :data:`RATIO_TOP_MAX_BINS` classes are left out.

    Args:
        ctx: Analysis context, of a group or of the whole scope.
        num: Numerator isotope.
        den: Denominator isotope.

    Returns:
        ``(upper, shift)``: the counts of the more abundant isotope from
        which particles are left out, and the relative change of the ratio
        above it; ``None`` when the biggest particles agree, or there are too
        few particles to tell.
    """
    whole = getattr(ctx, "whole", None) or ctx
    key = ("ratio_top", num, den)
    if key in whole.cache:
        return whole.cache[key]
    whole.cache[key] = found = _ratio_top(whole, num, den)
    return found


def _ratio_top(ctx, num: str, den: str) -> tuple[float, float] | None:
    """Work out :func:`ratio_top` on one context."""
    if num not in ctx.det_mask or den not in ctx.det_mask:
        return None
    bottom = signal_bottom(ctx, num, den)
    if bottom is None:
        return None
    major, lo = bottom
    joint = ctx.det_mask[num] & ctx.det_mask[den]
    use = joint & (ctx.matrix[major] >= lo)
    if int(use.sum()) < RATIO_TOP_BINS * RATIO_TOP_MIN_PARTICLES:
        return None
    from results.figure_builder.core.estimates import estimate
    signal = ctx.matrix[major][use]
    a, b = ctx.matrix[num][use], ctx.matrix[den][use]
    edges = np.quantile(signal, np.linspace(0, 1, RATIO_TOP_BINS + 1))
    bins = np.clip(np.searchsorted(edges[1:-1], signal, side="right"), 0, RATIO_TOP_BINS - 1)
    lower = bins < RATIO_TOP_BINS // 2
    ref = estimate(a[lower] / b[lower], b[lower])
    if ref is None or not ref.value > 0:
        return None
    upper, shift, sign = None, 0.0, 0.0
    for k in range(RATIO_TOP_BINS - 1, RATIO_TOP_BINS - 1 - RATIO_TOP_MAX_BINS, -1):
        sel = bins == k
        est = estimate(a[sel] / b[sel], b[sel])
        if est is None:
            break
        rel = est.value / ref.value - 1
        se = float(np.hypot(est.se, ref.se))
        z = (est.value - ref.value) / se if se > 0 else 0.0
        if abs(rel) < RATIO_TOP_MIN_SHIFT or abs(z) < RATIO_TOP_Z or (sign and np.sign(rel) != sign):
            break
        sign = np.sign(rel)
        upper = float(edges[k])
        top = signal >= upper
        whole_top = estimate(a[top] / b[top], b[top])
        shift = whole_top.value / ref.value - 1 if whole_top is not None else rel
    return (upper, float(shift)) if upper is not None else None


def ratio_cut(ctx, num: str, den: str) -> tuple[str, float, float | None] | None:
    """The signal window an isotope ratio is measured in.

    Args:
        ctx: Analysis context.
        num: Numerator isotope.
        den: Denominator isotope.

    Returns:
        ``(major, cut, upper)``: the more abundant isotope, the median of its
        counts in particles carrying both isotopes, and the counts from which
        the biggest particles are left out because their ratio saturates
        (see :func:`ratio_top`), or ``None`` for no upper limit. ``None``
        when fewer than two particles carry both.
    """
    bottom = signal_bottom(ctx, num, den)
    if bottom is None:
        return None
    major, cut = bottom
    top = ratio_top(ctx, num, den)
    upper = top[0] if top is not None and top[0] > cut else None
    return major, cut, upper


def ratio_facts(ctx, num: str, den: str) -> dict:
    """The facts an isotope finding records about its signal window."""
    facts = {"ratio_cut": ratio_cut(ctx, num, den)}
    top = ratio_top(ctx, num, den)
    if top is not None and facts["ratio_cut"] and facts["ratio_cut"][2] is not None:
        facts["ratio_top_shift"] = top[1]
    return facts


def ratio_values(ctx, num: str, den: str) -> tuple[np.ndarray, np.ndarray]:
    """Return the particles usable for a ratio, and the ratio in each.

    Only particles carrying both isotopes count, and of those only the ones in
    the upper half of the more abundant isotope's signal. Near the detection
    limit the minor isotope is only seen when it happens to read high, which
    would bias the ratio upward. When the biggest particles' ratio saturates
    (see :func:`ratio_top`), they are left out as well.

    Args:
        ctx: Analysis context.
        num: Numerator isotope.
        den: Denominator isotope.

    Returns:
        ``(mask, ratios)``: a boolean mask over the context's particles, and
        the ratio for the particles it selects.
    """
    joint = ctx.det_mask[num] & ctx.det_mask[den]
    found = ratio_cut(ctx, num, den)
    if found is None:
        return joint, np.zeros(0)
    major, cut, upper = found
    use = joint & (ctx.matrix[major] >= cut)
    if upper is not None:
        use &= ctx.matrix[major] < upper
    return use, ctx.matrix[num][use] / ctx.matrix[den][use]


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
