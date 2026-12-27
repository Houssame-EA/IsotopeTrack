"""Elements that come together or avoid each other, rare combinations, and the network of all elements."""

from __future__ import annotations

import math

from scipy import stats as _stats

from results.insights.isotope_names import mass_related, mass_symbol, same_element
from results.insights.searches.common import say
from results.insights.searches.correlation import MIN_ABS_CORRELATION, correlated_pairs
from results.insights.statistics import benjamini_hochberg, fmt_q
from results.insights.suggestion import Suggestion

COOCCURRENCE_MIN_CONFIDENCE = 0.80
"""Share of the rarer element's particles that must also carry the other."""

COOCCURRENCE_MIN_LIFT = 1.5
"""How much more often than chance two elements must appear together."""

COOCCURRENCE_AVOID_RATIO = 0.25
"""Observed-to-expected ratio below which two elements are said to avoid each other."""

RARE_MAX_COUNT = 25
"""Most particles an element can appear in and still be reported as a rare find."""

RARE_MIN_COUNT = 3
"""Fewest particles needed before a rare element is worth a card."""


def analyse_cooccurrence(ctx, progress=None) -> list:
    """Find elements that turn up together, or avoid each other, more than chance allows.

    This looks at presence alone. Correlation only sees particles carrying
    both elements, so it is blind to an element that is *always* accompanied
    by another, or to two elements that are never found in the same particle.

    Each pair gets a Fisher exact test on its two-by-two presence table, and
    the family is corrected for false discovery. A rule must also clear an
    effect-size floor: the rarer element must come with the other in at least
    :data:`COOCCURRENCE_MIN_CONFIDENCE` of its particles, at a lift of at least
    :data:`COOCCURRENCE_MIN_LIFT`.

    Args:
        ctx: Analysis context for one replicate group.
        progress: Optional callable receiving status strings.

    Returns:
        Up to three heatmap suggestions focused on the rarer element.
    """
    say(progress, "Checking which elements travel together…")
    total = ctx.n
    floor = max(10, int(0.02 * total))
    els = [e for e in ctx.elements_by_abundance() if ctx.det_counts[e] >= floor][:25]

    tests = []
    for i in range(len(els)):
        for j in range(i + 1, len(els)):
            a, b = els[i], els[j]
            if same_element(a, b) or mass_related(a, b) or not ctx.involves(a, b):
                continue
            na, nb = ctx.det_counts[a], ctx.det_counts[b]
            nab = int((ctx.det_mask[a] & ctx.det_mask[b]).sum())
            expected = na * nb / total
            rare, common = (a, b) if na <= nb else (b, a)
            n_rare = min(na, nb)
            confidence = nab / n_rare if n_rare else 0.0
            lift = nab / expected if expected > 0 else 0.0
            table = [[nab, na - nab], [nb - nab, total - na - nb + nab]]
            if confidence >= COOCCURRENCE_MIN_CONFIDENCE and lift >= COOCCURRENCE_MIN_LIFT and nab >= 10:
                kind, alternative = "with", "greater"
            elif expected >= 10 and nab <= COOCCURRENCE_AVOID_RATIO * expected:
                kind, alternative = "avoid", "less"
            else:
                continue
            try:
                p = float(_stats.fisher_exact(table, alternative=alternative)[1])
            except Exception:
                continue
            tests.append((kind, rare, common, nab, n_rare, expected, confidence, lift, p))

    if not tests:
        return []
    significant, adjusted = benjamini_hochberg([t[-1] for t in tests])
    kept = [(t, float(adjusted[k])) for k, t in enumerate(tests) if significant[k]]
    together = sorted((k for k in kept if k[0][0] == "with"),
                      key=lambda x: -(x[0][7] * x[0][6]))
    apart = sorted((k for k in kept if k[0][0] == "avoid"),
                   key=lambda x: x[0][3] / x[0][5])
    if ctx.focus:
        chosen = (together + apart)[:ctx.cap(3)]
    else:
        chosen = together[:2] + apart[:1]
        chosen += [k for k in together[2:] + apart[1:]][: 3 - len(chosen)]

    out = []
    for (kind, rare, common, nab, n_rare, expected, confidence, lift, _p), q in chosen:
        if kind == "with":
            title = f"{common} comes with {rare}"
            reasoning = (
                f"{confidence:.0%} of particles with {rare} also carry {common} "
                f"({nab:,} of {n_rare:,}), {lift:.1f}× more often than chance would give. "
                f"Fisher {fmt_q(q)}."
            )
            conf = min(0.55 + 0.1 * min(lift, 4.0), 0.9)
        else:
            title = f"{rare} and {common} avoid each other"
            reasoning = (
                f"Only {nab:,} particles carry both, against {expected:.0f} expected by chance. "
                "They most likely belong to different particle populations. "
                f"Fisher {fmt_q(q)}."
            )
            conf = min(0.55 + 0.3 * (1.0 - nab / expected), 0.85)
        out.append(Suggestion(
            title=title,
            reasoning=reasoning,
            category="cooccurrence",
            confidence=conf,
            explain_key=f"cooccurrence_{kind}",
            details=[("Particles with both", f"{nab:,}"),
                     (f"Particles with {rare}", f"{n_rare:,}"),
                     ("Expected by chance", f"{expected:.1f}"),
                     ("Lift over chance", f"{lift:.2f}×"),
                     ("Fisher q", fmt_q(q).replace("q ", "", 1).lstrip("= "))],
            node_type="heatmap_plot",
            config={"search_element": rare, "highlight_matches": True},
            elements=(rare, common),
        ))
    return out


