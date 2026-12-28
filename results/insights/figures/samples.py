"""The figures that compare samples: amounts, replicates, a signature, a series, changes in time."""

from __future__ import annotations

import math

import numpy as np

from results.insights import evidence as ev
from results.insights.figures.context import (
    KINDS,
    FigureContext,
    amount_label,
    amount_of,
    limit_line,
    limit_value,
    quantity_name,
    unit_of,
)
from results.insights.figures.layout import caption_height
from results.insights.figures.panels import (
    SHARE_NOTE,
    can_check,
    detail_of,
    detection_box,
    detection_caption,
    figure_panel,
    histogram_panel,
    significance_sentence,
    significance_settings,
    size_caption,
    strip_caption,
    strip_panel,
)
from utils.unit import units


def comparison_story(s, ctx):
    el = s.elements[0]
    fold = detail_of(s, "Fold difference in median")
    tests = significance_settings(ctx.groups)
    unit = unit_of(ctx)
    name = quantity_name(unit)
    kind = KINDS.get(unit, "counts")
    value = amount_of(ctx, el)
    measured = ""
    if ctx.table is not None:
        groups = [(smp, v) for smp, v in ev.by_sample(ctx.table, value) if v.size >= 5]
        if len(groups) >= 2:
            groups.sort(key=lambda g: -np.median(g[1]))
            (hi_name, hi_v), (lo_name, lo_v) = groups[0], groups[-1]
            f, lo, hi = ev.fold_ci(hi_v, lo_v)
            measured = (f" Measured: median {units.text(np.median(hi_v), kind, '.3g')} in {hi_name} against "
                        f"{units.text(np.median(lo_v), kind, '.3g')} in {lo_name}, {f:.2f}× (95% CI "
                        f"{ev.fmt(lo)}–{ev.fmt(hi)}).")
            ctx.checks.add(bool(np.isfinite(lo) and lo > 1), f"{hi_name} against {lo_name}: "
                           + ("the fold difference stays above 1 across its 95% interval"
                              if np.isfinite(lo) and lo > 1 else "the 95% interval of the fold "
                              "difference reaches 1"))
            meds = ev.replicate_medians(ctx.table, value)
            p, method = ev.replicate_test(meds)
            if p is not None:
                ctx.checks.add(p < 0.05, f"{method}: {ev.p_text(p)}")
            else:
                ctx.checks.add(None, "samples not replicated, so the test counts particles")
            limit = limit_value(ctx, unit, el)
            if limit:
                rule = f"{value} >= {limit:.6g}"
                above = [(smp, v) for smp, v in ev.by_sample(ctx.table, value, rule) if v.size >= 5]
                if len(above) >= 2:
                    d = {smp: v for smp, v in above}
                    if hi_name in d and lo_name in d:
                        f2 = float(np.median(d[hi_name]) / np.median(d[lo_name]))
                        ctx.checks.add(f2 > 1.05, f"above the common detection limit "
                                                  f"({units.text(limit, kind, '.3g')}) the difference is {f2:.2f}×")
    story = [
        (figure_panel("box", f"{el} {name} by sample", value=value, group_by="sample",
                      log_y=True, y_label=amount_label(ctx, el), **limit_line(ctx, unit, el), **tests),
         f"The median {el} per particle differs between the samples"
         + (f" by {fold}" if fold else "") + "." + significance_sentence(ctx.groups, name) + measured),
        (histogram_panel(ctx, unit, el, f"{el} {name} by sample", group_by="sample"),
         f"The full {el} distributions; a whole shift means the particles differ in size or "
         "composition, a change on one side only means one population was added or lost."),
        (figure_panel("bar", f"Share of particles with {el}", value=el, agg="detect_pct",
                      group_by="sample", y_label="Particles with it (%)", error="ci95", bar_values=True),
         f"How often {el} is detected at all in each sample; a sample can carry more "
         f"{el} per particle and still have fewer particles with it." + SHARE_NOTE),
        (strip_panel(ctx, el, f"Every {el} particle by sample"), strip_caption(el)
         + " A shift carried by one colour points to one particle type changing."),
    ]
    return story


