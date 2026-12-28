"""The figures about two elements with a fixed ratio, or with two ratios."""

from __future__ import annotations

import numpy as np

from results.insights import evidence as ev
from results.insights.figures.context import (
    DENSE_PARTICLES,
    FigureContext,
    count_text,
    expression_of,
    unit_of,
)
from results.insights.figures.panels import (
    SHARE_NOTE,
    coincidence_sentence,
    detail_of,
    figure_panel,
    histogram_panel,
    size_box,
    size_caption,
    size_sentence,
)
from results.insights.searches.ratio_split import (
    RATIO_SPLIT_MIN_FOLD,
    ratio_split_panel,
    ratio_split_rules,
)


def stoichiometry_story(s, ctx):
    a, b = s.elements[0], s.elements[1]
    prefix = "moles" if "moles" in ctx.quantities else "counts"
    ratio = f"{expression_of(prefix, a)} / {expression_of(prefix, b)}"
    total = f"{expression_of(prefix, a)} + {expression_of(prefix, b)}"
    unit = "moles" if prefix == "moles" else "counts"
    value = detail_of(s, "Ratio")
    simple = detail_of(s, "Closest simple ratio")
    both = f"{a} > 0 and {b} > 0"
    measured = ""
    if ctx.table is not None:
        r = ev.values(ctx.table, ratio, both)
        if r.size >= 10:
            q1, med, q3 = np.percentile(r, [25, 50, 75])
            measured = (f" Measured: median {a}/{b} {med:.3g}, interquartile range "
                        f"{q1:.3g}–{q3:.3g}, over {r.size:,} particles.")
    story = [
        (figure_panel("scatter", f"{a} against {b} ({unit})", x=expression_of(prefix, b), y=expression_of(prefix, a),
                      log_x=True, log_y=True, show_fit=True, marker_size=10),
         f"{a} and {b} keep a fixed ratio in every particle that carries both"
         + (f", {value}" if value else "") + "." + measured + coincidence_sentence(ctx, a, b)),
        (figure_panel("histogram", f"{a}/{b} in each particle", value=ratio, log_x=True, bins=60,
                      filter=both, trim_pct=99.5, x_label=f"{a}/{b} ({unit})"),
         "The ratio of each particle; one narrow peak means a fixed composition, far narrower "
         "than if the two elements varied independently."),
        (figure_panel("scatter", "Ratio against particle amount", x=total, y=ratio, log_x=True,
                      log_y=True, trend="median", x_label=f"{a} + {b} ({unit})", y_label=f"{a}/{b}",
                      marker_size=10),
         "A flat running median means one compound from small to large particles"
         + (f", close to {simple}" if simple and simple.startswith(("1", "2", "3", "4"))
            else "") + "."),
        (size_box(ctx, ratio, f"{a}/{b} by particle size", f"{a}/{b} ({unit})", both),
         size_caption(f"The {a}/{b} ratio") + size_sentence(ctx, ratio, f"the {a}/{b} ratio", both)),
        (histogram_panel(ctx, unit_of(ctx), a),
         f"{a} particles against the detection limit (dashed line); ratios of particles "
         "close to it are the least precise."),
    ]
    return story


SAME_RATIO = 1.5
"""Largest factor between two samples' ratios for them to count as the same ratio."""


