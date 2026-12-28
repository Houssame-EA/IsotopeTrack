"""The figures about the particles: what they are made of, their sizes, rare and large ones."""

from __future__ import annotations

import numpy as np

from results.insights import evidence as ev
from results.insights.figures.context import (
    FigureContext,
    amount_label,
    amount_of,
    count_text,
    limit_line,
    limit_value,
    quantity_name,
    unit_of,
)
from results.insights.figures.group_rows import group_names
from results.insights.figures.panels import (
    SHARE_NOTE,
    can_check,
    coincidence_sentence,
    detection_box,
    detection_caption,
    figure_panel,
    histogram_panel,
    minerals_for,
    significance_sentence,
    significance_settings,
    size_box,
    size_caption,
    size_sentence,
    with_and_without,
)
from results.insights.figures.samples import share_size_sentence

MATRIX_ELEMENTS = 8
"""Most elements shown in a matrix about two elements: the two and their closest company."""

MOST_SHOWN = 12
"""Most elements shown in a matrix about all elements."""


def _company(ctx: FigureContext, focus, limit: int = MATRIX_ELEMENTS) -> str:
    """The elements most often found in the particles carrying the *focus* elements.

    A matrix of every measured isotope is unreadable and mostly empty; the
    ones that matter to a finding about two elements are those two and what
    travels with them. Without a focus, the elements found most often come back.

    Returns:
        A comma-separated list for a panel's ``isotopes``, the focus elements
        first, or an empty string (every isotope) when the particles are
        unknown or there are no more than *limit* isotopes anyway.
    """
    table = ctx.table
    labels = list(getattr(table, "labels", None) or ())
    if table is None or len(labels) <= limit:
        return ""
    focus = [f for f in focus if f in labels]
    held = np.full(len(table), not focus)
    for f in focus:
        held |= ev._eval(table, f) > 0
    counts = {lab: int(np.sum(held & (ev._eval(table, lab) > 0))) for lab in labels
              if lab not in focus}
    ranked = sorted((lab for lab, n in counts.items() if n > 0), key=lambda lab: -counts[lab])
    return ", ".join(focus + ranked[:max(0, limit - len(focus))])


def cooccurrence_story(s, ctx):
    rare, common = s.elements[0], s.elements[1]
    together = s.explain_key == "cooccurrence_with"
    company = _company(ctx, (rare, common))
    measured = ""
    if ctx.table is not None:
        ind = ev.independence(ctx.table, rare, common)
        if ind is not None:
            measured = (f" Measured: {ind['observed']:,} particles carry both, against "
                        f"{count_text(ind['expected'])} if the two were found independently.")
    story = [
        (figure_panel("combinations", f"Combinations in particles with {rare}", top_n=10,
                      filter=f"{rare} > 0"),
         f"{rare} and {common} "
         + ("share particles far more often than chance would give."
            if together else "are found in separate particles far more often than chance "
                             "would give.") + measured
         + (coincidence_sentence(ctx, rare, common) if together else "")),
        (figure_panel("cooccurrence", "How often elements share particles", cooc_mode="conditional",
                      **({"isotopes": company} if company else {})),
         "Each cell is the share of the row element's particles that also carry the column "
         "element; only presence counts here, not amount."
         + (f" Shown for {rare}, {common} and the elements most often found with them."
            if company else "")),
        (figure_panel("histogram", f"{rare} with and without {common}", value=amount_of(ctx, rare),
                      log_x=True, bins=40, x_label=amount_label(ctx, rare), hist_percent=True,
                      **with_and_without(rare, common)),
         f"{rare} particles with and without {common}, by {quantity_name(unit_of(ctx))}, each as a "
         "share of its own group."),
        (figure_panel("bar", f"{rare} particles carrying {common}, by size", value=common,
                      agg="detect_pct", group_by="size", filter=f"{rare} > 0",
                      y_label=f"With {common} (%)", error="ci95", bar_values=True),
         size_caption(f"How often {rare} particles carry {common}") + SHARE_NOTE
         + share_size_sentence(ctx, common, f"{rare} > 0")),
        (histogram_panel(ctx, unit_of(ctx), rare,
                         f"{rare} {quantity_name(unit_of(ctx))} and detection limit"),
         f"If {rare} is only detectable in large particles, it will seem to avoid elements "
         "found in small ones; the dashed line shows how close it sits to its threshold."),
    ]
    if not together and can_check(ctx, common, rare):
        story.insert(4, (detection_box(ctx, common, rare, f"Could {rare} be seen in {common} particles?",
                                       **with_and_without(common, rare)),
                         detection_caption(common, rare) + f" If the {common} particles without "
                         f"{rare} sit mostly below the line, the two may not truly avoid each other."))
    if not together:
        by_size = next(i for i, (p, _c) in enumerate(story) if p.get("agg") == "detect_pct")
        story.insert(1, story.pop(by_size))
    return story