def replicates_story(s, ctx):
    el = s.elements[0] if s.elements else ""
    if not el:
        return [
            (figure_panel("timeline", "Particles arriving over the run", time_mode="cumulative",
                     group_by="sample"),
             "The replicates collect particles at different rates; each line's slope is that "
             "replicate's particle rate."),
            (figure_panel("timeline", "Particle rate over the run", time_mode="rate", group_by="sample"),
             "A rate that changes during one run points to sample transport, such as a "
             "nebuliser slowly clogging."),
        ]
    unit = unit_of(ctx)
    name = quantity_name(unit)
    kind = KINDS.get(unit, "counts")
    measured = ""
    if ctx.table is not None:
        groups = [(smp, v) for smp, v in ev.by_sample(ctx.table, amount_of(ctx, el)) if v.size >= 5]
        if len(groups) >= 2:
            meds = [np.median(v) for _s, v in groups]
            spread = max(meds) / min(meds) - 1 if min(meds) > 0 else math.nan
            measured = (" Measured medians: " + "; ".join(f"{smp} {units.text(np.median(v), kind, '.3g')}"
                                                           for smp, v in groups)
                        + f", {spread:.0%} apart.")
            ctx.checks.add(bool(spread <= 0.15), f"replicate medians agree within {spread:.0%}"
                           if spread <= 0.15 else f"replicate medians differ by {spread:.0%}")
    return [
        (figure_panel("box", f"{el} {name} by replicate", value=amount_of(ctx, el), group_by="sample",
                      log_y=True, y_label=amount_label(ctx, el), **limit_line(ctx, unit, el)),
         f"{s.title}: the {el} {name} per particle in each replicate." + measured),
        (figure_panel("bar", f"Share of particles with {el}", value=el, agg="detect_pct",
                      group_by="sample", y_label="Particles with it (%)", error="ci95", bar_values=True),
         f"How often each replicate detects {el}; replicates of one sample should agree."
         + SHARE_NOTE),
        (figure_panel("timeline", "Particles arriving over the run", time_mode="cumulative",
                      group_by="sample"),
         "Each line's slope is that replicate's particle rate; a different slope points to "
         "transport or dilution rather than to the particles."),
        (histogram_panel(ctx, unit, el, f"{el} {name} by replicate", group_by="sample"),
         "Replicates should share the shape of the distribution, not only its middle."),
        (strip_panel(ctx, el, f"Every {el} particle by replicate"), strip_caption(el)
         + " Replicates should show the same mix of colours."),
    ]


def signature_story(s, ctx):
    el = s.elements[0]
    measured = ""
    if ctx.table is not None:
        col = ev._eval(ctx.table, el)
        samples = ctx.table.column("sample")
        shares = [(smp, float(np.mean(col[samples == smp] > 0)), int(np.sum(samples == smp)))
                  for smp in ctx.table.samples()]
        shares = [x for x in shares if x[2]]
        if shares:
            measured = " Measured: " + "; ".join(f"{smp} {sh:.1%} of {n:,}" for smp, sh, n in shares) + "."
    story = [
        (figure_panel("bar", f"Share of particles with {el}", value=el, agg="detect_pct",
                      group_by="sample", y_label="Particles with it (%)", error="ci95", bar_values=True),
         f"{el} is found in a much larger share of one sample's particles; Fisher's exact "
         "test on these shares, with the replicates kept apart, made it stand out." + SHARE_NOTE
         + measured),
        (figure_panel("combinations", "Most common element combinations", top_n=10,
                      group_by="sample"),
         f"The particle types in each sample, showing which combinations carry {el}."),
    ]
    unit = unit_of(ctx)
    limit = limit_value(ctx, unit, el)
    near = ""
    if ctx.table is not None and limit:
        share = ev.near_limit(ev.values(ctx.table, amount_of(ctx, el)), limit)
        if share is not None:
            near = f" Measured: {share:.0%} of the {el} particles sit within twice the limit."
            ctx.checks.add(share < 0.5, f"{share:.0%} of {el} particles sit within twice the "
                                        "detection limit"
                                        + ("" if share < 0.5 else ", so a sample with smaller "
                                           f"{el} particles may simply detect fewer"))
    story.append((histogram_panel(ctx, unit, el, f"{el} {quantity_name(unit)} and detection limit"),
                  f"{el} particles against the detection limit (dashed line); if most "
                  "sit close to it, the sample with fewer may simply have smaller "
                  f"{el} particles that fall below it." + near))
    host = ctx.main
    if can_check(ctx, host, el):
        story.append((detection_box(ctx, host, el, f"Could {el} be seen in {host} particles?",
                                    group_by="sample"),
                      detection_caption(host, el) + f" A sample whose {host} particles mostly sit "
                      f"below the line cannot show whether they carry {el}."))
    story.append((figure_panel("bar", f"Share with {el} by particle size", value=el, agg="detect_pct",
                               group_by="size", y_label="Particles with it (%)", error="ci95", bar_values=True),
                  size_caption(f"How often {el} is detected") + SHARE_NOTE
                  + share_size_sentence(ctx, el)))
    return story


