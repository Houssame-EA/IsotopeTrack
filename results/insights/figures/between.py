"""What is said about the difference between groups or clusters, measured on the particles."""

from __future__ import annotations

import math

import numpy as np

from results.insights import evidence as ev
from results.insights.figures.context import (
    FigureContext,
    amount_label,
    amount_of,
    expression_of,
)
from results.insights.figures.correlation import correlation_story, interference_story
from results.insights.figures.designs import ISOTOPE_DESIGNS
from results.insights.figures.group_rows import (
    MANY_GROUPS,
    as_ridges,
    for_group,
    group_names,
)
from results.insights.figures.isotope_panels import ratio_expression, used_particles
from results.insights.figures.isotopes import isotope_groups_story
from results.insights.figures.layout import MAX_PANELS
from results.insights.figures.panels import figure_panel
from results.insights.figures.particles import (
    cooccurrence_story,
    distribution_story,
    outlier_story,
    rare_story,
    size_trend_story,
)
from results.insights.figures.ratios import stoichiometry_story
from results.insights.figures.samples import signature_story
from results.insights.figures.types import cluster_word, left_out
from results.particle_reader import take_particles


def _group_values(ctx: FigureContext, expr: str, rule: str, names: list[str]):
    """``(group, values)`` of *expr* among the particles passing *rule*, per group."""
    v = ev._eval(ctx.table, expr)
    m = ev.mask(ctx.table, rule) & np.isfinite(v) & (v > 0)
    col = ctx.table.column("sample")
    return [(n, v[m & (col == n)]) for n in names]


def _medians_between(ctx: FigureContext, expr: str, rule: str, what: str, names: list[str],
                     tolerance: float = 0.10, finding: bool = False) -> str:
    """Compare a value's median between groups, adding a check; return the sentence.

    Args:
        finding: Whether a difference between the groups is what the figure
            reports. The check then passes when the groups differ, instead
            of when they agree.
    """
    import warnings

    from scipy import stats
    groups = [(n, v) for n, v in _group_values(ctx, expr, rule, names) if v.size >= 5]
    if len(groups) < 2:
        return ""
    meds = [(n, float(np.median(v)), v.size) for n, v in groups]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        try:
            p = float(stats.kruskal(*[v for _n, v in groups]).pvalue)
        except ValueError:
            p = math.nan
    lo, hi = min(m for _n, m, _k in meds), max(m for _n, m, _k in meds)
    gap = hi / lo - 1 if lo > 0 else math.nan
    same = not (p < 0.05 and gap > tolerance)
    numbers = (f"({', '.join(f'{n} {m:.3g}' for n, m, _k in meds)}; Kruskal-Wallis "
               f"{ev.p_text(p)})")
    if finding:
        ctx.checks.add(not same, f"{what} "
                       + ("is alike in every group, so the particles' medians do not show the "
                          "difference" if same else "differs between groups, as the finding says")
                       + f" {numbers}")
    else:
        ctx.checks.add(same, f"{what} {'is alike in every group' if same else 'differs between groups'} "
                             f"{numbers}")
    return (f"Between groups, median {what}: "
            + "; ".join(f"{n} {m:.3g} ({k:,} particles)" for n, m, k in meds)
            + (f", {gap:.0%} apart" if math.isfinite(gap) else "") + ".")


def _correlation_between(ctx: FigureContext, a: str, b: str, names: list[str]) -> str:
    """Rank correlation of two elements in each group, adding a check; return the sentence."""
    xa, xb = amount_of(ctx, a), amount_of(ctx, b)
    rule = f"{a} > 0 and {b} > 0"
    col = ctx.table.column("sample")
    va, vb = ev._eval(ctx.table, xa), ev._eval(ctx.table, xb)
    m = ev.mask(ctx.table, rule) & (va > 0) & (vb > 0)
    rows = []
    for n in names:
        g = m & (col == n)
        rho, _p, k = ev.spearman(np.log10(vb[g]), np.log10(va[g])) if g.sum() else (math.nan, 0, 0)
        if math.isfinite(rho):
            rows.append((n, rho, k))
    if len(rows) < 2:
        return ""
    holds = all(np.sign(r) == np.sign(rows[0][1]) and abs(r) >= 0.2 for _n, r, _k in rows)
    ctx.checks.add(holds, f"the correlation {'holds in every group' if holds else 'differs between groups'} "
                          f"({', '.join(f'{n} ρ = {r:+.2f}' for n, r, _k in rows)})")
    return ("Between groups: " + "; ".join(f"{n} ρ = {r:+.2f} ({k:,} particles)" for n, r, k in rows)
            + ".")


