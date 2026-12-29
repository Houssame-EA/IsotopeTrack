"""Isotope ratios that differ from nature, inside a material or between groups."""

from __future__ import annotations

import warnings

import numpy as np
from scipy import stats as _stats

from results.insights.figures.third_element import VARIES
from results.insights.searches.common import say
from results.insights.searches.comparison import comparison_groups, group_selection
from results.insights.searches.isotope_combinations import (
    combination_findings,
    combination_test,
)
from results.insights.searches.isotope_values import (
    ISOTOPE_MIN_PARTICLES,
    isotope_pairs,
    natural_ratio,
    ratio_config,
    ratio_facts,
    ratio_values,
)
from results.insights.searches.replicate_checks import REPLICATE_MARGIN
from results.insights.statistics import (
    MIN_BIMODALITY_PARTICLES,
    benjamini_hochberg,
    detect_bimodality,
    fmt_q,
)
from results.insights.suggestion import Suggestion

ISOTOPE_ABUNDANCE_GAP = 0.25
"""Relative gap from the natural ratio that earns an abundance card."""

ISOTOPE_GROUP_MIN_GAP = 0.02
"""Smallest relative difference in a ratio between groups worth a card."""

ISOTOPE_REPLICATE_PARTICLES = 10
"""Particles a replicate needs before its ratio counts in a comparison between groups."""

ISOTOPE_MODE_SEPARATION = 0.01
"""Smallest gap between two ratio populations, in log10 units (about 2.3 %)."""


def _reason(symbol) -> str:
    """What a difference in an isotope ratio of an element can mean."""
    if symbol in VARIES:
        return f"The {symbol} itself is different, whatever its amount."
    return (f"The isotopes of {symbol} are normally the same everywhere: check for an overlap on one mass, saturation, or "
            "an enriched isotope first.")


