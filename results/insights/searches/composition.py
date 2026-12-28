"""What the particles are made of: the usual combinations, three elements together, one or several elements."""

from __future__ import annotations

import numpy as np

from results.insights.context import AnalysisContext
from results.insights.isotope_names import mass_symbol, symbol_of
from results.insights.searches.common import n_elements, say
from results.insights.suggestion import Suggestion


def analyse_composition(ctx: AnalysisContext, progress=None) -> list[Suggestion]:
    """Summarise which element combinations particles actually contain.

    Args:
        ctx: The shared analysis context.
        progress: Optional callable receiving status strings.

    Returns:
        A bar chart and a pie chart suggestion, both left unscoped because the
        point of each is the spread across every element.
    """
    out: list[Suggestion] = []
    say(progress, "Counting element combinations…")

    found, which = ctx.combinations()
    combos = dict(zip(found, np.bincount(which[which >= 0]).tolist()))
    if not combos:
        return out
    if ctx.focus:
        return _focus_composition(ctx, combos)

    top_combo, top_count = max(combos.items(), key=lambda x: x[1])
    confidence = min(top_count / ctx.n + 0.3, 0.88)

    out.append(Suggestion(
        title="Element composition",
        reasoning=(
            f"Most common combination is {' + '.join(top_combo[:4])}, in "
            f"{top_count:,} of {ctx.n:,} particles ({top_count / ctx.n * 100:.0f}%)."
        ),
        category="composition",
        confidence=confidence,
        explain_key="composition",
        details=[("Most common combination", " + ".join(top_combo[:6])),
                 ("Its particles", f"{top_count:,} of {ctx.n:,}"),
                 ("Distinct combinations", f"{len(combos):,}")],
        node_type="element_bar_chart_plot",
        config={},
    ))
    out.append(Suggestion(
        title="Particle type breakdown",
        reasoning=(
            f"{len(combos):,} distinct element combinations were measured. "
            "A pie chart shows which particle types dominate."
        ),
        category="composition",
        confidence=confidence * 0.80,
        explain_key="composition",
        details=[("Distinct combinations", f"{len(combos):,}")],
        node_type="pie_chart_plot",
        config={},
    ))
    return out


def _focus_composition(ctx: AnalysisContext, combos: dict) -> list[Suggestion]:
    """What the focused element comes with: its particles' element combinations."""
    mine = {c: n for c, n in combos.items() if any(symbol_of(el) == ctx.focus for el in c)}
    total = sum(mine.values())
    if not total:
        return []
    ranked = sorted(mine.items(), key=lambda x: -x[1])
    label = next(el for el in ranked[0][0] if symbol_of(el) == ctx.focus)
    alone = sum(n for c, n in mine.items() if len(c) == 1)
    partners: dict[str, int] = {}
    for c, n in mine.items():
        for el in c:
            if symbol_of(el) != ctx.focus:
                partners[el] = partners.get(el, 0) + n
    top_partners = sorted(partners.items(), key=lambda x: -x[1])[:6]
    listed = ", ".join(f"{el} {100 * n / total:.0f}%" for el, n in top_partners) or "nothing"
    return [Suggestion(
        title=f"What {ctx.focus} comes with",
        reasoning=(
            f"{total:,} particles carry {ctx.focus}; {100 * alone / total:.0f}% of them carry "
            f"nothing else. Most often found with: {listed}."
        ),
        category="composition",
        confidence=0.6,
        explain_key="composition",
        details=[("Particles with " + ctx.focus, f"{total:,} of {ctx.n:,}"),
                 (f"{ctx.focus} alone", f"{100 * alone / total:.0f}%")]
                + [(" + ".join(c[:5]), f"{n:,} ({100 * n / total:.0f}%)") for c, n in ranked[:8]],
        node_type="heatmap_plot",
        config={"search_element": label, "filter_combinations": True},
        elements=(label,),
    )]


def analyse_ternary(ctx, progress=None) -> list:
    """Suggest a ternary plot for the most common three-element particles.

    Args:
        ctx: Analysis context for one replicate group.
        progress: Optional callable receiving status strings.

    Returns:
        At most one ternary suggestion, when at least 30 particles and 3 % of
        the group carry the same three elements.
    """
    els = ctx.frequent_elements()[:12]
    if len(els) < 3:
        return []
    say(progress, "Looking for three-element particles…")
    best = None
    for i in range(len(els)):
        for j in range(i + 1, len(els)):
            ij = ctx.det_mask[els[i]] & ctx.det_mask[els[j]]
            if ij.sum() < 30:
                continue
            for k in range(j + 1, len(els)):
                trio = (els[i], els[j], els[k])
                if len({mass_symbol(e)[1] for e in trio}) < 3 or not ctx.involves(*trio):
                    continue
                n = int((ij & ctx.det_mask[els[k]]).sum())
                if best is None or n > best[0]:
                    best = (n, trio)
    if best is None or best[0] < max(30, 0.03 * ctx.n):
        return []
    n, (a, b, c) = best
    mask = ctx.det_mask[a] & ctx.det_mask[b] & ctx.det_mask[c]
    stack = np.vstack([ctx.matrix[e][mask] for e in (a, b, c)])
    shares = stack / stack.sum(axis=0)
    spread = float(shares.std(axis=1).max())
    shape = ("their proportions vary widely" if spread >= 0.1
             else "their proportions stay close together")
    return [Suggestion(
        title=f"{a}–{b}–{c} particles",
        reasoning=(
            f"{n:,} particles ({n / ctx.n:.0%}) carry all three of {a}, {b} and {c}, and "
            f"{shape}. A ternary plot shows whether they form one composition or a mixing line."
        ),
        category="composition",
        confidence=min(0.5 + n / ctx.n, 0.8),
        explain_key="composition",
        details=[("Particles with all three", f"{n:,} ({n / ctx.n:.0%})"),
                 ("Largest spread of a share", f"{spread:.2f}")],
        node_type="triangle_plot",
        config={"element_a": a, "element_b": b, "element_c": c},
        elements=(a, b, c),
    )]


def analyse_single_multi(ctx, progress=None) -> list:
    """Contrast elements found alone with elements found in mixtures.

    Args:
        ctx: Analysis context for one replicate group.
        progress: Optional callable receiving status strings.

    Returns:
        At most one single-versus-multiple suggestion, when one element is
        mostly alone and another mostly in multi-element particles.
    """
    els = [e for e in ctx.frequent_elements() if ctx.det_counts[e] >= 20]
    if len(els) < 2:
        return []
    say(progress, "Comparing single- and multi-element particles…")
    n_el = n_elements(ctx)
    shares = [(float(np.mean(n_el[ctx.det_mask[e]] == 1)), e) for e in els]
    shares.sort()
    low, low_el = shares[0]
    high, high_el = shares[-1]
    if high < 0.8 or low > 0.3:
        return []
    return [Suggestion(
        title=f"{high_el} mostly alone, {low_el} mostly mixed",
        reasoning=(
            f"{high:.0%} of {high_el} particles carry no other element, while {1 - low:.0%} of "
            f"{low_el} particles carry at least one more. They point to different particle "
            "types, or to one element dissolved and the other in composite particles."
        ),
        category="composition",
        confidence=min(0.5 + (high - low) * 0.4, 0.85),
        explain_key="composition",
        details=[(f"{high_el} alone", f"{high:.0%} of its particles"),
                 (f"{low_el} with others", f"{1 - low:.0%} of its particles")],
        node_type="single_multiple_element_plot",
        config={},
        elements=(high_el, low_el),
    )]
