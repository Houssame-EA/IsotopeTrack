"""Isotope ratios that change at high signals, because the detector stops counting all ions."""

from __future__ import annotations

from results.insights.figures.isotope_ratios import saturated
from results.insights.searches.common import say
from results.insights.searches.isotope_values import (
    isotope_pairs,
    ratio_config,
    signal_range,
)
from results.insights.suggestion import Suggestion

REPORTED = 0.05
"""Relative change of a ratio at high signals that is reported. Smaller ones are only left out of the figures."""


def _limits(ctx):
    """The isotopes that are under-counted, from every ratio in which the larger isotope falls behind.

    Returns:
        tuple[dict, dict]: ``{isotope: (counts, change, isotope on top, isotope below)}`` and ``{isotope: counts}``, the
        lowest signal at which the ratio was looked at. An isotope with several ratios has its lowest limit.
    """
    found, lowest = {}, {}
    for _symbol, num, den in isotope_pairs(ctx):
        mine = signal_range(ctx, num, den)
        if mine is None or mine.high is None or abs(mine.change) < REPORTED:
            continue
        if mine.major not in found or mine.high < found[mine.major][0]:
            found[mine.major], lowest[mine.major] = (mine.high, mine.change, num, den), mine.low
    return found, lowest


def analyse_isotope_saturation(ctx, progress=None) -> list:
    """Say which isotopes the detector under-counts in the largest particles, in one card.

    Saturation belongs to the instrument, so this runs once over the whole scope.

    Args:
        ctx: Analysis context over every sample in scope.
        progress: Optional callable receiving status strings.

    Returns:
        One card, or nothing when no ratio changes at high signals.
    """
    say(progress, "Checking isotope ratios for saturation…")
    limits, lowest = _limits(ctx)
    said = saturated(limits)
    if said is None:
        return []
    worst = max(limits, key=lambda isotope: abs(limits[isotope][1]))
    _upper, _change, num, den = limits[worst]
    return [Suggestion(
        title=said.headline, reasoning=said.measured, category="isotope", confidence=0.85, explain_key="isotope_saturation",
        details=[(isotope, f"above {upper:,.0f} counts, {top} / {below} {change:+.1%}")
                 for isotope, (upper, change, top, below) in limits.items()],
        node_type="isotopic_ratio_plot", config=ratio_config(num, den, worst), elements=(num, den),
        facts={"saturated": limits, "lowest": lowest})]
