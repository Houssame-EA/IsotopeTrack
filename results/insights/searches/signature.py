"""Elements and combinations that tell one sample from the others."""

from __future__ import annotations

import numpy as np
from scipy import stats as _stats

from results.insights.context import AnalysisContext
from results.insights.searches.common import say
from results.insights.searches.comparison import (
    comparison_groups,
    group_rates,
    group_selection,
    sample_hits,
)
from results.insights.searches.replicate_checks import REPLICATE_MARGIN
from results.insights.statistics import benjamini_hochberg, fmt_q
from results.insights.suggestion import Suggestion

SIGNATURE_ABSENCE_RATIO = 0.30
"""How rare a feature must be elsewhere before it counts as a fingerprint.

Present in 40% of one sample and 30% of another is a difference in degree, not
a signature. The lesser sample has to hold well under a third of the leader's
rate before a finding is worded as belonging to one sample.
"""

SIGNATURE_MIN_COMBO_GAP = 0.12
"""Smallest share difference for an element combination to be worth reporting."""


def analyse_signature(ctx: AnalysisContext, progress=None) -> list[Suggestion]:
    """Find what one group of samples contains that another does not.

    This asks a different question from the comparison analysis. Comparison
    asks how *much* of an element a group carries; signature asks whether the
    element is there at all. An element found in a third of one group's
    particles and in none of another's is a fingerprint, however similar the
    concentrations happen to be where both are present.

    Presence rates are averaged over each group's replicates and compared with
    Fisher's exact test between the groups holding the most and least of each
    element; the family of tests is corrected for false discovery. Where
    replicates exist, the gap must also exceed the spread between them. The
    same is then done for whole element combinations, which is what makes a
    card like "Al+Fe+Si+Pb is 18% of S1 and absent from S2" possible.

    Args:
        ctx: The shared analysis context.
        progress: Optional callable receiving status strings.

    Returns:
        Up to two element suggestions and one combination suggestion, or
        nothing with fewer than two groups.
    """
    out: list[Suggestion] = []
    groups = comparison_groups(ctx)
    if len(groups) < 2:
        return out

    say(progress, "Comparing group signatures…")
    tests: list[tuple] = []
    for el, mask in ctx.det_mask.items():
        if not ctx.involves(el):
            continue
        rates, all_hits = [], sample_hits(ctx, mask)
        for group, indices in groups:
            mean_rate, spread, hits, size = group_rates(ctx, all_hits, indices)
            rates.append((mean_rate, hits, size, group, spread))
        rates.sort(key=lambda r: -r[0])
        top, bottom = rates[0], rates[-1]
        gap = top[0] - bottom[0]
        if top[0] < 0.05 or gap < 0.15:
            continue
        if gap <= REPLICATE_MARGIN * max(top[4], bottom[4]):
            continue
        try:
            _odds, p_value = _stats.fisher_exact([
                [top[1], top[2] - top[1]],
                [bottom[1], bottom[2] - bottom[1]],
            ])
        except Exception:
            continue
        tests.append((el, float(p_value), top, bottom))

    if tests:
        significant, adjusted = benjamini_hochberg([t[1] for t in tests])
        kept = [(t, float(adjusted[k])) for k, t in enumerate(tests) if significant[k]]
        kept.sort(key=lambda x: -(x[0][2][0] - x[0][3][0]))

        for (el, _p, top, bottom), q_value in kept[:ctx.cap(2)]:
            absent = bottom[1] == 0
            distinctive = bottom[0] <= top[0] * SIGNATURE_ABSENCE_RATIO
            top_name, bottom_name = top[3].name, bottom[3].name
            out.append(Suggestion(
                title=(f"{el} marks {top_name}" if distinctive
                       else f"{el} is enriched in {top_name}"),
                reasoning=(
                    f"{el} appears in {top[0] * 100:.0f}% of {top_name} particles "
                    + (f"and in none of {bottom_name}." if absent
                       else f"but only {bottom[0] * 100:.1f}% of {bottom_name}.")
                    + f" Fisher {fmt_q(q_value)}."
                ),
                category="signature",
                confidence=min(0.5 + (top[0] - bottom[0]) * 0.5, 0.95),
                explain_key="signature",
                details=[(f"Share in {top_name}", f"{top[0]:.1%}"),
                         (f"Share in {bottom_name}", f"{bottom[0]:.1%}"),
                         ("Spread between replicates", f"{max(top[4], bottom[4]):.1%}"),
                         ("Fisher", fmt_q(q_value))],
                node_type="element_composition_plot",
                config={},
                elements=(el,),
                **group_selection([top[3], bottom[3]]),
            ))

    combo_card = _signature_combination(ctx, groups)
    if combo_card is not None:
        out.append(combo_card)
    return out


def _signature_combination(ctx: AnalysisContext, groups) -> Suggestion | None:
    """Find an element combination that belongs to one group alone.

    Args:
        ctx: The shared analysis context.
        groups: ``(group, sample_indices)`` pairs from :func:`~results.insights.searches.comparison.comparison_groups`.

    Returns:
        A suggestion naming the most distinctive combination, or ``None`` when
        no combination is common in one group and rare in the rest.
    """
    combos, combo_ids = ctx.combinations()
    counts = np.bincount(combo_ids[combo_ids >= 0], minlength=len(combos))

    floor = max(5, int(0.01 * ctx.n))
    best = None
    for combo_id, combo in enumerate(combos):
        if len(combo) < 2 or counts[combo_id] < floor or not ctx.involves(*combo):
            continue
        shares, all_hits = [], sample_hits(ctx, combo_ids == combo_id)
        for group, indices in groups:
            mean_rate, spread, _hits, _size = group_rates(ctx, all_hits, indices)
            shares.append((mean_rate, group, spread))
        shares.sort(key=lambda s: -s[0])
        top, bottom = shares[0], shares[-1]
        if top[0] < 0.05:
            continue
        gap = top[0] - bottom[0]
        if gap < SIGNATURE_MIN_COMBO_GAP:
            continue
        if bottom[0] > top[0] * SIGNATURE_ABSENCE_RATIO:
            continue
        if gap <= REPLICATE_MARGIN * max(top[2], bottom[2]):
            continue
        if best is None or gap > best[0]:
            best = (gap, combo, top, bottom)

    if best is None:
        return None

    gap, combo, top, bottom = best
    absent = bottom[0] == 0
    shown = " + ".join(combo[:5])
    top_name, bottom_name = top[1].name, bottom[1].name
    return Suggestion(
        title=f"{top_name} signature: {shown}",
        reasoning=(
            f"Particles carrying {shown} make up {top[0] * 100:.0f}% of "
            f"{top_name} "
            + (f"and are absent from {bottom_name}."
               if absent else
               f"against {bottom[0] * 100:.1f}% of {bottom_name}.")
        ),
        category="signature",
        confidence=min(0.5 + gap * 0.5, 0.92),
        explain_key="signature",
        details=[("Combination", shown), (f"Share in {top_name}", f"{top[0]:.1%}"),
                 (f"Share in {bottom_name}", f"{bottom[0]:.1%}")],
        node_type="pie_chart_plot",
        config={},
        elements=tuple(combo[:5]),
        **group_selection([top[1], bottom[1]]),
    )
