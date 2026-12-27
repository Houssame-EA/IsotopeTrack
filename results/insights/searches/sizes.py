"""Particles near the detection limit, and elements that depend on the size of the particle."""

from __future__ import annotations

import numpy as np
from scipy import stats as _stats

from results.insights.quantities import DATA_KEY_LABELS, DATA_KEY_NOUNS, shown_unit
from results.insights.searches.common import figure_spec, say
from results.insights.statistics import benjamini_hochberg, fmt_q
from results.insights.suggestion import Suggestion
from utils.unit import units

DETECTION_LIMIT_MIN_SHARE = 0.15
"""Share of particles in the lowest 5 % of the log range that signals a cut-off."""

SIZE_TREND_MIN_RHO = 0.30
"""Rank correlation between composition and size needed for a size trend card."""


def analyse_detection_limit(ctx, progress=None) -> list:
    """Flag distributions cut off by the detection limit.

    A population that sits fully above the detection limit rises from its
    lowest values to a peak. One that is truncated peaks right at its lowest
    values, with a large share of particles piled into the bottom of the
    range, and its mean and median are then biased upward.

    Size is checked first, then mass, then counts.

    Args:
        ctx: Analysis context for one replicate group.
        progress: Optional callable receiving status strings.

    Returns:
        Up to two histogram suggestions.
    """
    say(progress, "Checking for detection-limit cut-offs…")
    keys = ctx.available_data_keys()
    data_key = next((k for k in ("element_diameter_nm", "element_mass_fg") if k in keys),
                    "elements")
    matrix, det = ctx.matrix_for(data_key)
    found = []
    for el in [e for e in ctx.frequent_elements() if ctx.involves(e)]:
        if el not in matrix:
            continue
        values = matrix[el][det[el]]
        if len(values) < 100:
            continue
        logged = np.log10(values)
        lo, hi = float(logged.min()), float(logged.max())
        if hi - lo < 0.3:
            continue
        hist, _ = np.histogram(logged, bins=40, range=(lo, hi))
        bottom = float(np.mean(logged <= lo + 0.05 * (hi - lo)))
        if int(np.argmax(hist)) <= 1 and bottom >= DETECTION_LIMIT_MIN_SHARE:
            found.append((bottom, el, 10 ** lo, len(values)))

    found.sort(reverse=True)
    noun = DATA_KEY_NOUNS.get(data_key, "value")
    unit = shown_unit(data_key)
    label = DATA_KEY_LABELS.get(data_key, "Counts")
    out = []
    for bottom, el, low_value, n in found[:ctx.cap(2)]:
        low_value = units.convert_for(low_value, data_key)
        out.append(Suggestion(
            title=f"{el} {noun} cut off at the detection limit",
            reasoning=(
                f"The {el} {noun} distribution peaks right at its lowest values "
                f"(about {low_value:.3g} {unit}): {bottom:.0%} of {n:,} particles sit in the "
                "bottom 5 % of the range. The real population likely continues below the "
                "detection limit, so its mean and median here are biased upward."
            ),
            category="quality",
            confidence=min(0.5 + bottom, 0.85),
            explain_key="quality",
            details=[("Measured as", noun), ("Lowest value", f"{low_value:.3g} {unit}"),
                     ("Particles in the bottom 5 % of the range", f"{bottom:.0%}"),
                     ("Particles", f"{n:,}")],
            node_type="histogram_plot",
            config={"element": el, "data_type_display": label, "show_det_limit": True},
            elements=(el,),
        ))
    return out


def analyse_size_composition(ctx, progress=None) -> list:
    """Find elements whose share of a particle changes with particle size.

    In multi-element particles, the mass fraction of each element is ranked
    against total particle mass. A falling share fits a coating, a shell or a
    surface-bound element, which thins out as particles grow; a rising share
    fits a core. The family is corrected for false discovery.

    Needs mass-calibrated data. The suggested figure leaves every element in,
    because the total has to include all of them.

    Args:
        ctx: Analysis context for one replicate group.
        progress: Optional callable receiving status strings.

    Returns:
        Up to two Figure Builder suggestions plotting fraction against size.
    """
    if "element_mass_fg" not in ctx.available_data_keys():
        return []
    say(progress, "Checking how composition changes with size…")
    matrix, det = ctx.matrix_for("element_mass_fg")
    total = np.zeros(ctx.n)
    for arr in matrix.values():
        total += arr
    count = np.zeros(ctx.n, dtype=np.int32)
    for mask in det.values():
        count += mask
    multi = count >= 2

    tests = []
    for el in [e for e in ctx.frequent_elements() if ctx.involves(e)]:
        if el not in matrix:
            continue
        m = det[el] & multi & (total > 0)
        n = int(m.sum())
        if n < 50:
            continue
        frac = matrix[el][m] / total[m]
        size = np.log10(total[m])
        if frac.std() < 1e-6 or size.std() < 1e-6:
            continue
        rho, p = _stats.spearmanr(size, frac)
        if np.isfinite(rho) and np.isfinite(p):
            tests.append((el, float(rho), float(p), n))
    if not tests:
        return []
    significant, adjusted = benjamini_hochberg([t[2] for t in tests])
    kept = [(t, float(adjusted[k])) for k, t in enumerate(tests)
            if significant[k] and abs(t[1]) >= SIZE_TREND_MIN_RHO]
    kept.sort(key=lambda x: -abs(x[0][1]))

    out = []
    for (el, rho, _p, n), q in kept[:ctx.cap(2)]:
        falls = rho < 0
        spec = figure_spec(
            "Element Mass (fg)", kind="scatter", x="total", y=f"mass:{el} / total",
            log_x=True, filter="n_elements >= 2", trend="median",
            x_label="Particle mass (fg)", y_label=f"{el} mass fraction",
            title=f"{el} share vs particle size",
        )
        out.append(Suggestion(
            title=f"{el} share {'falls' if falls else 'rises'} with particle size",
            reasoning=(
                f"In {n:,} multi-element particles the {el} mass fraction "
                f"{'drops' if falls else 'grows'} as particles get bigger (ρ = {rho:+.2f}, "
                f"{fmt_q(q)}). "
                + ("A coating, shell or surface-bound element thins out like this in larger "
                   "particles." if falls else
                   "A core element, or one that grows with the particle, behaves like this.")
            ),
            category="composition",
            confidence=min(0.5 + abs(rho) * 0.5, 0.88),
            explain_key="size",
            details=[("Element", el), ("Rank correlation with size", f"{rho:+.2f}"),
                     ("Multi-element particles", f"{n:,}"), ("False discovery", fmt_q(q))],
            node_type="figure_builder",
            config=spec,
            elements=(),
        ))
    return out