def ratio_split_story(s, ctx):
    a, b, c = s.elements[0], s.elements[1], s.elements[2]
    ratio = f"{a} / {b}"
    both = f"{a} > 0 and {b} > 0"
    with_c, without_c = f"{both} and {c} > 0", f"{both} and {c} == 0"
    split = ratio_split_rules(c)
    first = shape = meaning = size = ""
    if ctx.table is not None:
        rw, rwo = ev.values(ctx.table, ratio, with_c), ev.values(ctx.table, ratio, without_c)
        if rw.size >= 5 and rwo.size >= 5:
            mw, mwo = float(np.median(rw)), float(np.median(rwo))
            fold = max(mw, mwo) / max(min(mw, mwo), 1e-12)
            pooled = float(np.mean(np.concatenate([rw, rwo])))
            nb_w, nb_wo = ev.values(ctx.table, b, with_c), ev.values(ctx.table, b, without_c)
            first = (f" Measured: median {a}/{b} {mwo:.3g} without {c} and {mw:.3g} with it; a "
                     f"single mean over all particles ({pooled:.3g}) sits between the two and "
                     "describes neither.")
            try:
                from scipy import stats as _st
                p = float(_st.mannwhitneyu(rw, rwo).pvalue)
            except ValueError:
                p = float("nan")
            shape = (f" Measured: median {a}/{b} {mwo:.3g} without {c} ({rwo.size:,} particles) "
                     f"against {mw:.3g} with it ({rw.size:,}), {fold:.2f}× apart, "
                     f"Mann–Whitney {ev.p_text(p)}.")
            ctx.checks.add(fold >= RATIO_SPLIT_MIN_FOLD,
                           f"the two populations' ratios differ {fold:.2f}×")
            rows = []
            for name, vals in ev.by_sample(ctx.table, ratio, with_c):
                other = dict(ev.by_sample(ctx.table, ratio, without_c)).get(name)
                if vals.size >= 5 and other is not None and other.size >= 5:
                    rows.append((name, float(np.median(other)), float(np.median(vals))))
            if len(rows) >= 2:
                splits = all((r_wo > r_w) == (mwo > mw)
                            and max(r_w, r_wo) / max(min(r_w, r_wo), 1e-12) >= RATIO_SPLIT_MIN_FOLD
                            for _n, r_wo, r_w in rows)
                agree = all(max(col) / max(min(col), 1e-12) <= SAME_RATIO
                            for col in ([r[1] for r in rows], [r[2] for r in rows]))
                listed = "; ".join(f"{n}: {r_wo:.3g} and {r_w:.3g}" for n, r_wo, r_w in rows)
                if splits and agree:
                    ctx.checks.add(True, f"every sample shows the same two ratios ({listed})")
                elif splits:
                    ctx.checks.add(False, "every sample splits the same way, but the two ratios "
                                          f"are not the same from sample to sample ({listed})")
                else:
                    ctx.checks.add(False, f"the split is not seen in every sample ({listed})")
            cw = ev.values(ctx.table, c, with_c)
            if cw.size >= 10 and cw.size == rw.size:
                rho, _pp, k = ev.spearman(cw, rw)
                if k >= 10 and np.isfinite(rho):
                    meaning = f" Measured: ρ = {rho:+.2f} over {k:,} particles."
            if nb_w.size >= 5 and nb_wo.size >= 5:
                bw, bwo = float(np.median(nb_w)), float(np.median(nb_wo))
                small = bw < 0.5 * bwo
                ctx.checks.add(not small, f"particles with {c} are not much smaller in {b} "
                               f"(median {count_text(bw)} against {count_text(bwo)} counts)")
                size = (f" Measured: median {b} {count_text(bw)} counts with {c} against "
                        f"{count_text(bwo)} without it.")
    shares = ""
    if ctx.table is not None:
        rows = [r for r in ev.detected_share_by_size(ctx.table, c, both) if r[2] >= 10]
        if rows:
            shares = (" Measured: " + "; ".join(f"{n} {ev.pct(v)}" for n, v, _k in rows) + ".")
    return [
        (figure_panel(**ratio_split_panel(a, b, c)),
         f"Each particle's {a}/{b} against its {b} signal, in grey without {c} and in colour "
         f"with it. The solid line across each population is its median ratio, with its value "
         f"written at the right; two populations at different heights are two phases, not "
         f"counting noise." + first),
        (figure_panel("histogram", f"{a}/{b} with and without {c}", value=ratio, log_x=True, bins=50,
                      filter=both, x_label=f"{a}/{b} (counts)", hist_percent=True, mark_stats="median",
                      mark_labels=True, **split),
         f"The ratio of the particles with and without {c}, each as a share of its own "
         "population so the smaller one stays visible, with each population's median marked. "
         "Two separate peaks point to two phases; one broad peak shifting with the third "
         "element would point to one phase of variable composition." + shape),
        (figure_panel("scatter", f"{a}/{b} against {c}", x=c, y=ratio, log_x=True, log_y=True,
                      filter=with_c, show_fit=True, show_rho=True, x_label=f"{c} (counts)",
                      y_label=f"{a}/{b}", color=split["rules"][1]["color"], marker_size=12),
         f"Within the particles carrying {c}, {a}/{b} against the {c} signal, with the fitted "
         f"slope and ρ written on the panel. A ratio that moves with {c} points to {c} "
         f"substituting in one structure; a flat ratio points to a separate {c}-bearing phase."
         + meaning),
        (figure_panel("bar", f"Particles carrying {c}, by size", value=c, agg="detect_pct",
                      group_by="size", filter=both, y_label=f"With {c} (%)", error="ci95", bar_values=True,
                      xtick_rotation=15),
         size_caption(f"How often particles carrying {a} and {b} also carry {c}") + SHARE_NOTE
         + shares),
        (figure_panel("histogram", f"{b} signal with and without {c}", value=b, log_x=True, bins=40,
                      filter=both, x_label=f"{b} (counts)", hist_percent=True, **split),
         f"The {b} signal of the two populations. If the particles with {c} sit much lower, "
         f"{c} may go undetected in small particles of the same phase, which would mix them "
         f"into the grey population." + size
         + " Ratios are in counts; calibrate both elements to moles before comparing them with "
           "a formula."),
    ]