def share_size_sentence(ctx: FigureContext, el: str, rule: str = "") -> str:
    """Measured detected share by size class, adding a check on its trend."""
    if ctx.table is None:
        return ""
    rows = [r for r in ev.detected_share_by_size(ctx.table, el, rule) if r[2] >= 10]
    if len(rows) < 3:
        return ""
    rising = rows[-1][1] > 2 * max(rows[0][1], 1e-9) and rows[-1][1] - rows[0][1] > 0.05
    ctx.checks.add(not rising, f"{el} is detected in {', '.join(f'{r[1]:.0%}' for r in rows)} of "
                               "small, medium and large particles"
                               + (", so detection depends on particle size" if rising else ""))
    return (" Measured: " + "; ".join(f"{n} {sh:.0%} of {k:,}" for n, sh, k in rows) + ".")


def series_story(s, ctx):
    from results.insights.series import series_panels
    order = (getattr(s, "facts", None) or {}).get("order") or []
    along = (f" The order, read from the number in the sample names, is {' → '.join(order)}."
             if order else "")
    story = series_panels(order)
    panel, caption = story[0]
    return [(dict(panel), caption + along)] + [(dict(p), c) for p, c in story[1:]]


def series_layout(caption: str) -> tuple[list[list[float]], list[float], float, float]:
    """Place the series page's two bar charts and its map above the legend.

    Returns:
        ``(panel_rects, caption_rect, width, height)`` as :func:`~results.insights.figures.layout.story_layout`.
    """
    from results.insights.series import PAGE, page_rects
    return page_rects(caption_height(caption, PAGE[0]))


def time_story(s, ctx):
    lead = ""
    for p in s.config.get("panels") or []:
        lead = p.get("value") or lead
    measured = ""
    if ctx.table is not None:
        t = ev._eval(ctx.table, "time")
        reps = ctx.table.column("replicate")
        changes = []
        for r in dict.fromkeys(reps.tolist()):
            tt = np.sort(t[(reps == r) & np.isfinite(t)])
            if tt.size >= 30 and np.ptp(tt) > 0:
                edges = np.linspace(tt[0], tt[-1], 4)
                first = np.sum(tt < edges[1]) / (edges[1] - edges[0])
                last = np.sum(tt >= edges[2]) / (edges[3] - edges[2])
                if first > 0:
                    changes.append((r, round(last / first - 1, 2) + 0.0))
        if changes:
            measured = (" Measured change in rate from the first to the last third of the run: "
                        + "; ".join(f"{r} {c:+.0%}" for r, c in changes) + ".")
            worst = max(abs(c) for _r, c in changes)
            ctx.checks.add(worst <= 0.2, f"particle rate changes by up to {worst:.0%} during a run")
    story = [
        (figure_panel("timeline", "Particle rate over the run", time_mode="rate"),
         "The particle arrival rate or signal changes during the run instead of staying "
         "steady." + measured),
        (figure_panel("timeline", "Particles arriving over the run", time_mode="cumulative"),
         "Particles counted as they arrive; a straight line would mean a steady rate, so a "
         "bend shows when it changed."),
    ]
    if lead:
        story += [
            (figure_panel("timeline", f"{lead} signal over the run", time_mode="signal", value=lead,
                          log_y=True),
             "A steady trend in several elements points to instrument sensitivity; in one "
             "element only, to the particles themselves."),
            (histogram_panel(ctx, "counts", lead, f"{lead} counts and detection limit"),
             "A falling signal pushes more particles below the detection limit (dashed "
             "line), which also lowers the rate."),
        ]
    return story
