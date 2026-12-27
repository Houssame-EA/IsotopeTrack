"""The panels that many figures share, with their captions."""

from __future__ import annotations

import math

import numpy as np

from results.insights import evidence as ev
from results.insights.figures.context import (
    FigureContext,
    count_text,
    expression_of,
    limit_line,
    quantity_name,
)

SHARE_NOTE = " Each bar is labelled with its share and carries its 95% Wilson interval."
"""Sentence closing the caption of a panel of shares."""

WITH_COLOR = "#c2410c"
WITHOUT_COLOR = "#64748b"


def figure_panel(kind: str, title: str, **settings) -> dict:
    """One panel's settings, before it is given a place on the page.

    Legends go below the plot and reference lines are named in them, so
    nothing is written over the data. Combination charts slant their long
    labels so they do not run into each other.
    """
    if kind == "combinations" and not settings.get("horizontal"):
        settings.setdefault("xtick_rotation", 45)
    return {"kind": kind, "title": title, "legend_loc": "below", "marks_in_legend": True,
            **settings}


def histogram_panel(ctx: FigureContext, prefix: str, label: str, title: str = "", **extra) -> dict:
    """Histogram of one element in one quantity, with its detection limit marked.

    All particles are pooled; pass ``group_by`` in *extra* to split them.
    """
    name = quantity_name(prefix)
    return figure_panel("histogram", title or f"{label} {name}", value=expression_of(prefix, label),
                        log_x=True, bins=40, x_label=f"{label} {name}",
                        **limit_line(ctx, prefix, label), **extra)


def with_and_without(label: str, other: str) -> dict:
    """Grouping rules splitting particles by whether they carry *other*."""
    return {"group_by": "rules", "show_other": False, "rules": [
        {"name": f"with {other}", "when": f"{other} > 0", "color": WITH_COLOR},
        {"name": f"without {other}", "when": f"{other} == 0", "color": WITHOUT_COLOR},
    ]}


def detail_of(s, label: str, default: str = "") -> str:
    """Return one of a finding's numbers by its label, or *default*."""
    for key, value in s.details or ():
        if str(key) == label:
            return str(value)
    return default


def significance_settings(groups: int, log_values: bool = True) -> dict:
    """Significance test settings for a panel comparing *groups* groups.

    Two groups get Welch's t-test, the form of Student's t-test that does not
    assume equal variances, with the p-value printed. Three or four groups get
    Welch's t-test on every pair with Holm's correction, shown as stars. More
    groups get a one-way ANOVA, so the panel is not buried in brackets. With
    *log_values* the test runs on log10 values, because particle signals,
    masses and sizes are close to log-normal. Each replicate's median is
    marked, and when every group is replicated the test runs on those
    medians, one value per replicate, instead of on every particle.
    """
    if groups < 2:
        return {}
    base = {"test_log": bool(log_values), "rep_medians": True, "test_unit": "replicates"}
    if groups == 2:
        return {**base, "test": "welch", "pairs": "all", "p_format": "p"}
    if groups <= 4:
        return {**base, "test": "welch", "pairs": "all", "correction": "holm",
                "p_format": "stars"}
    return {**base, "test": "anova"}


def significance_sentence(groups: int, what: str, log_values: bool = True) -> str:
    """One sentence naming the test a panel shows and how to read it."""
    if groups < 2:
        return ""
    on = f"log10 {what}" if log_values else what
    if groups == 2:
        test = f"Welch's t-test on {on} gives the p-value shown"
    elif groups <= 4:
        test = (f"Brackets give Welch's t-test on {on} for each pair, Holm-corrected "
                "(* p < 0.05, ** p < 0.01, *** p < 0.001, ns not significant)")
    else:
        test = f"The p-value is a one-way ANOVA on {on}"
    return (f" {test}. White diamonds mark each replicate's median; when every group has two "
            "or more replicates the test uses those medians, one value per replicate, otherwise "
            "it counts every particle, and then with thousands of particles even a small shift "
            "is significant, so the size of the difference matters as much as p.")


def _crust_known(minor: str, major: str) -> bool:
    """Whether the upper crust gives a ratio for *minor* to *major*."""
    from results.figure_builder.core.references import crust_ratio
    try:
        crust_ratio(minor, major)
    except ValueError:
        return False
    return True


def can_check(ctx: FigureContext, major: str, minor: str) -> bool:
    """Whether a detectability check of *minor* in *major* particles can be drawn.

    It needs element masses, a calibrated mass detection limit for the minor
    element and an upper-crust value for both elements.
    """
    return ("mass" in ctx.quantities and ("mass", minor) in ctx.limits and bool(major)
            and major != minor and _crust_known(minor, major))