def analyse_isotope_ratios(ctx, progress=None) -> list:
    """Examine every isotope ratio within one material.

    Four questions are asked of each ratio between two isotopes of the same
    element:

    * what the ratio is, and how many particles it rests on;
    * whether it sits far from natural abundance, which points to an
      interference on one mass or a real isotopic difference;
    * whether the particles split into two ratio populations, the mark of two
      sources mixed in one sample;
    * for lead (:data:`~results.insights.figures.third_element.VARIES`), whether the ratio differs between particles
      with other elements. Other elements have nearly one ratio everywhere, so that a difference comes from the
      measurement. A single other element is looked for over all samples, see
      :func:`~results.insights.searches.third_element.analyse_third_element`.

    Args:
        ctx: Analysis context for one replicate group.
        progress: Optional callable receiving status strings.

    Returns:
        Ratio suggestions, at most three per element.
    """
    pairs = isotope_pairs(ctx)
    if not pairs:
        return []
    say(progress, "Examining isotope ratios…")
    out = []
    combo_tests = []
    for symbol, num, den in pairs:
        use, ratios = ratio_values(ctx, num, den)
        n = len(ratios)
        if n < ISOTOPE_MIN_PARTICLES:
            continue
        median = float(np.median(ratios))
        natural = natural_ratio(num, den)
        facts = ratio_facts(ctx, num, den)
        natural_text = f", against {natural:.4g} for natural {symbol}" if natural else ""
        out.append(Suggestion(
            title=f"{num}/{den} isotope ratio",
            reasoning=(
                f"Both are {symbol} isotopes. The median {num}/{den} is {median:.4g} over "
                f"{n:,} particles with a strong signal{natural_text}."
            ),
            category="isotope",
            confidence=0.4,
            explain_key="isotope",
            details=[("Element", symbol), ("Ratio", f"{num}/{den}"), ("Median", f"{median:.4g}"),
                     ("Natural", f"{natural:.4g}" if natural else "unknown"),
                     ("Particles used", f"{n:,}")],
            node_type="isotopic_ratio_plot",
            config=ratio_config(num, den, den),
            elements=(num, den),
            facts=facts,
        ))
        if natural:
            gap = median / natural - 1.0
            if abs(gap) >= ISOTOPE_ABUNDANCE_GAP:
                out.append(Suggestion(
                    title=f"{num}/{den} is {gap:+.0%} off natural {symbol}",
                    reasoning=(
                        f"The median {num}/{den} is {median:.4g} against {natural:.4g} for "
                        f"natural abundance, from {n:,} particles. Mass bias moves this by a "
                        "few percent; a gap this large points to an interference on one mass, "
                        "a detection threshold cutting one isotope, or a real isotopic "
                        "difference."
                    ),
                    category="isotope",
                    confidence=min(0.6 + min(abs(gap), 1.0) * 0.3, 0.9),
                    explain_key="isotope_abundance",
                    details=[("Measured median", f"{median:.4g}"), ("Natural", f"{natural:.4g}"),
                             ("Difference", f"{gap:+.1%}"), ("Particles used", f"{n:,}")],
                    node_type="isotopic_ratio_plot",
                    config=ratio_config(num, den, den),
                    elements=(num, den),
                    facts=facts,
                ))
        split = (detect_bimodality(ratios, ISOTOPE_MODE_SEPARATION)
                 if n >= MIN_BIMODALITY_PARTICLES else None)
        if split is not None:
            low, high = split["modes"]
            out.append(Suggestion(
                title=f"Two {num}/{den} ratio populations",
                reasoning=(
                    f"The {symbol} isotope ratio splits into groups near {low:.4g} and "
                    f"{high:.4g}; the smaller holds {split['minor_share']:.0%} of {n:,} "
                    f"particles. {_reason(symbol)}"
                ),
                category="isotope",
                confidence=min(0.6 + split["valley_depth"] * 0.3, 0.9),
                explain_key="isotope_two",
                details=[("Lower population", f"{low:.4g}"), ("Upper population", f"{high:.4g}"),
                         ("Smaller group", f"{split['minor_share']:.0%}"),
                         ("Particles used", f"{n:,}")],
                node_type="isotopic_ratio_plot",
                config=ratio_config(num, den, den),
                elements=(num, den),
                facts=facts,
            ))
        found = combination_test(ctx, symbol, num, den, use) if symbol in VARIES else None
        if found is not None:
            combo_tests.append(found)
    out.extend(combination_findings(ctx, combo_tests))
    return out


