"""Elements whose amounts go up and down together."""

from __future__ import annotations

from results.insights.context import AnalysisContext
from results.insights.isotope_names import same_element, symbol_of
from results.insights.searches.common import say
from results.insights.searches.interference import interference_pair
from results.insights.statistics import (
    benjamini_hochberg,
    correlate_pair,
    fmt_q,
    proportionality,
)
from results.insights.suggestion import Suggestion

MIN_ABS_CORRELATION = 0.50
"""Effect-size floor, applied on top of significance, for a correlation card."""

MAX_CORRELATION_CARDS = 4
"""Most correlation pairs to surface from one scan."""


def correlated_pairs(ctx, elements) -> list[tuple[str, str, dict]]:
    """Correlate every pair of *elements*, reusing results already computed.

    The correlation and network detectors both need every pairwise
    correlation; caching them on the context means the work is done once.

    Args:
        ctx: Analysis context.
        elements: Element labels, in the order pairs should be listed.

    Returns:
        ``(a, b, stats)`` for every pair with enough co-detections, in the
        order the elements were given.
    """
    cache = ctx.cache.setdefault("pair_stats", {})
    out = []
    for i in range(len(elements)):
        for j in range(i + 1, len(elements)):
            a, b = elements[i], elements[j]
            key = (a, b)
            if key not in cache:
                cache[key] = correlate_pair(ctx.matrix[a], ctx.matrix[b])
            if cache[key] is not None:
                out.append((a, b, cache[key]))
    return out


def _focus_correlation_card(ctx, pairs, significant, adjusted) -> Suggestion:
    """One card listing the focused element's correlation with every element tested."""
    rows = []
    for k, (a, b, res) in enumerate(pairs):
        other = b if symbol_of(a) == ctx.focus else a
        rows.append((abs(res["spearman"]), other, res["spearman"], res["overlap"],
                     bool(significant[k]), float(adjusted[k])))
    rows.sort(key=lambda r: -r[0])
    strong = [r for r in rows if r[4] and r[0] >= MIN_ABS_CORRELATION]
    focus_label = next((a if symbol_of(a) == ctx.focus else b for a, b, _r in pairs), ctx.focus)
    listed = ", ".join(f"{r[1]} (ρ = {r[2]:+.2f})" for r in strong[:6]) or "none"
    return Suggestion(
        title=f"{ctx.focus} against every element",
        reasoning=(
            f"{ctx.focus} was correlated with {len(rows)} element"
            f"{'s' if len(rows) != 1 else ''} in the particles carrying both. "
            f"Clear links after correcting {len(rows)} tests: {listed}."
        ),
        category="correlation",
        confidence=0.7 if strong else 0.35,
        explain_key="correlation",
        details=[(r[1], f"ρ = {r[2]:+.2f}, {r[3]:,} particles, "
                        + (fmt_q(r[5]) if r[4] else "not significant")) for r in rows[:16]],
        node_type="correlation_matrix",
        config={"elements": [focus_label] + sorted(r[1] for r in rows[:11])},
        elements=(focus_label,) + tuple(sorted(r[1] for r in strong[:5])),
    )


def analyse_correlation(ctx: AnalysisContext, progress=None) -> list[Suggestion]:
    """Find element pairs that vary together.

    Every pair of different, sufficiently detected elements is tested, then the
    whole
    family is put through a false discovery rate correction. Running hundreds
    of tests guarantees some will clear a fixed threshold by chance, so a pair
    has to survive correction *and* clear an effect-size floor before it earns
    a card.

    Args:
        ctx: The shared analysis context.
        progress: Optional callable receiving status strings.

    Returns:
        Up to :data:`MAX_CORRELATION_CARDS` pair suggestions, plus a full
        correlation matrix suggestion when there are enough elements to make
        one worth looking at.
    """
    out: list[Suggestion] = []
    els = ctx.frequent_elements()
    if len(els) < 2:
        return out

    say(progress, "Correlating element pairs…")
    pairs = [(a, b, res) for a, b, res in correlated_pairs(ctx, els)
             if not same_element(a, b) and not interference_pair(ctx, a, b)
             and ctx.involves(a, b)]

    if pairs:
        say(progress, f"Correcting {len(pairs)} pairwise tests…")
        significant, adjusted = benjamini_hochberg([p[2]["pearson_p"] for p in pairs])

        kept = [
            (ea, eb, res, float(adjusted[k]))
            for k, (ea, eb, res) in enumerate(pairs)
            if significant[k] and abs(res["spearman"]) >= MIN_ABS_CORRELATION
        ]
        kept.sort(key=lambda t: -abs(t[2]["spearman"]))

        if ctx.focus:
            out.append(_focus_correlation_card(ctx, pairs, significant, adjusted))
        for ea, eb, res, q_value in kept[:ctx.cap(MAX_CORRELATION_CARDS)]:
            rho = res["spearman"]
            direction = "positive" if rho > 0 else "negative"
            strength = "Strong" if abs(rho) >= 0.80 else "Moderate"
            rho_p = proportionality(ctx.matrix[ea], ctx.matrix[eb]) if rho > 0 else None
            note, penalty = "", 0.0
            if rho_p is not None and rho_p >= 0.75:
                note = (f" Their ratio is nearly constant (proportionality ρp = {rho_p:.2f}), "
                        "consistent with one phase.")
            elif rho_p is not None and rho_p < 0.4:
                note = (f" They are not proportional (ρp = {rho_p:.2f}): the ratio shifts "
                        "with particle size, so the link may be shared size rather than a "
                        "fixed composition.")
                penalty = 0.10
            out.append(Suggestion(
                title=f"{ea} vs {eb}",
                reasoning=(
                    f"{strength} {direction} rank correlation "
                    f"(ρ = {rho:+.2f}, log Pearson r = {res['pearson']:+.2f}). "
                    f"{res['overlap']:,} of {ctx.n:,} particles carry both. "
                    f"{fmt_q(q_value)} after correcting {len(pairs)} tests.{note}"
                ),
                category="correlation",
                confidence=max(min(abs(rho), 1.0) - penalty, 0.05),
                explain_key="correlation",
                details=[("Rank correlation (ρ)", f"{rho:+.2f}"),
                         ("Pearson on log values (r)", f"{res['pearson']:+.2f}"),
                         ("Proportionality (ρp)", "n/a" if rho_p is None else f"{rho_p:.2f}"),
                         ("Particles with both", f"{res['overlap']:,} of {ctx.n:,}"),
                         ("Pairs tested", str(len(pairs))), ("False discovery", fmt_q(q_value))],
                node_type="correlation_plot",
                config={"x_element": ea, "y_element": eb},
                elements=(ea, eb),
            ))

    if len(els) >= 4 and not ctx.focus:
        out.append(Suggestion(
            title=f"Full matrix: {len(els)} elements",
            reasoning=(
                "Every pairwise correlation in one heatmap. Blocks of "
                "correlated elements point to a shared source."
            ),
            category="correlation",
            confidence=0.68,
            explain_key="correlation",
            details=[("Elements", ", ".join(els))],
            node_type="correlation_matrix",
            config={},
        ))
    return out
