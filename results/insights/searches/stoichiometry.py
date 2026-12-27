"""Two elements with a fixed ratio."""

from __future__ import annotations

import math
from fractions import Fraction

import numpy as np

from results.insights.isotope_names import mass_related, same_element
from results.insights.searches.common import robust_sd, say
from results.insights.suggestion import Suggestion

STOICHIOMETRY_MIN_OVERLAP = 30
"""Particles carrying both elements before their ratio is judged."""

STOICHIOMETRY_MAX_SPREAD = 0.20
"""Largest robust spread of the log10 ratio, about a factor of 1.6."""

STOICHIOMETRY_MAX_COUPLING = 0.40
"""Ratio spread as a share of the spread expected if the elements were independent."""


def _simple_ratio(value: float, max_term: int = 4, tolerance: float = 0.08) -> str | None:
    """Name the small whole-number ratio closest to *value*, if one is close.

    Args:
        value: A molar ratio, at least 1.
        max_term: Largest numerator or denominator to consider.
        tolerance: Relative distance accepted.

    Returns:
        Text such as ``"2:1"``, or ``None``.
    """
    if not (0.2 <= value <= 5.0):
        return None
    frac = Fraction(value).limit_denominator(max_term)
    if frac.numerator > max_term or frac.numerator == 0:
        return None
    if abs(float(frac) - value) / value > tolerance:
        return None
    return f"{frac.numerator}:{frac.denominator}"


def analyse_stoichiometry(ctx, progress=None) -> list:
    """Find element pairs held at a fixed ratio, the mark of one defined phase.

    Two elements in the same particles always correlate to some degree, simply
    because bigger particles hold more of everything. What sets a single phase
    apart is that the *ratio* stays put while the amounts vary. The robust
    spread of the log ratio is compared with the spread expected if the two
    elements varied independently, and only pairs far tighter than that are
    reported.

    Molar amounts are used when the data has been calibrated, so the ratio can
    be read as a formula; otherwise raw counts are used and the card says so.

    Args:
        ctx: Analysis context for one replicate group.
        progress: Optional callable receiving status strings.

    Returns:
        Up to three suggestions, as molar ratio plots when moles are available.
    """
    say(progress, "Looking for fixed element ratios…")
    molar = "element_moles_fmol" in ctx.available_data_keys()
    data_key = "element_moles_fmol" if molar else "elements"
    matrix, det = ctx.matrix_for(data_key)
    els = [e for e in ctx.frequent_elements() if e in matrix][:25]

    found = []
    for i in range(len(els)):
        for j in range(i + 1, len(els)):
            a, b = els[i], els[j]
            if same_element(a, b) or mass_related(a, b) or not ctx.involves(a, b):
                continue
            co = det[a] & det[b]
            n = int(co.sum())
            if n < STOICHIOMETRY_MIN_OVERLAP:
                continue
            la, lb = np.log10(matrix[a][co]), np.log10(matrix[b][co])
            sa, sb = robust_sd(la), robust_sd(lb)
            independent = math.hypot(sa, sb)
            if independent < 0.15:
                continue
            lr = la - lb
            spread = robust_sd(lr)
            coupling = spread / independent
            if spread > STOICHIOMETRY_MAX_SPREAD or coupling > STOICHIOMETRY_MAX_COUPLING:
                continue
            med = float(np.median(lr))
            if med < 0:
                a, b, med = b, a, -med
            found.append((coupling, a, b, 10 ** med, spread, independent, n))

    found.sort(key=lambda f: f[0])
    out = []
    used: set[str] = set()
    for coupling, a, b, ratio, spread, independent, n in found:
        if len(out) >= ctx.cap(3) or (a in used and b in used):
            continue
        used.update((a, b))
        unit = "molar" if molar else "count"
        simple = _simple_ratio(ratio) if molar else None
        tail = (f" That is close to {simple}, which suggests one phase of fixed composition."
                if simple else " A ratio this steady suggests one phase of fixed composition.")
        if not molar:
            tail += " Calibrate to moles to read it as a formula."
        if molar:
            node_type = "molar_ratio_plot"
            config = {"numerator_element": a, "denominator_element": b,
                      "data_type_display": "Element Moles (fmol)"}
        else:
            node_type = "correlation_plot"
            config = {"x_element": b, "y_element": a, "log_x": True, "log_y": True}
        out.append(Suggestion(
            title=f"Fixed {a}/{b} ratio",
            reasoning=(
                f"In {n:,} particles carrying both, the {unit} ratio {a}/{b} stays near "
                f"{ratio:.3g} (spread ×{10 ** spread:.2f}, against ×{10 ** independent:.2f} "
                f"if the two varied independently).{tail}"
            ),
            category="stoichiometry",
            confidence=min(0.6 + (STOICHIOMETRY_MAX_COUPLING - coupling) * 0.75, 0.92),
            explain_key="stoichiometry",
            details=[("Ratio", f"{a}/{b} = {ratio:.3g} ({unit})"),
                     ("Closest simple ratio", simple or "none within 8 %"),
                     ("Particles with both", f"{n:,}"),
                     ("Spread of the ratio", f"×{10 ** spread:.2f}"),
                     ("Spread if independent", f"×{10 ** independent:.2f}")],
            node_type=node_type,
            config=config,
            elements=(a, b),
        ))
    return out
