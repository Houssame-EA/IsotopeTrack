"""The panels and sentences about an isotope ratio."""

from __future__ import annotations

import math

import numpy as np

from results.insights import evidence as ev
from results.insights.figures.context import FigureContext
from results.insights.figures.panels import figure_panel


def ratio_lines(natural, axis: str) -> dict:
    """A reference line at the natural ratio on the given axis (``"x"`` or ``"y"``)."""
    if not natural:
        return {}
    return {"vlines" if axis == "x" else "hlines": f"{natural:.6g}"}


def used_particles(s, num: str, den: str, extra: str = "") -> str:
    """Filter keeping the particles the finding's ratio was measured on.

    Both isotopes must be detected and, when the finding records it, the
    more abundant isotope must sit at or above the signal cut the card's
    median used. *extra* is joined on with ``and``.
    """
    rule = f"{num} > 0 and {den} > 0" + _cut_rule(s)
    return f"{rule} and {extra}" if extra else rule


def upper_cut(cut) -> float | None:
    """The upper end of a recorded signal window, or ``None``."""
    return cut[2] if cut and len(cut) > 2 and cut[2] is not None else None


def _cut_rule(s) -> str:
    """The signal window of the finding's ratio as a filter to join on, or nothing."""
    cut = (getattr(s, "facts", None) or {}).get("ratio_cut")
    if not cut:
        return ""
    rule = f" and {cut[0]} >= {cut[1]:.6g}"
    if upper_cut(cut) is not None:
        rule += f" and {cut[0]} < {upper_cut(cut):.6g}"
    return rule


def cut_sentence(s) -> str:
    """Sentence saying which particles a ratio panel keeps, or nothing."""
    facts = getattr(s, "facts", None) or {}
    cut = facts.get("ratio_cut")
    if not cut:
        return ""
    text = (f" Only particles with {cut[0]} at or above {cut[1]:.4g} counts, the upper half of its "
            "signal, are used, as for the card's numbers: near the detection limit the minor "
            "isotope is seen only when it happens to read high.")
    upper = upper_cut(cut)
    if upper is not None:
        shift = facts.get("ratio_top_shift")
        text += (f" Particles at {upper:.4g} counts of {cut[0]} and above are left out too: over "
                 "all the particles analysed, the biggest ones read a ratio "
                 + (f"{shift:+.1%} off " if shift is not None else "off ")
                 + "the rest: the detector under-counts above its linear range.")
    return text


def cut_line(s, den: str) -> dict:
    """Vertical lines at the signal window, when the window is on the denominator."""
    cut = (getattr(s, "facts", None) or {}).get("ratio_cut")
    if not cut or cut[0] != den:
        return {}
    ends = [cut[1]] + ([upper_cut(cut)] if upper_cut(cut) is not None else [])
    return {"vlines": ", ".join(f"{v:.6g}" for v in ends)}


def cut_line_sentence(s, den: str) -> str:
    """Sentence explaining the signal-cut line, when the panel draws one."""
    if not cut_line(s, den):
        return ""
    cut = (getattr(s, "facts", None) or {}).get("ratio_cut")
    if upper_cut(cut) is not None:
        return (" The vertical dashed lines are the signal window used for the card's numbers; "
                "below it the ratio is pulled up by the threshold, above it the biggest "
                "particles exceed the detector's linear range.")
    return (" The vertical dashed line is the signal cut used for the card's numbers; below "
            "it the ratio is pulled up by the threshold.")


def bias_factor(ctx: FigureContext, num: str, den: str) -> float | None:
    """Mass-bias correction factor for *num*/*den*, when a reference is set up."""
    ref = ctx.mass_bias or {}
    if not ref:
        return None
    from results.figure_builder.core.isotopes import exponential_factor
    k = exponential_factor(num, den, ref.get("ref_num", ""), ref.get("ref_den", ""),
                           ref.get("certified"), ref.get("measured"))
    return k if k and abs(k - 1.0) > 1e-9 else None


def ratio_expression(ctx: FigureContext, num: str, den: str) -> str:
    """The ratio expression the figure plots, corrected for mass bias when it can be."""
    k = bias_factor(ctx, num, den)
    return f"({num} / {den}) * {k:.6g}" if k else f"{num} / {den}"


def ratio_label(ctx: FigureContext, num: str, den: str) -> str:
    """Axis name of a ratio, saying when it is corrected."""
    return f"{num}/{den}" + (" (corrected)" if bias_factor(ctx, num, den) else "")