def detection_box(ctx: FigureContext, major: str, minor: str, title: str, **grouping) -> dict:
    """Box plot of the major element's mass with the mass needed to see *minor*."""
    return figure_panel("box", title, value=f"mass:{major}", log_y=True, ptl_minor=minor,
                        y_label=f"{major} mass (fg)", **grouping)


def detection_caption(major: str, minor: str) -> str:
    """Sentence explaining a detectability panel."""
    return (f"The dashed line is the {major} mass a particle needs before {minor}, present at the "
            f"upper-crust {minor}:{major} ratio, would clear its detection limit. Particles below "
            f"it may hold {minor} unseen, so a missing {minor} there says nothing.")


def strip_panel(ctx: FigureContext, el: str, title: str, by: str = "sample") -> dict:
    """Every particle as a dot per sample, coloured by its element combination."""
    prefix = "mass" if "mass" in ctx.quantities else "counts"
    return figure_panel("strip", title, value=expression_of(prefix, el), group_by=by, log_y=True,
                        strip_horizontal=True, strip_color="combination", strip_size="n_elements",
                        strip_summary="median_iqr", top_n=5, marker_size=10, alpha=0.6,
                        x_label=f"{el} {quantity_name(prefix)}")


def strip_caption(el: str) -> str:
    """Sentence explaining a bubble dot plot."""
    return (f"Every {el} particle as a dot, coloured by the elements found with it and larger "
            "when it carries more elements; the bar marks the median and quartiles.")


def minerals_for(elements) -> list[str]:
    """Reference minerals holding at least two of *elements*, for a ternary."""
    from results.figure_builder.core import references as R
    try:
        symbols = [R.symbol_of(e) for e in elements]
    except ValueError:
        return []
    out = []
    for name, formula in R.minerals().items():
        try:
            atoms = R.parse_formula(formula)
        except ValueError:
            continue
        if sum(1 for sym in symbols if atoms.get(sym)) >= 2:
            out.append(name)
    return out[:6]


def size_box(ctx: FigureContext, value: str, title: str, y_label: str, rule: str = "",
             log_y: bool = True) -> dict:
    """Box plot of *value* in small, medium and large particles."""
    return figure_panel("box", title, value=value, group_by="size", log_y=log_y, filter=rule,
                        y_label=y_label, show_other=False)


def size_sentence(ctx: FigureContext, value: str, what: str, rule: str = "") -> str:
    """Measured medians by size class and whether they differ, adding a check."""
    if ctx.table is None:
        return ""
    rows = [r for r in ev.by_size(ctx.table, value, rule) if r[2] >= 5]
    if len(rows) < 2:
        return ""
    import warnings

    from scipy import stats
    v = ev._eval(ctx.table, value)
    samples = [v[m & np.isfinite(v) & (v > 0)] for _n, m in ev.size_classes(ctx.table, rule)]
    samples = [x for x in samples if x.size >= 5]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        try:
            p = float(stats.kruskal(*samples).pvalue) if len(samples) >= 2 else math.nan
        except ValueError:
            p = math.nan
    lo, hi = min(r[1] for r in rows), max(r[1] for r in rows)
    spread = hi / lo - 1 if lo > 0 else math.nan
    steady = not (p < 0.05 and spread > 0.10)
    ctx.checks.add(steady, f"{what} {'holds' if steady else 'changes'} across particle sizes "
                           f"(medians {', '.join(ev.fmt(r[1]) for r in rows)} from small to large, "
                           f"Kruskal-Wallis {ev.p_text(p)})")
    return (" Measured medians: " + "; ".join(f"{n} {ev.fmt(m)} ({k:,})" for n, m, k in rows) + ".")


def size_caption(what: str) -> str:
    """Sentence explaining a size-class panel."""
    return (f"{what} in small, medium and large particles, each a third of the particles by total "
            "mass. A value that holds across the three is a property of the particles; one that "
            "changes with size points to a coating or core, or to minor elements falling below "
            "their detection limit in small particles.")


def coincidence_sentence(ctx: FigureContext, a: str, b: str) -> str:
    """Co-detections against chance coincidence of two particles, adding a check."""
    if ctx.table is None:
        return ""
    c = ev.coincidence(ctx.table, a, b)
    if c is None or c["observed"] == 0:
        return ""
    share = c["expected"] / c["observed"]
    ok = share <= ev.COINCIDENCE_SHARE
    expected = count_text(c["expected"])
    ctx.checks.add(ok, f"{c['observed']:,} particles carry both {a} and {b}, against "
                       f"{expected} expected from two particles arriving together by chance"
                       + ("" if ok else
                          f", so up to {min(share, 1.0):.0%} of the pairings may be coincidences"))
    return (f" From the particle rate and event duration, chance coincidence of a {a} and a {b} "
            f"particle would give {expected} co-detections; {c['observed']:,} are seen.")