def rare_story(s, ctx):
    el = s.elements[0]
    measured = ""
    if ctx.table is not None:
        t = ev._eval(ctx.table, "time")
        has = ev._eval(ctx.table, el) > 0
        samples = ctx.table.column("replicate")
        spans = []
        for r in dict.fromkeys(samples.tolist()):
            m = samples == r
            tt = t[m & np.isfinite(t)]
            ht = t[m & has & np.isfinite(t)]
            if tt.size >= 2 and ht.size >= 3 and np.ptp(tt) > 0:
                spans.append(float(np.ptp(ht) / np.ptp(tt)))
        n = int(has.sum())
        if n:
            measured = f" Measured: {n:,} particles carry {el}."
        if spans:
            spread = float(np.median(spans))
            ctx.checks.add(spread >= 0.5, f"{el} particles arrive over {spread:.0%} of the run"
                           + ("" if spread >= 0.5 else ", bunched in time, which points to "
                              "one contamination event"))
    story = [
        (figure_panel("combinations", f"Particles with {el}", top_n=10, filter=f"{el} > 0"),
         f"Only a few particles carry {el}; these are the element combinations they come in."
         + measured),
        (figure_panel("strip", f"{el} in each particle", value=amount_of(ctx, el), log_y=True,
                      y_label=amount_label(ctx, el), **limit_line(ctx, unit_of(ctx), el)),
         f"Each dot is one {el} particle; the dashed line is the detection limit."),
        (figure_panel("timeline", f"When {el} particles arrive", time_mode="signal",
                      value=amount_of(ctx, el), log_y=True, filter=f"{el} > 0"),
         "Particles arriving together in time point to one contamination event; spread "
         "evenly, they belong to the sample."),
    ]
    if len(s.elements) > 1:
        other = s.elements[1]
        story.insert(2, (figure_panel("scatter", f"{el} against {other}", x=amount_of(ctx, other),
                                      y=amount_of(ctx, el), log_x=True, log_y=True, filter=f"{el} > 0",
                                      x_label=amount_label(ctx, other), y_label=amount_label(ctx, el)),
                         f"{el} with {s.elements[1]}, the element it usually comes with."
                         + coincidence_sentence(ctx, el, other)))
    return story