def analyse_isotope_groups(ctx, progress=None) -> list:
    """Compare each isotope ratio between replicate groups.

    Two materials can carry the same amount of an element with different
    isotope signatures, which a concentration comparison cannot see. Each
    replicate's value is the ratio of its summed counts over the particles in
    the ratio's signal window (see :func:`~results.insights.searches.isotope_values.ratio_values`), the same value an
    Estimate chart draws, which large, well-counted particles decide; at
    least :data:`ISOTOPE_REPLICATE_PARTICLES` particles are needed. With every
    group replicated the groups are compared with a one-way ANOVA on the log
    replicate values, otherwise with a Kruskal-Wallis test on the particles'
    log ratios. A difference must be at least :data:`ISOTOPE_GROUP_MIN_GAP`
    relative, and more than :data:`~results.insights.searches.replicate_checks.REPLICATE_MARGIN` times the standard
    deviation of one replicate within its group, pooled over the groups.
    The card is titled by the highest and lowest group and covers every
    group compared, so its figure shows the whole series.

    Args:
        ctx: Analysis context over every sample in scope.
        progress: Optional callable receiving status strings.

    Returns:
        Up to three suggestions, or nothing with fewer than two groups.
    """
    groups = comparison_groups(ctx)
    pairs = isotope_pairs(ctx)
    if len(groups) < 2 or not pairs:
        return []
    say(progress, "Comparing isotope ratios between groups…")
    tests = []
    for symbol, num, den in pairs:
        use, _ratios = ratio_values(ctx, num, den)
        a, b = ctx.matrix[num], ctx.matrix[den]
        summaries = []
        for group, indices in groups:
            values, pooled = [], []
            for i in indices:
                sel = use & (ctx.sample_idx == i)
                if int(sel.sum()) >= ISOTOPE_REPLICATE_PARTICLES:
                    values.append(float(np.log10(a[sel].sum() / b[sel].sum())))
                    pooled.append(np.log10(a[sel] / b[sel]))
            if pooled:
                rows = use & np.isin(ctx.sample_idx, list(indices))
                whole = float(np.log10(a[rows].sum() / b[rows].sum()))
                summaries.append((group, values, np.concatenate(pooled), whole))
        if len(summaries) < 2:
            continue
        replicated = all(len(v) >= 2 for _g, v, _p, _w in summaries)
        try:
            if replicated:
                p = float(_stats.f_oneway(*[v for _g, v, _p, _w in summaries])[1])
                method = "ANOVA on replicate values"
            else:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", RuntimeWarning)
                    p = float(_stats.kruskal(*[pl for _g, _v, pl, _w in summaries])[1])
                method = "Kruskal-Wallis on particles"
        except Exception:
            continue
        if not np.isfinite(p):
            continue
        centres = sorted(((float(np.mean(v)) if len(v) >= 2 else w, g)
                          for g, v, _p, w in summaries), key=lambda c: c[0])
        (lo_c, lo_g), (hi_c, hi_g) = centres[0], centres[-1]
        deviations = [x - float(np.mean(v)) for _g, v, _p, _w in summaries if len(v) >= 2 for x in v]
        dof = sum(len(v) - 1 for _g, v, _p, _w in summaries if len(v) >= 2)
        spread = float(np.sqrt(np.sum(np.square(deviations)) / dof)) if dof > 0 else 0.0
        tests.append((symbol, num, den, p, hi_c - lo_c, spread,
                      hi_g, lo_g, 10 ** hi_c, 10 ** lo_c, method,
                      [g for g, _v, _p, _w in summaries]))
    if not tests:
        return []
    significant, adjusted = benjamini_hochberg([t[3] for t in tests])
    kept = [(t, float(adjusted[k])) for k, t in enumerate(tests)
            if significant[k] and 10 ** t[4] - 1 >= ISOTOPE_GROUP_MIN_GAP
            and t[4] > REPLICATE_MARGIN * t[5]]
    kept.sort(key=lambda x: -x[0][4])
    out = []
    for t, q in kept[:ctx.cap(3)]:
        symbol, num, den, _p, gap, spread, hi_g, lo_g, hi_v, lo_v, method, compared = t
        rep = (f", more than twice the {10 ** spread - 1:.1%} scatter of one replicate"
               if spread > 0 else "")
        out.append(Suggestion(
            title=f"{num}/{den}: {hi_g.name} vs {lo_g.name}",
            reasoning=(
                f"The {num}/{den} of the summed counts is {hi_v:.4g} in {hi_g.name} and "
                f"{lo_v:.4g} in {lo_g.name}, {10 ** gap - 1:.1%} apart{rep}. "
                f"{_reason(symbol)} {method}, {fmt_q(q)}."
            ),
            category="isotope",
            confidence=min(0.6 + (10 ** gap - 1) * 3.0, 0.93),
            explain_key="isotope_groups",
            details=[(f"Ratio in {hi_g.name}", f"{hi_v:.4g}"),
                     (f"Ratio in {lo_g.name}", f"{lo_v:.4g}"),
                     ("Difference", f"{10 ** gap - 1:.2%}"),
                     ("Scatter of one replicate", f"{10 ** spread - 1:.2%}" if spread else "no replicates"),
                     ("Test", method), ("False discovery", fmt_q(q))],
            node_type="isotopic_ratio_plot",
            config=ratio_config(num, den, den),
            elements=(num, den),
            facts=ratio_facts(ctx, num, den),
            **group_selection(compared),
        ))
    return out
