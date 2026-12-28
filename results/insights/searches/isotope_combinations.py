"""Isotope ratios of particles with and without other elements."""

from __future__ import annotations

import warnings

import numpy as np
from scipy import stats as _stats

from results.insights.isotope_names import mass_symbol
from results.insights.searches.isotope_values import (
    ratio_config,
    ratio_cut,
    ratio_facts,
)
from results.insights.statistics import benjamini_hochberg, fmt_q
from results.insights.suggestion import Suggestion

COMBO_MIN_PARTICLES = 30
"""Particles an element combination needs before its isotope ratio is compared."""

COMBO_MAX = 6
"""Most element combinations compared, the most common first."""

COMBO_MAX_ELEMENTS = 8
"""Most other elements whose presence or absence defines a combination."""

COMBO_SIGNAL_BINS = 5
"""Signal classes the ratio is compared within, so combinations of different size are fair."""

ISOTOPE_COMBO_MIN_GAP = 0.01
"""Smallest relative difference between combinations, at the same signal, worth a card."""


def combination_labels(ctx, symbol: str) -> list[tuple[str, str]]:
    """The other elements whose presence or absence makes a particle's combination.

    Args:
        ctx: Analysis context.
        symbol: The element whose isotope ratio is compared; its own isotopes
            never count.

    Returns:
        ``(symbol, label)`` per element, most often detected first, one
        isotope per element, at most :data:`COMBO_MAX_ELEMENTS`.
    """
    out, seen = [], {symbol}
    for label in ctx.frequent_elements():
        sym = mass_symbol(label)[1] or str(label)
        if sym in seen:
            continue
        seen.add(sym)
        out.append((sym, label))
        if len(out) >= COMBO_MAX_ELEMENTS:
            break
    return out


def combination_rule(num: str, den: str, others, present) -> str:
    """Figure Builder rule keeping the particles of one exact combination.

    Args:
        num: Numerator isotope.
        den: Denominator isotope.
        others: ``(symbol, label)`` of every element defining combinations.
        present: Symbols the combination carries.
    """
    parts = [f"{num} > 0", f"{den} > 0"]
    parts += [f"{label} {'> 0' if sym in present else '== 0'}" for sym, label in others]
    return " and ".join(parts)


def combination_name(symbol: str, present) -> str:
    """Name of a combination: ``Pb only``, ``Pb + Zn``, ``Pb + Cu + Zn``."""
    return " + ".join([symbol, *present]) if present else f"{symbol} only"