def bias_sentence(ctx: FigureContext, num: str, den: str, natural) -> str:
    """Sentence saying how mass bias was handled."""
    k = bias_factor(ctx, num, den)
    from results.figure_builder.core.isotopes import is_radiogenic
    out = ""
    if k:
        ref = ctx.mass_bias
        out = (f" Ratios are corrected for mass bias with the exponential law (Russell et al., "
               f"1978), factor {k:.5g}, from the {ref['ref_num']}/{ref['ref_den']} reference "
               f"set up in the Isotopic Ratio node ({ref['measured']:.5g} measured against "
               f"{ref['certified']:.5g} certified).")
    elif natural:
        out = (" Ratios are not corrected for mass bias: no exponential-law reference is set up "
               "in an Isotopic Ratio node, so a few percent between the measured and the natural "
               "ratio can come from mass bias alone.")
    if natural and is_radiogenic(num):
        out += (" The isotope composition of this element varies in nature, so the tabulated "
                "natural ratio is a representative value, not an expectation.")
    return out


def ratio_signal_panel(ctx: FigureContext, num: str, den: str, title: str, natural, **extra) -> dict:
    """The ratio of each particle against its denominator counts, with the counting band."""
    return figure_panel("scatter", title, x=den, y=ratio_expression(ctx, num, den), log_x=True, trend="median",
                        poisson_band=2.0, natural_line=bool(natural), x_label=f"{den} counts",
                        y_label=ratio_label(ctx, num, den), marker_size=10, **extra)


def band_sentence(den: str, natural, grouped: bool = False) -> str:
    """Sentence explaining the counting band on a ratio-against-signal panel."""
    whose = "Each colour's shaded band is its" if grouped else "The shaded band is the"
    return (f" {whose} mean ratio ± 2σ that counting statistics alone would give "
            f"(σ = √(R(1 + R)/N), N the {den} counts), so it narrows as the signal grows; the solid "
            "line is the running median"
            + (" and the dash-dot line the natural abundance ratio" if natural else "")
            + ". A ToF detector spreads the signal a little more than pure counting does, so a "
              "few more than 5% of points outside the band is expected; a median that leaves "
              "the band is not.")


def spread_sentence(ctx: FigureContext, s, num: str, den: str, grouped: bool = False) -> str:
    """Measured share inside the band and excess scatter, per sample when *grouped*."""
    table = ctx.table
    if table is None:
        return ""
    k = bias_factor(ctx, num, den) or 1.0
    rule = used_particles(s, num, den)
    parts = []
    worst = None
    units = ([(name, table.column("sample") == name) for name in table.samples()]
             if grouped else [("", None)])
    for name, m in units:
        st = ev.ratio_spread(table, num, den, rule, k, m)
        if st is None:
            continue
        parts.append((f"{name}: " if name else "")
                     + f"{ev.pct(st['inside'])} inside the band, excess scatter {st['excess']:.2f}")
        worst = st["excess"] if worst is None else max(worst, st["excess"])
    if not parts:
        return ""
    if worst is not None and worst < ev.EXCESS_LOW:
        ctx.checks.add(None, f"ratio scatter is only {worst:.2f} of counting statistics, so these "
                             "counts are not raw ion counts and the band overstates the noise")
    elif worst is not None:
        ctx.checks.add(worst <= ev.EXCESS_OK,
                       f"ratio scatter {'matches' if worst <= ev.EXCESS_OK else 'exceeds'} counting "
                       f"statistics (excess scatter {worst:.2f}"
                       + ("; above 1.3 means isotopically different particles)" if worst > ev.EXCESS_OK
                          else ")"))
    return (" Measured: " + "; ".join(parts) + ". Excess scatter is the spread of the ratios in "
            "units of their counting σ: about 1 for one isotopic population, well above 1 when "
            "the particles differ.")


def drift_check(ctx: FigureContext, s, num: str, den: str) -> str:
    """Check, above the signal cut, whether the ratio still changes with signal."""
    if ctx.table is None:
        return ""
    rho, p, n = ev.ratio_drift(ctx.table, num, den, used_particles(s, num, den))
    if not math.isfinite(rho):
        return ""
    steady = abs(rho) < ev.DRIFT_RHO or p >= 0.05
    ctx.checks.add(steady, f"above the signal cut the ratio {'stays steady' if steady else 'still drifts'} "
                           f"with signal (ρ = {rho:+.2f}, {ev.p_text(p)}, {n:,} particles)")
    return ""