def distribution_story(s, ctx):
    el = s.elements[0]
    story = []
    lead = {
        "quality": f"The {el} distribution piles up at its lowest values, so part of the "
                   "population likely continues below the detection limit (dashed line).",
        "distribution_two": f"The {el} signal splits into two populations of particles.",
    }.get(s.explain_key, f"{el} varies widely from particle to particle.")
    unit = unit_of(ctx)
    limit = limit_value(ctx, unit, el)
    if ctx.table is not None:
        v = ev.values(ctx.table, amount_of(ctx, el))
        if v.size >= 10:
            q1, med, q3 = np.percentile(v, [25, 50, 75])
            lead += (f" Measured: median {med:.3g}, interquartile range {q1:.3g}–{q3:.3g} "
                     f"{quantity_name(unit).split(' ')[-1].strip('()')}, {v.size:,} particles.")
            share = ev.near_limit(v, limit)
            if share is not None:
                ctx.checks.add(share < 0.25, f"{share:.0%} of particles sit within twice the "
                                             "detection limit"
                                             + ("" if share < 0.25 else ", so the distribution is "
                                                "cut by the limit"))
    story.append((histogram_panel(ctx, unit, el), lead))
    story.append((figure_panel("ecdf", f"{el} cumulative distribution", value=amount_of(ctx, el),
                               log_x=True, x_label=amount_label(ctx, el), **limit_line(ctx, unit, el)),
                  "The cumulative curve shows what share of particles sits close to the "
                  "detection limit; a curve that starts steeply at the threshold means "
                  "the population continues below it."))
    if ctx.multi_sample:
        story.append((figure_panel("violin", f"{el} {quantity_name(unit)} in each group",
                                   value=amount_of(ctx, el), group_by="sample", log_y=True,
                                   y_label=amount_label(ctx, el), filter=f"{el} > 0",
                                   **limit_line(ctx, unit, el), **significance_settings(len(group_names(ctx)))),
                      "Each group's spread side by side: the white dot is the median and the "
                      "dark bar the interquartile range, so a shift between groups reads "
                      "directly." + significance_sentence(len(group_names(ctx)), f"the {el} amounts")))
        if limit is not None and ctx.limits.get((unit, el)):
            near = f"{amount_of(ctx, el)} < {2 * limit:.6g}"
            story.append((figure_panel("bar", f"{el} particles near the detection limit",
                                       value=near, agg="detect_pct", group_by="sample",
                                       filter=f"{el} > 0", y_label="Within 2× the limit (%)",
                                       error="ci95", bar_values=True),
                          f"The share of each group's {el} particles that sit within twice the "
                          "detection limit. A large share means part of that group's population "
                          "is likely cut off below the limit, so its median is biased upward "
                          "and a difference between groups may partly come from detection."))
    return story


def size_trend_story(s, ctx):
    figure_panels = s.config.get("panels") or []
    y = figure_panels[0].get("y", "") if figure_panels else ""
    el = y.split(":", 1)[-1].split("/")[0].strip() if y else ""
    story = [
        (figure_panel("scatter", f"{el} share against particle mass", x="total", y=y, log_x=True,
                      trend="median", filter="n_elements >= 2", x_label="Particle mass (fg)",
                      y_label=f"{el} mass fraction", marker_size=10),
         f"The {el} share of each multi-element particle changes with the particle's mass."),
        (size_box(ctx, y, f"{el} mass fraction by particle size", f"{el} mass fraction",
                  "n_elements >= 2", log_y=False),
         size_caption(f"The {el} share")
         + (size_sentence(ctx, y, f"the {el} share", "n_elements >= 2") if y else "")),
        (figure_panel("histogram", "Particle mass", value="total", log_x=True, bins=40,
                      x_label="Particle mass (fg)"),
         "The range of particle masses; a share falling with size fits a coating or shell, "
         "a rising share fits a core."),
    ]
    if el:
        story.append((histogram_panel(ctx, "mass" if "mass" in ctx.quantities else "counts", el),
                      "Small particles near the detection limit (dashed line) lose their minor "
                      "elements first, which can mimic the same trend."))
    return story


