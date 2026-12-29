"""Elements whose amounts go up and down together."""

from __future__ import annotations

from results.insights.context import AnalysisContext
from results.insights.isotope_names import same_element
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
        Up to :data:`MAX_CORRELATION_CARDS` pair suggestions.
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

    return out