def natural_check(ctx: FigureContext, s, num: str, den: str, natural) -> None:
    """Check how far the (corrected) median ratio sits from the natural ratio."""
    if ctx.table is None or not natural:
        return
    k = bias_factor(ctx, num, den) or 1.0
    st = ev.ratio_spread(ctx.table, num, den, used_particles(s, num, den), k)
    if st is None:
        return
    gap = st["median"] / natural - 1.0
    from results.figure_builder.core.isotopes import is_radiogenic
    if is_radiogenic(num):
        ctx.checks.add(None, f"median {st['median']:.4g} is {gap:+.1%} from the tabulated natural "
                             "ratio, which this element need not follow")
        return
    ok = abs(gap) <= (0.02 if k != 1.0 else 0.05)
    ctx.checks.add(ok, f"median {'corrected ' if k != 1.0 else ''}ratio {st['median']:.4g} is "
                       f"{gap:+.1%} from natural"
                       + ("" if ok else (" — more than mass bias explains" if k != 1.0
                                         else " — more than uncorrected mass bias usually explains")))


def three_isotope(ctx: FigureContext, s, num: str, den: str, **extra):
    """The ²⁰⁸Pb/²⁰⁶Pb against ²⁰⁷Pb/²⁰⁶Pb plot with source references, when Pb allows it."""
    from results.figure_builder.core.references import symbol_of
    try:
        if symbol_of(num) != "Pb":
            return None
    except ValueError:
        return None
    labels = {lab for lab in ctx.present if lab.endswith("Pb") or lab.startswith("Pb")}
    from results.figure_builder.core.isotopes import canonical
    have = {canonical(lab): lab for lab in labels}
    if not all(k in have for k in ("206Pb", "207Pb", "208Pb")):
        return None
    p6, p7, p8 = have["206Pb"], have["207Pb"], have["208Pb"]
    rule = f"{p6} > 0 and {p7} > 0 and {p8} > 0" + _cut_rule(s)
    rx, ry = ratio_expression(ctx, p7, p6), ratio_expression(ctx, p8, p6)
    from results.figure_builder.core.references import isotope_sources, source_ratio
    sources = [(source_ratio(n, p7, p6), source_ratio(n, p8, p6)) for n in isotope_sources()]
    sources = [(x, y) for x, y in sources if x is not None and y is not None]
    panel = figure_panel("scatter", "Three-isotope plot", x=rx, y=ry,
                         filter=rule, iso_refs="all", iso_ref_line=len(sources) == 2,
                         ellipse="mean95", x_label=ratio_label(ctx, p7, p6),
                         y_label=ratio_label(ctx, p8, p6), marker_size=6, alpha=0.15, **extra)
    combos = extra.get("rules") if extra.get("group_by") == "rules" else None
    grouped = extra.get("group_by") == "sample" or bool(combos)
    whose = ("each combination's" if combos else "each sample's" if grouped
             else "the sample's")
    caption = ("²⁰⁸Pb/²⁰⁶Pb against ²⁰⁷Pb/²⁰⁶Pb, the standard plot for tracing lead to its "
               f"source. The filled dot is {whose} own value, the ratio of its summed counts, "
               "and the ellipse around it the 95% region of that value; the faint points are "
               "the particles, whose scatter is mostly counting noise. Open symbols are "
               "reference sources (average crust after Stacey and Kramers 1975, Broken Hill "
               "ore, and any added under Reference values)"
               + (", joined by a dotted mixing line" if len(sources) == 2 else "")
               + "; a value on the line between two sources is a mixture of them, and an "
                 "ellipse clear of a source rules that source out on its own. Add local "
                 "sources, such as a smelter's ore, under Reference values.")
    if ctx.table is not None:
        try:
            if combos:
                xs = dict(pooled_rules(ctx.table, rx, rule, combos))
                ys = dict(pooled_rules(ctx.table, ry, rule, combos))
            else:
                xs, ys = dict(ev.pooled(ctx.table, rx, rule)), dict(ev.pooled(ctx.table, ry, rule))
        except Exception:
            xs, ys = {}, {}
        rows = [(n, xs[n], ys[n]) for n in xs if n in ys]
        if rows:
            from results.figure_builder.core.estimates import fmt_pm
            caption += (" Measured: " + "; ".join(
                (f"{n}: " if grouped or len(rows) > 1 else "")
                + f"²⁰⁷Pb/²⁰⁶Pb {fmt_pm(ex.value, ex.half)}, ²⁰⁸Pb/²⁰⁶Pb {fmt_pm(ey.value, ey.half)} "
                  f"({ex.n:,} particles)" for n, ex, ey in rows) + ".")
            window = _zoom([(ex.value, ex.half, ey.value, ey.half) for _n, ex, ey in rows], sources)
            if window:
                panel.update(window)
                caption += (" The axes are zoomed to the sample values and the sources; "
                            "particles further out are not shown.")
    return panel, caption