def composition_story(s, ctx):
    els = list(s.elements)
    picked = {"isotopes": ", ".join(els)} if els else {}
    measured = ""
    if ctx.table is not None and len(ctx.table) and ctx.table.labels:
        labels = list(ctx.table.labels)
        detected = np.column_stack([ev._eval(ctx.table, lab) > 0 for lab in labels])
        rows, counts = np.unique(detected, axis=0, return_counts=True)
        n = len(ctx.table)
        order = np.argsort(-counts)[:3]
        keys = [(" + ".join(lab for lab, on in zip(labels, rows[i]) if on), int(counts[i]))
                for i in order]
        if keys:
            measured = (" Measured: the three most common are "
                        + "; ".join(f"{k or 'none'} {v / n:.0%}" for k, v in keys) + ".")
    story = [
        (figure_panel("combinations", "Most common element combinations", top_n=10),
         "The particle types that dominate, each defined by the set of elements detected in "
         "it." + measured),
        (figure_panel("composition", "Average composition", other_pct=1.0, **picked),
         "The average make-up of the particles; elements holding under 1% are stacked "
         "together as Others."),
        (figure_panel("combinations", "Element combinations by particle size", top_n=6,
                      group_by="size", show_other=False),
         size_caption("The particle types")),
    ]
    if len(els) == 3:
        refs = minerals_for(els) if "moles" in ctx.quantities else []
        if refs:
            story.append((figure_panel("ternary", f"{els[0]}–{els[1]}–{els[2]} (moles)",
                                       a=f"moles:{els[0]}", b=f"moles:{els[1]}", c=f"moles:{els[2]}",
                                       tern_refs=", ".join(refs + ["upper crust"]), legend_loc="ternary"),
                          "One tight cluster means one composition; points along a line between "
                          "corners mean mixing. Open symbols mark ideal mineral formulas and the "
                          "upper crust, for orientation: real minerals vary."))
        else:
            story.append((figure_panel("ternary", f"{els[0]}–{els[1]}–{els[2]}", a=els[0], b=els[1],
                                       c=els[2], legend_loc="ternary"),
                          "One tight cluster means one composition; points along a line between "
                          "corners mean mixing."))
    else:
        story.append((figure_panel("cooccurrence", "How often elements share particles",
                                   cooc_mode="joint", isotopes=_company(ctx, tuple(els), MOST_SHOWN)),
                      "Elements that often share particles belong to the same particle type."
                      + (f" The {MOST_SHOWN} elements found most often are shown."
                         if ctx.table is not None and len(ctx.table.labels) > MOST_SHOWN else "")))
    if "mass" in ctx.quantities:
        story.append((figure_panel("pie", "Main element and its companions", pie_mode="sunburst",
                                   top_n=6, sun_outer=4),
                      "Inside: each particle's main element by mass; outside: what it comes with. "
                      "Which elements are detected depends on each element's detection limit, so "
                      "small particles may appear to lack their minor elements."))
    else:
        story.append((figure_panel("pie", "Particle types", pie_mode="combinations", top_n=8),
                      "Which elements are detected depends on each element's detection limit, so "
                      "small particles may appear to lack their minor elements."))
    return story


def outlier_story(s, ctx):
    els = list(s.elements) or [str(s.config.get("highlight_element", ""))]
    el = els[0]
    unit = unit_of(ctx)
    measured = ""
    if ctx.table is not None:
        v = ev.values(ctx.table, amount_of(ctx, el))
        if v.size >= 20:
            lv = np.log10(v)
            q1, q3 = np.percentile(lv, [25, 75])
            far = int(np.sum(lv > q3 + 3 * (q3 - q1)))
            measured = (f" Measured: {far:,} of {v.size:,} particles lie more than three "
                        "interquartile ranges above the upper quartile on log values.")
    story = [
        (figure_panel("strip", f"{el} in each particle", value=amount_of(ctx, el), log_y=True,
                      y_label=amount_label(ctx, el), **limit_line(ctx, unit, el)),
         f"A few particles carry far more {el} than the rest." + measured),
        (histogram_panel(ctx, unit, el),
         "On log values, these particles sit far above the upper quartile of the "
         "distribution."),
    ]
    if len(els) > 1:
        story.append((figure_panel("scatter", f"{els[0]} against {els[1]}", x=amount_of(ctx, els[1]),
                                   y=amount_of(ctx, els[0]), log_x=True, log_y=True,
                                   x_label=amount_label(ctx, els[1]),
                                   y_label=amount_label(ctx, els[0]), marker_size=10),
                      "Being extreme in two elements at once is unlikely to be chance."))
    story.append((figure_panel("timeline", f"When large {el} particles arrive", time_mode="signal",
                               value=amount_of(ctx, el), log_y=True),
                  "Two particles arriving together can look like one large particle."))
    return story
