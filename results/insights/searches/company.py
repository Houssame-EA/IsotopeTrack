"""Elements that come together or avoid each other, rare combinations, and the network of all elements."""

from __future__ import annotations

from scipy import stats as _stats

from results.insights.figures.kinds import rare_kind
from results.insights.figures.view import view_of_search
from results.insights.isotope_names import mass_related, mass_symbol, same_element
from results.insights.searches.common import say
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
    """Point out kinds of particles of which there are only a few.

    The other searches leave rarely found elements out. A few particles are one kind, and not chance, when they have
    the same other elements, see :func:`~results.insights.figures.kinds.rare_kind`. Isotopes of a common element are
    left out: they are rare because they are minor.

    Args:
        ctx: Analysis context over the whole scope.
        progress: Optional callable receiving status strings.

    Returns:
        At most three cards, one for each element.
    """
    say(progress, "Looking for rare particles…")
    common = {mass_symbol(e)[1] for e in ctx.frequent_elements()}
    ceiling, view, out, covered = max(RARE_MAX_COUNT, int(0.005 * ctx.n)), view_of_search(ctx), [], set()
    for isotope in ctx.elements_by_abundance():
        symbol = mass_symbol(isotope)[1]
        if symbol in common | covered or not RARE_MIN_COUNT <= ctx.det_counts[isotope] <= ceiling or not ctx.involves(isotope):
            continue
        said = rare_kind(view, isotope)
        if said is None:
            continue
        covered.add(symbol)
        out.append(Suggestion(
            title=said.headline, reasoning=said.measured, category="rare", explain_key="rare", confidence=0.6,
            details=[("Particles", f"{ctx.det_counts[isotope]:,} of {ctx.n:,}")], node_type="heatmap_plot",
            config={"search_element": isotope, "highlight_matches": True}, elements=(isotope,)))
    return out[:ctx.cap(3)]
