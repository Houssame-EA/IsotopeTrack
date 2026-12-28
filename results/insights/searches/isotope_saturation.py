"""Isotope ratios that change at high signals, because the detector stops counting all ions."""

from __future__ import annotations

import numpy as np

from results.insights.searches.common import figure_spec, say
from results.insights.searches.isotope_values import (
    RATIO_TOP_BINS,
    isotope_pairs,
    ratio_top,
    signal_bottom,
)
from results.insights.suggestion import Suggestion


def saturation_classes(ctx, num: str, den: str) -> list[dict] | None:
    """The signal classes the saturation check compared, as Figure Builder rules.

    Measured on every particle of the scope (see :func:`~results.insights.searches.isotope_values.ratio_top`), so a
    group's card and the whole scope's give the same classes. Classes at or
    above the saturation limit are drawn in red, the others in grey.

    Returns:
        One rule per class, lowest signal first, or ``None`` without
        saturation.
    """
    whole = getattr(ctx, "whole", None) or ctx
    top = ratio_top(whole, num, den)
    bottom = signal_bottom(whole, num, den)
    if top is None or bottom is None:
        return None
    major, lo = bottom
    joint = whole.det_mask[num] & whole.det_mask[den]
    signal = whole.matrix[major][joint & (whole.matrix[major] >= lo)]
    edges = np.quantile(signal, np.linspace(0, 1, RATIO_TOP_BINS + 1))
    rules = []
    for k in range(RATIO_TOP_BINS):
        a, b = float(edges[k]), float(edges[k + 1])
        last = k == RATIO_TOP_BINS - 1
        when = f"{num} > 0 and {den} > 0 and {major} >= {a:.6g}"
        if not last:
            when += f" and {major} < {b:.6g}"
        name = f"≥ {a:.4g}" if last else f"{a:.4g}–{b:.4g}"
        rules.append({"name": name, "when": when,
                      "color": "#dc2626" if a >= top[0] - 1e-9 else "#6b7280"})
    return rules


def _saturation_finding(ctx, symbol: str, num: str, den: str):
    """A card saying the biggest particles exceed the detector's linear range, when found."""
    whole = getattr(ctx, "whole", None) or ctx
    top = ratio_top(whole, num, den)
    bottom = signal_bottom(whole, num, den)
    rules = saturation_classes(ctx, num, den)
    if top is None or bottom is None or not rules:
        return None
    major, lo = bottom
    upper, shift = top
    joint = whole.det_mask[num] & whole.det_mask[den]
    above = int((joint & (whole.matrix[major] >= upper)).sum())
    share = above / max(int(joint.sum()), 1)
    ratio = f"{num} / {den}"
    spec = figure_spec("Counts", kind="estimate", title=f"{num}/{den} by {major} signal",
                       value=ratio, group_by="rules", rules=rules, show_other=False,
                       x_label=f"{num}/{den}")
    return Suggestion(
        title=f"{num}/{den}: the biggest particles exceed the detector's linear range",
        reasoning=(
            f"Above {upper:.4g} counts of {major} the ratio is {shift:+.1%} off ({above:,} "
            f"particles, {share:.1%}): the detector (ADC) under-counts {major} there. Isotope "
            "cards leave these particles out."
        ),
        category="isotope",
        confidence=0.85,
        explain_key="isotope_saturation",
        details=[("Ratio", f"{num}/{den}"), ("Limit", f"{upper:.4g} counts of {major}"),
                 ("Change above it", f"{shift:+.2%}"), ("Particles above it", f"{above:,}"),
                 ("Share of particles", f"{share:.1%}")],
        node_type="figure_builder",
        config=spec,
        elements=(num, den),
        facts={"ratio_cut": (major, lo, upper), "ratio_top_shift": shift,
               "saturation_classes": rules},
    )


def analyse_isotope_saturation(ctx, progress=None) -> list:
    """Say when the biggest particles' isotope ratio saturates, and why they are left out.

    Saturation belongs to the instrument, so this runs once over the whole
    scope, with one card per isotope ratio where :func:`~results.insights.searches.isotope_values.ratio_top` found it.

    Args:
        ctx: Analysis context over every sample in scope.
        progress: Optional callable receiving status strings.

    Returns:
        The saturation cards, each covering every sample in scope.
    """
    pairs = isotope_pairs(ctx)
    if not pairs:
        return []
    say(progress, "Checking isotope ratios for saturation…")
    out = []
    for symbol, num, den in pairs:
        found = _saturation_finding(ctx, symbol, num, den)
        if found is not None:
            found.samples = tuple(ctx.scope.sample_names)
            out.append(found)
    return out
