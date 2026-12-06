"""Find samples that form a numbered series and how the particles change along it.

The detector knows nothing about what the series is: stages, depths, times and
distances are all read from one number that differs between the group names.
"""

from __future__ import annotations

import re

import numpy as np

from results.figure_builder.core.ordering import natural_key

MIN_POSITIONS = 4
"""Fewest samples or replicate groups that can be called a series."""

MIN_POSITION_PARTICLES = 20
"""Particles every position needs before the series is described."""

MIN_PEAK_SHARE = 5.0
"""Share of particles, in %, an isotope must reach somewhere to be reported."""

MIN_CHANGE = 10.0
"""Difference between the highest and lowest share, in points, that counts as a change."""

ALPHA = 0.05
"""Largest corrected q at which a tested change is reported."""

_NUMBER = re.compile(r"(\d+(?:\.\d+)?)")


MIX = ("n_elements == 1", "n_elements == 2", "n_elements == 3", "n_elements >= 4")
"""Expressions of the isotopes-per-particle bars."""

MIX_NAMES = ("1 isotope", "2", "3", "4 or more")
"""Their names in the legend."""

PAGE = (11.0, 4.0, 6.5)
"""Width of a series page, height of its two bar charts and of its map, in inches."""


def series_panels(order) -> list[tuple[dict, str]]:
    """The three panels of a series page, each with its caption.

    Two bar charts over the positions, particles per replicate and isotopes
    per particle, then the ordered map of where each isotope is highest.
    Each is an ordinary Figure Builder panel that can be changed on its own.
    """
    order = list(order)
    along = {"group_by": "sample", "group_order": order, "xtick_rotation": 45}
    return [
        ({"kind": "bar", "title": "Particles per replicate", "value": "n_elements",
          "agg": "count", "bar_rep_dots": True, "legend": False,
          "y_label": "Particles per replicate", **along},
         "Particles in every replicate (dots) and their median (bar), along the series."),
        ({"kind": "bar", "title": "Isotopes per particle", "value": ", ".join(MIX),
          "agg": "detect_pct", "stacked": True, "y_label": "% of particles",
          "item_labels": dict(zip(MIX, MIX_NAMES)), "legend_loc": "below", **along},
         "The share of particles carrying 1, 2, 3 or 4 and more of the isotopes measured."),
        ({"kind": "ordered_map", "title": "Where each isotope is highest", "isotopes": "",
          "omap_order": ", ".join(order), "omap_merge": False, "xtick_rotation": 45},
         "For every isotope, the share of particles containing it relative to its own highest "
         "share, rows ordered from early to late along the series; the box marks the highest "
         "position, a dot a position with too few particles."),
    ]


def page_rects(caption_height: float = 0.0):
    """Where the three panels go, and the caption under them.

    Returns:
        ``(panel_rects, caption_rect, width, height)``, rectangles in figure
        fractions with the origin top-left.
    """
    width, bars, map_h = PAGE
    height = bars + map_h + caption_height
    b, m = bars / height, map_h / height
    rects = [[0.0, 0.0, 0.5, b], [0.5, 0.0, 0.5, b], [0.0, b, 1.0, m]]
    return rects, [0.0, b + m, 1.0, 1.0 - b - m], width, height


def series_spec(order) -> dict:
    """A Figure Builder page of the three series panels, without a caption."""
    from results.figure_builder.core.spec import (
        default_spec,
        make_panel,
        normalise_spec,
    )
    rects, _caption, width, height = page_rects()
    spec = default_spec()
    spec["data_type"] = "Counts"
    spec["figure"].update({"width": width, "height": height, "panel_letters": True})
    spec["panels"] = [make_panel(rect=list(r), **p)
                      for r, (p, _c) in zip(rects, series_panels(order))]
    return normalise_spec(spec)


def _engine():
    """Return :mod:`results.insights.engine`, imported on first use to avoid a cycle."""
    from results.insights import engine
    return engine


def series_order(names) -> list[str] | None:
    """The names in series order, when exactly one number tells them apart.

    Args:
        names: Group names.

    Returns:
        The ordered names, or ``None`` when there are fewer than
        :data:`MIN_POSITIONS`, the text around the numbers differs, or more
        or fewer than one number varies.
    """
    names = list(names)
    if len(names) < MIN_POSITIONS:
        return None
    split = [_NUMBER.split(str(n)) for n in names]
    if len({tuple(parts[0::2]) for parts in split}) != 1:
        return None
    numbers = list(zip(*[[float(v) for v in parts[1::2]] for parts in split]))
    varying = [column for column in numbers if len(set(column)) > 1]
    if len(varying) != 1 or len(set(varying[0])) != len(names):
        return None
    return sorted(names, key=natural_key)


