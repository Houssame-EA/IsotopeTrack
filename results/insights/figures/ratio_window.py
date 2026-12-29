"""The particles whose isotope ratio can be trusted, and the ratio as the Figure Builder reads it."""

from __future__ import annotations

from results.insights.figures.context import FigureContext
from results.insights.figures.view import View


def in_window(view: View, num, den, window, bias=1.0):
    """The particles whose ratio can be trusted: both isotopes found, and the larger one neither weak nor saturated.

    Args:
        view: The particles.
        num: The isotope on top of the ratio.
        den: The isotope below.
        window: ``(isotope, lowest, highest)`` counts, see :func:`~results.insights.searches.isotope_values.ratio_cut`.
        bias: The factor that corrects the ratio for mass bias.

    Returns:
        tuple: Both amounts, the first one corrected, and which particles can be used.
    """
    a, b = view.amount_in_counts(num), view.amount_in_counts(den)
    use = (a > 0) & (b > 0)
    if window:
        signal = view.amount_in_counts(window[0])
        use &= signal >= window[1]
        if len(window) > 2 and window[2] is not None:
            use &= signal < window[2]
    return a * bias, b, use


def window_rule(num, den, window) -> str:
    """The same particles as a filter of the Figure Builder."""
    rule = f"counts:{num} > 0 and counts:{den} > 0"
    if window:
        rule += f" and counts:{window[0]} >= {window[1]:.6g}"
        if len(window) > 2 and window[2] is not None:
            rule += f" and counts:{window[0]} < {window[2]:.6g}"
    return rule


def bias_of(ctx: FigureContext, num, den) -> float:
    """The factor that corrects a ratio for mass bias, 1 without a reference in an Isotopic Ratio node."""
    from results.figure_builder.core.isotopes import exponential_factor
    ref = ctx.mass_bias or {}
    if not ref:
        return 1.0
    return exponential_factor(num, den, ref.get("ref_num", ""), ref.get("ref_den", ""), ref.get("certified"), ref.get("measured")) or 1.0


def ratio_value(num, den, bias) -> str:
    """The ratio as an expression."""
    ratio = f"counts:{num} / counts:{den}"
    return ratio if bias == 1.0 else f"({ratio}) * {bias:.6g}"


def corrected(bias) -> str:
    """The sentence that says that a ratio was corrected, or nothing."""
    return "" if bias == 1.0 else f" Corrected for mass bias (factor {bias:.4g})."