def where_most(ctx: FigureContext, x: str, y: str, rule: str, x_label: str, y_label: str):
    """The panel showing where most particles of an X–Y cloud sit, with its caption.

    With :data:`~results.insights.figures.context.DENSE_PARTICLES` particles per group or more, a map of
    particles per cell. With fewer, most cells would hold one or two
    particles and the map would only repeat the scatter, so the particles
    are drawn with the contours of their density instead.
    """
    n = None
    if ctx.table is not None:
        try:
            n = int(ev.mask(ctx.table, rule).sum()) / max(1, ctx.groups)
        except Exception:
            n = None
    if n is not None and n < DENSE_PARTICLES:
        return (figure_panel("contour", "Where most particles sit", x=x, y=y, log_x=True, log_y=True,
                             filter=rule, show_points=True, levels=5, points_size=9,
                             points_alpha=0.7, points_zorder=4,
                             x_label=x_label, y_label=y_label),
                "The same particles with the contours of their density: each contour encloses "
                "a denser part of the cloud, so the innermost one is where most particles sit, "
                "rather than the few at the edges.")
    return (figure_panel("hexbin", "Where most particles sit", x=x, y=y, log_x=True, log_y=True,
                         x_label=x_label, y_label=y_label),
            "The same particles as a density map, showing where most of them sit rather than "
            "the few at the edges.")


CIRCULAR_SHARE = 0.5
"""Share of a particle's amount two elements hold above which size classes slice along them."""


def size_is_circular(ctx: FigureContext, xa: str, xb: str, rule: str) -> float | None:
    """Median share of the particle amount that two plotted elements make up, when it is large.

    Size classes are thirds of each particle's total amount. When the two
    elements of a plot are most of that amount, a size class is a band across
    the plot itself, and a fit inside the band is flat whatever the relation.

    Returns:
        The median share when it reaches :data:`CIRCULAR_SHARE`, else ``None``.
    """
    try:
        total, _unit_name = ev.amount(ctx.table)
        part = ev._eval(ctx.table, xa) + ev._eval(ctx.table, xb)
        m = ev.mask(ctx.table, rule) & np.isfinite(total) & (total > 0) & np.isfinite(part)
        if int(m.sum()) < 10:
            return None
        share = float(np.median(np.clip(part[m] / total[m], 0, 1)))
    except Exception:
        return None
    return share if share >= CIRCULAR_SHARE else None
