"""The same panel for each group of samples, one group per row or all in one."""

from __future__ import annotations

import numpy as np

from results.insights import evidence as ev
from results.insights.figures.context import FigureContext

OVERLAY_KINDS = frozenset({"histogram", "ecdf", "box", "violin", "bar", "strip", "timeline",
                           "ridgeline", "line"})
"""Panels that show several groups at once, one colour each, and stay readable."""

MAX_SPLIT_GROUPS = 3
"""Most groups that get a panel each; more groups are shown in colour only."""

MAX_GROUP_ROWS = 4
"""Most rows of a figure comparing groups, each row one view of the finding."""


def group_names(ctx: FigureContext) -> list[str]:
    """The groups the figure compares: the samples of its table, when there are two or more."""
    if ctx.table is None or not len(ctx.table):
        return []
    names = [str(n) for n in ctx.table.samples()]
    return names if len(names) >= 2 else []


def for_group(panel: dict, name: str) -> dict:
    """A copy of *panel* showing only the particles of group *name*."""
    import json
    rule = f"sample == {json.dumps(name)}"
    old = (panel.get("filter") or "").strip()
    out = dict(panel)
    out["filter"] = f"({old}) and {rule}" if old else rule
    out["title"] = f"{panel.get('title') or ''} — {name}".strip(" —")
    return out


XY_KINDS = frozenset({"scatter", "hexbin", "density", "contour"})
"""Split panels whose X and Y ranges are made the same across the groups."""


def _axis_range(values: np.ndarray, log: bool) -> tuple[float, float] | None:
    """A padded range covering *values*, in log or linear terms."""
    v = values[np.isfinite(values)]
    if log:
        v = v[v > 0]
    if v.size < 2:
        return None
    if log:
        lo, hi = np.log10(v.min()), np.log10(v.max())
        pad = max(hi - lo, 0.1) * 0.05
        return 10 ** (lo - pad), 10 ** (hi + pad)
    lo, hi = float(v.min()), float(v.max())
    pad = max(hi - lo, abs(hi) * 0.01, 1e-12) * 0.05
    return lo - pad, hi + pad


RANGE_AXES = {"histogram": (("value", "x"),), "ecdf": (("value", "x"),),
              "box": (("value", "y"),), "violin": (("value", "y"),)}
"""For panels of one value, which setting holds it and the axis it is drawn along."""


def same_ranges(ctx: FigureContext, panels: list[dict]) -> list[dict]:
    """Give the per-group copies of a panel the same axis ranges.

    Each copy would otherwise fit its own group, and two panels side by side
    on different scales cannot be compared by eye. The range covers every
    group's particles that the panels draw. X–Y panels share both axes;
    histograms, cumulative curves, boxes and violins share the axis their
    value runs along. An axis the story already zoomed, such as a
    three-isotope plot framed on its values and sources, keeps its window.
    """
    if ctx.table is None or not panels:
        return panels
    first = panels[0]
    kind = first.get("kind")
    if kind in XY_KINDS:
        axes = (("x", "x"), ("y", "y"))
    elif kind in RANGE_AXES:
        axes = RANGE_AXES[kind]
    else:
        return panels
    out = [dict(p) for p in panels]
    for key, axis in axes:
        expr = first.get(key)
        if not expr or "," in str(expr) or (first.get(f"{axis}_min") and first.get(f"{axis}_max")):
            continue
        try:
            v = ev._eval(ctx.table, expr)
            m = np.zeros(len(ctx.table), dtype=bool)
            for p in panels:
                m |= ev.mask(ctx.table, p.get("filter") or "")
        except Exception:
            continue
        log = bool(first.get(f"log_{axis}"))
        values = v[m]
        if kind not in XY_KINDS:
            values = values[np.isfinite(values) & (values > 0)]
            if values.size >= 20:
                lo, hi = np.percentile(values, [0.1, 99.9])
                values = values[(values >= lo) & (values <= hi)]
        found = _axis_range(values, log)
        if found is None:
            continue
        for p in out:
            p[f"{axis}_min"], p[f"{axis}_max"] = f"{found[0]:.6g}", f"{found[1]:.6g}"
    return out


MANY_GROUPS = 4
"""Groups beyond which overlaid histograms are drawn as ridges instead."""


def as_ridges(panel: dict) -> dict:
    """A histogram panel redrawn as one ridge per group.

    Ten filled histograms on one axis hide each other; a ridgeline gives
    every group its own baseline on a shared value axis.
    """
    out = {k: v for k, v in panel.items() if k not in ("bins", "hist_percent")}
    out.update(kind="ridgeline", group_by="sample", mark_stats="median", overlap=0.5)
    return out


def by_groups(story: list, names: list[str], ctx: FigureContext | None = None
              ) -> list[tuple[list[dict], str, str]]:
    """Lay a story out to compare groups.

    A panel that can show the groups together (histograms, cumulative curves,
    box, bar and dot plots, timelines) colours them, one colour per group. A
    panel that cannot without becoming unreadable (scatters, density maps,
    ternaries, pies, combinations, matrices), or one already split another
    way (with and without an element, by size), is drawn once per group,
    side by side. A panel already comparing samples is kept as it is. With
    too many groups for side-by-side panels, a panel split another way is
    drawn once for all groups together, never recoloured by group, since
    its own split is what it is there to show; and overlaid histograms
    become ridges (see :func:`as_ridges`).

    Args:
        story: ``(panel, caption)`` pairs.
        names: The groups, at least two.

    Returns:
        Rows of ``(panels, caption, kind)``; *kind* is ``"wide"`` for one
        panel across the row and ``"split"`` for one panel per group.
    """
    rows = []
    split_ok = len(names) <= MAX_SPLIT_GROUPS
    many = len(names) > MANY_GROUPS
    for panel, caption in story:
        kind = panel.get("kind")
        grouping = panel.get("group_by") or "none"
        if kind == "histogram" and grouping in ("none", "sample") and many:
            rows.append(([as_ridges(panel)],
                         caption.replace(" Each colour is one group.", "")
                         + " Each ridge is one group's distribution, scaled to its own peak, "
                           "with a tick at its median, so many groups stay apart.", "wide"))
        elif kind == "histogram" and grouping == "sample":
            rows.append(([dict(panel, hist_percent=True)],
                         caption + " Each group is drawn as a share of its own particles, so "
                                   "groups of different size compare by shape.", "wide"))
        elif grouping == "sample":
            rows.append(([panel], caption, "wide"))
        elif kind == "histogram" and grouping == "none":
            rows.append(([dict(panel, group_by="sample", hist_percent=True)],
                         caption + " Each colour is one group, drawn as a share of its own "
                                   "particles so groups of different size compare by shape.",
                         "wide"))
        elif kind in OVERLAY_KINDS and grouping == "none":
            rows.append(([dict(panel, group_by="sample")], caption + " Each colour is one group.",
                          "wide"))
        elif split_ok:
            copies = [for_group(panel, n) for n in names]
            if ctx is not None:
                copies = same_ranges(ctx, copies)
            shared = (" The panels share their axis ranges." if kind in XY_KINDS
                      or kind in RANGE_AXES else "")
            rows.append((copies, caption + shared, "split"))
        elif grouping == "none" and (kind in OVERLAY_KINDS or kind == "combinations"):
            rows.append(([dict(panel, group_by="sample")], caption + " Each colour is one group.",
                          "wide"))
        else:
            rows.append(([panel], caption + " All groups together.", "wide"))
    return rows[:MAX_GROUP_ROWS]