def between_groups(s, ctx: FigureContext, design, names: list[str]) -> str:
    """The legend sentence comparing the finding between groups, with its check."""
    if not names or ctx.table is None or not s.elements:
        return ""
    els = list(s.elements)
    try:
        if design is correlation_story and len(els) >= 2:
            return _correlation_between(ctx, els[0], els[1], names)
        if design is stoichiometry_story and len(els) >= 2:
            prefix = "moles" if "moles" in ctx.quantities else "counts"
            ratio = f"{expression_of(prefix, els[0])} / {expression_of(prefix, els[1])}"
            return _medians_between(ctx, ratio, f"{els[0]} > 0 and {els[1]} > 0",
                                    f"{els[0]}/{els[1]} ratio", names)
        if design is interference_story and len(els) >= 2:
            return _medians_between(ctx, f"{els[1]} / {els[0]}", f"{els[1]} > 0 and {els[0]} > 0",
                                    f"{els[1]}/{els[0]} share", names, tolerance=0.2)
        if design in ISOTOPE_DESIGNS and len(els) >= 2:
            return _medians_between(ctx, ratio_expression(ctx, els[0], els[1]), used_particles(s, els[0], els[1]),
                                    f"{els[0]}/{els[1]} ratio", names, tolerance=0.01,
                                    finding=design is isotope_groups_story)
        if design is cooccurrence_story and len(els) >= 2:
            col = ctx.table.column("sample")
            rare, common = ev._eval(ctx.table, els[0]) > 0, ev._eval(ctx.table, els[1]) > 0
            rows = [(n, float(np.mean(common[rare & (col == n)])), int((rare & (col == n)).sum()))
                    for n in names if (rare & (col == n)).sum() >= 10]
            if len(rows) < 2:
                return ""
            spread = max(r for _n, r, _k in rows) - min(r for _n, r, _k in rows)
            ctx.checks.add(spread <= 0.15, f"{els[0]} particles carry {els[1]} "
                                           + ", ".join(f"{n} {r:.0%}" for n, r, _k in rows))
            return ("Between groups, share of " + els[0] + " particles carrying " + els[1] + ": "
                    + "; ".join(f"{n} {r:.0%} of {k:,}" for n, r, k in rows) + ".")
        if design in (distribution_story, outlier_story, rare_story, signature_story, size_trend_story):
            return _medians_between(ctx, amount_of(ctx, els[0]), "", f"{els[0]} per particle", names)
    except Exception:
        return ""
    return ""


def cluster_compare(s, ctx: FigureContext, design) -> tuple[dict, str] | None:
    """One box per cluster of the finding's own measure, so every cluster is compared.

    Args:
        s: The finding.
        ctx: What the data offers the figure.
        design: The finding's figure design.

    Returns:
        ``(panel, caption)``, or ``None`` when the finding names no element.
    """
    els = list(s.elements)
    if len(els) >= 2:
        a, b = els[0], els[1]
        value = ratio_expression(ctx, a, b) if design in ISOTOPE_DESIGNS else f"{a} / {b}"
        what, used = f"{a}/{b}", f"{a} > 0 and {b} > 0"
    elif els:
        value, what, used = amount_of(ctx, els[0]), amount_label(ctx, els[0]), f"{els[0]} > 0"
    else:
        return None
    panel = figure_panel("box", f"{what} in every cluster", value=value, filter=used,
                         group_by="sample", log_y=True, hidden_groups=left_out(ctx),
                         xtick_rotation=30, legend=False)
    word = cluster_word(ctx)
    caption = (f"{what} in every cluster, one box per {word}, so the {word} where the "
               f"finding holds can be set against the others.")
    return panel, caption