def combination_test(ctx, symbol: str, num: str, den: str, use: np.ndarray):
    """Test whether an isotope ratio differs between the particles' element combinations.

    Each particle used for the ratio is labelled by which of the other
    frequent elements it carries (see :func:`combination_labels`). The
    combinations with at least :data:`COMBO_MIN_PARTICLES` particles, the
    :data:`COMBO_MAX` most common, are compared. Combinations often differ
    in particle size, and a small particle's ratio scatters more, so each
    log ratio is first taken relative to the median of the particles in the
    same signal class of the major isotope (:data:`COMBO_SIGNAL_BINS`
    classes of equal size). The combinations are then compared by
    Kruskal-Wallis on those signal-adjusted ratios, and the effect is the
    gap between the highest and lowest combination's median.

    Args:
        ctx: Analysis context.
        symbol: The element of the two isotopes.
        num: Numerator isotope.
        den: Denominator isotope.
        use: Particles the ratio is measured on (see :func:`~results.insights.searches.isotope_values.ratio_values`).

    Returns:
        A dict with the test and the combinations, or ``None`` when fewer
        than two combinations have enough particles.
    """
    others = combination_labels(ctx, symbol)
    if not others or int(use.sum()) < 2 * COMBO_MIN_PARTICLES:
        return None
    idx = np.flatnonzero(use)
    code = np.zeros(idx.size, dtype=np.int64)
    for bit, (_sym, label) in enumerate(others):
        code |= ctx.det_mask[label][idx].astype(np.int64) << bit
    keys, counts = np.unique(code, return_counts=True)
    order = np.argsort(-counts, kind="stable")
    kept = [int(keys[i]) for i in order if counts[i] >= COMBO_MIN_PARTICLES][:COMBO_MAX]
    if len(kept) < 2:
        return None
    found = ratio_cut(ctx, num, den)
    major = found[0] if found else den
    signal = ctx.matrix[major][idx]
    lr = np.log10(ctx.matrix[num][idx] / ctx.matrix[den][idx])
    edges = np.quantile(signal, np.linspace(0, 1, COMBO_SIGNAL_BINS + 1)[1:-1])
    bins = np.searchsorted(edges, signal, side="right")
    adjusted = lr.copy()
    for b in np.unique(bins):
        sel = bins == b
        adjusted[sel] = lr[sel] - np.median(lr[sel])
    combos = []
    for k in kept:
        sel = code == k
        present = [sym for bit, (sym, _l) in enumerate(others) if k >> bit & 1]
        combos.append({
            "name": combination_name(symbol, present),
            "when": combination_rule(num, den, others, set(present)),
            "n": int(sel.sum()),
            "median": float(10 ** np.median(lr[sel])),
            "shift": float(np.median(adjusted[sel])),
        })
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            p = float(_stats.kruskal(*[adjusted[code == k] for k in kept])[1])
    except Exception:
        return None
    if not np.isfinite(p):
        return None
    low = min(combos, key=lambda c: c["shift"])
    high = max(combos, key=lambda c: c["shift"])
    return {"symbol": symbol, "num": num, "den": den, "p": p, "major": major,
            "gap": float(10 ** (high["shift"] - low["shift"]) - 1), "low": low, "high": high,
            "combos": combos, "n": int(sum(c["n"] for c in combos)),
            "elements": [label for _s, label in others]}


def combination_findings(ctx, tests: list) -> list:
    """Cards for the isotope ratios that differ between element combinations.

    The tests of every ratio are corrected together for false discovery, and
    the signal-adjusted gap must reach :data:`ISOTOPE_COMBO_MIN_GAP`.
    """
    if not tests:
        return []
    significant, adjusted = benjamini_hochberg([t["p"] for t in tests])
    kept = [(t, float(adjusted[k])) for k, t in enumerate(tests)
            if significant[k] and t["gap"] >= ISOTOPE_COMBO_MIN_GAP]
    kept.sort(key=lambda x: -x[0]["gap"])
    out = []
    for t, q in kept[:ctx.cap(3)]:
        num, den, low, high = t["num"], t["den"], t["low"], t["high"]
        out.append(Suggestion(
            title=f"{num}/{den} differs between particle combinations",
            reasoning=(
                f"Particles of {high['name']} carry a {num}/{den} ratio {t['gap']:.1%} higher "
                f"than particles of {low['name']} at the same {t['major']} signal (medians "
                f"{high['median']:.4g} and {low['median']:.4g}); {len(t['combos'])} combinations "
                f"and {t['n']:,} particles compared, Kruskal-Wallis, {fmt_q(q)}. The "
                f"{t['symbol']} in these particles may come from sources with different isotope "
                "signatures."
            ),
            category="isotope",
            confidence=min(0.6 + t["gap"] * 5.0, 0.92),
            explain_key="isotope_combo",
            details=[("Ratio", f"{num}/{den}"), ("Combinations", str(len(t["combos"]))),
                     ("Highest", f"{high['name']}: {high['median']:.4g}"),
                     ("Lowest", f"{low['name']}: {low['median']:.4g}"),
                     ("Difference at the same signal", f"{t['gap']:.2%}"),
                     ("Particles", f"{t['n']:,}"),
                     ("Test", "Kruskal-Wallis on signal-adjusted ratios"),
                     ("False discovery", fmt_q(q))],
            node_type="isotopic_ratio_plot",
            config={**ratio_config(num, den, den), "split_by": "combination"},
            elements=(num, den, *t["elements"]),
            facts={**ratio_facts(ctx, num, den),
                   "combinations": [{"name": c["name"], "when": c["when"]} for c in t["combos"]],
                   "combo_low": low["name"], "combo_high": high["name"], "combo_gap": t["gap"],
                   "combo_major": t["major"]},
        ))
    return out