def _changes(shares: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Mean share per position and the q of "the share differs between positions".

    Args:
        shares: For every position, replicates × isotopes shares in %.

    Returns:
        ``(means, q, testable)``: isotopes × positions means, corrected q per
        isotope and whether any test was possible.
    """
    from scipy.stats import false_discovery_control, kruskal
    means = np.column_stack([s.mean(axis=0) for s in shares])
    usable = [s for s in shares if len(s) >= 2]
    p = np.full(means.shape[0], np.nan)
    if len(usable) >= 2:
        for i in range(means.shape[0]):
            groups = [u[:, i] for u in usable]
            if np.ptp(np.concatenate(groups)) > 0:
                p[i] = kruskal(*groups).pvalue
    q = np.full_like(p, np.nan)
    tested = np.isfinite(p)
    if tested.any():
        q[tested] = false_discovery_control(p[tested])
    return means, q, tested


def analyse_series(ctx, progress=None) -> list:
    """Propose an ordered map when the groups form a numbered series.

    Args:
        ctx: Analysis context over every sample in scope.
        progress: Optional callable receiving status strings.

    Returns:
        At most one Figure Builder suggestion.
    """
    rr = _engine()
    groups = {g.name: g for g in ctx.scope.groups}
    order = series_order(list(groups))
    if order is None or not ctx.det_mask:
        return []
    rr._say(progress, "Following the particles along the series…")
    labels = list(ctx.det_mask)
    present = np.column_stack([ctx.det_mask[e] for e in labels])
    index = {name: i for i, name in enumerate(ctx.sample_names)}
    shares, sizes, totals = [], [], []
    for name in order:
        rows, counts = [], []
        for member in groups[name].members:
            here = ctx.sample_idx == index.get(member, -1)
            if here.any():
                rows.append(100.0 * present[here].mean(axis=0))
                counts.append(int(here.sum()))
        if sum(counts) < MIN_POSITION_PARTICLES:
            return []
        shares.append(np.array(rows))
        sizes.append(float(np.median(counts)))
        totals.append(len(counts))

    means, q, tested = _changes(shares)
    spread = np.ptp(means, axis=1)
    changing = (means.max(axis=1) >= MIN_PEAK_SHARE) & (spread >= MIN_CHANGE)
    changing &= ~tested | (np.nan_to_num(q, nan=1.0) < ALPHA)
    if not changing.any():
        return []
    ranked = [int(i) for i in np.argsort(-spread) if changing[i]]
    top = ranked[0]
    high, low = int(np.argmax(means[top])), int(np.argmin(means[top]))
    most, fewest = int(np.argmax(sizes)), int(np.argmin(sizes))
    first, last = order[0], order[-1]
    reasoning = (
        f"{len(order)} samples read as one series from {first} to {last}, in the order of the "
        f"number in their names. {labels[top]} goes from {means[top, low]:.1f}% of particles at "
        f"{order[low]} to {means[top, high]:.1f}% at {order[high]}; {len(ranked)} "
        f"isotope{'s' if len(ranked) != 1 else ''} change by at least {MIN_CHANGE:g} points. "
        f"Particles per run are highest at {order[most]} ({sizes[most]:,.0f}) and lowest at "
        f"{order[fewest]} ({sizes[fewest]:,.0f})."
    )
    if not tested[top]:
        reasoning += " Without replicates these changes cannot be tested."
    members = tuple(m for name in order for m in groups[name].members)
    sample_groups = {m: (name if groups[name].is_replicated else "")
                     for name in order for m in groups[name].members}
    replicates = (f"{totals[0]}" if len(set(totals)) == 1
                  else f"{min(totals)} to {max(totals)}")
    title = f"Changes along the series {first} → {last}"
    spec = series_spec(order)
    return [rr.Suggestion(
        title=title, reasoning=reasoning, category="series",
        confidence=0.85 if tested[top] else 0.6, node_type="figure_builder", config=spec,
        samples=members, sample_groups=sample_groups,
        details=[("Positions", f"{len(order)}"), ("Order", " → ".join(order)),
                 ("Replicates per position", replicates),
                 ("Isotopes that change", ", ".join(labels[i] for i in ranked[:8])
                  + (f" and {len(ranked) - 8} more" if len(ranked) > 8 else ""))],
        facts={"order": order, "changing": [labels[i] for i in ranked]})]