def pooled_rules(table, expr: str, rule: str, rules: list) -> list:
    """Each rule group's value of *expr* with its uncertainty, from its particles pooled.

    Groups follow the first-match-wins order of the Figure Builder's rules,
    so the numbers are those the chart draws.
    """
    from results.figure_builder.charts.estimate import group_estimate
    v = ev._eval(table, expr)
    left = ev.mask(table, rule) & np.isfinite(v) & (v > 0)
    out = []
    for r in rules:
        m = left & ev.mask(table, r["when"])
        left &= ~m
        est = group_estimate(table, expr, m)
        if est is not None:
            out.append((r["name"], est))
    return out


ZOOM_PAD = 0.3
"""Margin left around the values and sources of a zoomed plot, as a share of their span."""


def _zoom(values, sources) -> dict:
    """Axis limits framing group values, their intervals and the reference sources.

    Args:
        values: ``(x, x_half, y, y_half)`` per group.
        sources: ``(x, y)`` per reference source.

    Returns:
        ``x_min``, ``x_max``, ``y_min`` and ``y_max`` as panel settings, or
        an empty dict when there is nothing to frame.
    """
    xs = [v for x, hx, _y, _hy in values for v in (x - 1.6 * hx, x + 1.6 * hx)] + [s[0] for s in sources]
    ys = [v for _x, _hx, y, hy in values for v in (y - 1.6 * hy, y + 1.6 * hy)] + [s[1] for s in sources]
    if len(xs) < 2 or not all(math.isfinite(v) for v in xs + ys):
        return {}
    out = {}
    for axis, vals in (("x", xs), ("y", ys)):
        lo, hi = min(vals), max(vals)
        pad = max(hi - lo, abs(hi) * 0.01, 1e-9) * ZOOM_PAD
        out[f"{axis}_min"], out[f"{axis}_max"] = f"{lo - pad:.5g}", f"{hi + pad:.5g}"
    return out


ESTIMATE_LABEL_GROUPS = 6
"""Most groups an estimate panel writes its values beside; with more they would overlap."""


def estimate_panel(ctx: FigureContext, s, num: str, den: str, natural, check: bool = False):
    """The ratio of each sample as one value with its 95% interval, and its caption.

    Args:
        check: Whether a difference between the samples is the finding, so
            the largest difference is added to the figure's checks.
    """
    ratio = ratio_expression(ctx, num, den)
    used = used_particles(s, num, den)
    many = ctx.table is not None and len(ctx.table.samples()) > ESTIMATE_LABEL_GROUPS
    panel = figure_panel("estimate", f"{num}/{den} by sample", value=ratio, group_by="sample",
                         filter=used, x_label=ratio_label(ctx, num, den), annotate=not many,
                         **ratio_lines(natural, "x"))
    caption = (f"Each sample's {num}/{den} as the ratio of its summed counts, with its 95% "
               "interval. Large, well-counted particles decide this value, so it is steadier "
               "than the median of the particles' own ratios (open diamond), which many small, "
               "noisy particles pull. Open circles are the replicates of a sample, each on its "
               "own. Samples whose intervals stand clear of each other differ"
               + (", and the dashed line is the natural abundance ratio." if natural else "."))
    if ctx.table is None:
        return panel, caption
    try:
        rows = ev.pooled(ctx.table, ratio, used)
    except Exception:
        rows = []
    if not rows:
        return panel, caption
    from results.figure_builder.core.estimates import difference, fmt_pm
    caption += (" Measured: " + "; ".join(f"{n} {fmt_pm(e.value, e.half)} ({e.n:,} particles)"
                                           for n, e in rows) + ".")
    if len(rows) >= 2:
        (na, ea), (nb, eb) = max(((a, b) for i, a in enumerate(rows) for b in rows[i + 1:]),
                                 key=lambda pair: abs(pair[0][1].value - pair[1][1].value))
        z, p = difference(ea, eb)
        if math.isfinite(z):
            gap = ea.value / eb.value - 1 if eb.value else math.nan
            caption += (f" The largest difference, {na} against {nb}, is {gap:+.1%} "
                        f"(z = {z:.2f}, {ev.p_text(p)}).")
            if check:
                ctx.checks.add(p < 0.05, "the samples' pooled ratios "
                               + ("differ" if p < 0.05 else "do not differ")
                               + f": {na} {fmt_pm(ea.value, ea.half)} against {nb} "
                                 f"{fmt_pm(eb.value, eb.half)} ({ev.p_text(p)})")
    return panel, caption