def analyse_rare(ctx, progress=None) -> list:
    """Point out elements found in only a handful of particles.

    These never reach the other detectors, which ignore rarely detected
    elements to keep their statistics sound. A few particles carrying an
    element nothing else carries are often a real minor phase or a
    contamination event, so they are listed with the elements they come with.

    Isotopes of an element that is itself common are skipped, since a minor
    isotope of a major element is rare only because it is minor.

    Args:
        ctx: Analysis context for one replicate group.
        progress: Optional callable receiving status strings.

    Returns:
        Up to three heatmap suggestions.
    """
    say(progress, "Looking for rare particles…")
    frequent = set(ctx.frequent_elements())
    frequent_symbols = {mass_symbol(e)[1] for e in frequent}
    ceiling = max(RARE_MAX_COUNT, int(0.005 * ctx.n))

    found = []
    for el, count in ctx.det_counts.items():
        if el in frequent or not (RARE_MIN_COUNT <= count <= ceiling):
            continue
        if mass_symbol(el)[1] in frequent_symbols:
            continue
        mask = ctx.det_mask[el]
        companions = []
        for other, other_mask in ctx.det_mask.items():
            if other == el:
                continue
            shared = int((mask & other_mask).sum())
            background = ctx.det_counts[other] / ctx.n
            if shared >= max(2, math.ceil(0.5 * count)) and shared / count >= 2.0 * background:
                companions.append((shared, other))
        companions.sort(reverse=True)
        consistency = companions[0][0] / count if companions else 0.0
        found.append((consistency, count, el, companions[:3]))

    found.sort(key=lambda f: (-f[0], -f[1]))
    out = []
    covered: set[str] = set()
    for consistency, count, el, companions in found:
        if len(out) >= ctx.cap(3):
            break
        if el in covered:
            continue
        covered.update([el] + [c for _, c in companions])
        if companions:
            names = " + ".join(c for _, c in companions)
            detail = f", {companions[0][0]} of them with {names}"
        else:
            detail = ", each with a different set of elements"
        out.append(Suggestion(
            title=f"Rare: {count} particle{'s' if count != 1 else ''} with {el}",
            reasoning=(
                f"{el} appears in only {count} of {ctx.n:,} particles{detail}. Too few for "
                "statistics, but a handful of distinct particles is often a real minor phase "
                "or a contamination event."
            ),
            category="rare",
            confidence=min(0.45 + 0.25 * consistency, 0.72),
            explain_key="rare",
            details=[("Particles", f"{count} of {ctx.n:,}")]
            + [(f"With {c}", f"{k} of {count}") for k, c in companions],
            node_type="heatmap_plot",
            config={"search_element": el, "highlight_matches": True},
            elements=tuple([el] + [c for _, c in companions]),
        ))
    return out


def analyse_network(ctx, progress=None) -> list:
    """Find a connected group of four or more mutually correlated elements.

    Pairwise correlations are tested and corrected for false discovery as in
    the correlation detector, then linked into a graph. A connected group this
    size usually traces one source or one particle type, which a single pair
    cannot show.

    Args:
        ctx: Analysis context for one replicate group.
        progress: Optional callable receiving status strings.

    Returns:
        At most one network diagram suggestion.
    """
    els = ctx.frequent_elements()[:20]
    if len(els) < 4:
        return []
    say(progress, "Linking correlated elements…")
    pairs = [(a, b, res) for a, b, res in correlated_pairs(ctx, els)
             if not same_element(a, b)]
    if not pairs:
        return []
    significant, _adj = benjamini_hochberg([p[2]["pearson_p"] for p in pairs])
    edges = [(a, b) for k, (a, b, res) in enumerate(pairs)
             if significant[k] and abs(res["spearman"]) >= MIN_ABS_CORRELATION]
    if len(edges) < 3:
        return []

    parent = {e: e for e in els}

    def find(x):
        """Return the representative of *x*'s component."""
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in edges:
        parent[find(a)] = find(b)
    components: dict[str, list[str]] = {}
    for e in els:
        components.setdefault(find(e), []).append(e)
    best = max(components.values(), key=len)
    if len(best) < 4:
        return []
    members = [e for e in els if e in best]
    n_edges = sum(1 for a, b in edges if a in best and b in best)
    shown = ", ".join(members[:5]) + (f" +{len(members) - 5}" if len(members) > 5 else "")
    return [Suggestion(
        title=f"{len(members)} elements move together: {shown}",
        reasoning=(
            f"{n_edges} significant correlations (|ρ| ≥ {MIN_ABS_CORRELATION:.1f}) link "
            f"{', '.join(members)}. A connected group like this usually traces one source "
            "or one particle type."
        ),
        category="correlation",
        confidence=min(0.6 + 0.05 * len(members), 0.88),
        explain_key="network",
        details=[("Elements", ", ".join(members)), ("Significant links", str(n_edges))],
        node_type="network_diagram",
        config={"r_threshold": MIN_ABS_CORRELATION},
        elements=tuple(members[:10]),
    )]