def described_between(s, ctx: FigureContext, design, names: list[str]) -> str:
    """The legend sentence comparing groups; for clusters it describes, and checks nothing.

    The clusters were built from their composition, so a check that it
    differs between them would always pass or fail for that reason alone.
    """
    if not ctx.clusters:
        return between_groups(s, ctx, design, names)
    kept = ctx.checks
    ctx.checks = ev.Checks()
    try:
        return between_groups(s, ctx, design, names)
    finally:
        ctx.checks = kept


def overlay_clusters(story, clusters: list[str], focus: str, hidden: list[str] | None = None,
                     word: str = "cluster") -> list:
    """Every panel showing all clusters together, one colour per cluster.

    A panel already split another way (with and without an element, by
    size) keeps its own split, for the cluster where the finding holds when
    it holds in one.

    Args:
        story: ``(panel, caption)`` pairs.
        clusters: The groups compared.
        focus: The group where the finding holds, or ``""``.
        hidden: The groups of left-out particles; ``Unclassified`` when not given.
        word: What one group is, as :func:`~results.insights.figures.types.cluster_word` says it.
    """
    from results.cluster.output import UNCLASSIFIED
    hidden = list(hidden) if hidden else [UNCLASSIFIED]
    out = []
    many = len(clusters) > MANY_GROUPS
    for panel, caption in story:
        kind = panel.get("kind")
        grouping = panel.get("group_by") or "none"
        if grouping in ("none", "sample"):
            colour = dict(panel, group_by="sample", hidden_groups=hidden)
            if kind == "histogram" and many:
                out.append((as_ridges(colour), caption + f" Each ridge is one {word}, scaled to its "
                                                       "own peak, with a tick at its median."))
            elif kind == "histogram":
                out.append((dict(colour, hist_percent=True),
                            caption + f" Each colour is one {word}, drawn as a share of its own "
                                      "particles."))
            else:
                out.append((colour, caption + f" Each colour is one {word}."))
        elif focus:
            out.append((for_group(panel, focus),
                        caption + f" Only {focus} is drawn, where the finding holds."))
        else:
            out.append((panel, caption + " All clusters together."))
    return out


def single_focus(ctx: FigureContext) -> str:
    """The one cluster a finding from a Clustering node holds in, or ``""``.

    The figure's numbers are then measured in that cluster. Also records every cluster the figure compares in
    ``ctx.focus_all``.
    """
    from results.cluster.output import unclassified
    if not ctx.clusters:
        return ""
    names = group_names(ctx)
    clusters = [n for n in names if n not in unclassified(names)]
    ctx.focus_all = clusters
    focus = [n for n in ctx.focus if n in clusters]
    return focus[0] if len(focus) == 1 and len(clusters) > 1 else ""


def only_group(table, name: str):
    """A copy of *table* holding only the particles of group *name*, so its numbers are that group's."""
    import copy
    keep = np.asarray(table.column("sample")) == name
    out = copy.copy(table)
    out.particles = take_particles(table.particles, np.flatnonzero(keep))
    out._cache = {}
    out._busy = set()
    return out


def for_clusters(s, ctx: FigureContext, design, story, names) -> list:
    """Lay a finding from a Clustering node out with every cluster in the same panels.

    Each panel draws all clusters, one colour per cluster (see
    :func:`overlay_clusters`), and a last panel compares the finding's
    measure across every cluster (see :func:`cluster_compare`).
    Unclassified particles are not a cluster and are left out.

    Returns:
        The story to draw, laid out like a single sample's.
    """
    from results.cluster.output import unclassified
    clusters = [n for n in names if n not in unclassified(names)]
    ctx.focus_all = clusters
    focus = [n for n in ctx.focus if n in clusters]
    compare = cluster_compare(s, ctx, design) if len(clusters) > 1 else None
    story = overlay_clusters(story, clusters, focus[0] if len(focus) == 1 else "",
                             left_out(ctx), cluster_word(ctx))
    story = story[:MAX_PANELS - (1 if compare else 0)]
    if compare:
        story.append(compare)
    return story
