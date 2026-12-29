"""Samples that form a numbered series, and the isotopes that rise, fall or have a peak along it.

Nothing is assumed about what the series is: stages, depths, times and distances are all read from one number that
differs between the names.
"""

from __future__ import annotations

import numpy as np

from results.insights.figures.along_series import series_said
from results.insights.figures.difference import element_of
from results.insights.searches.common import figure_spec, say
from results.insights.series import series_order
from results.insights.suggestion import Suggestion

MIN_POSITION_PARTICLES = 20
"""Particles every position needs before the series is described."""

MIN_PEAK_SHARE = 5.0
"""Share of particles, in %, an isotope must reach somewhere to be reported."""

MIN_CHANGE = 10.0
"""Difference between the highest and lowest share, in points, that counts as a change."""

STEADY = 0.9
"""Rank correlation of the shares with the order from which they rise or fall steadily."""

PEAK_POSITIONS = 6
"""Samples that a series needs before a peak inside it is reported."""

ALPHA = 0.05
"""Largest corrected q at which a tested change is reported."""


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
    groups = {g.name: g for g in ctx.scope.groups}
    order = series_order(list(groups))
    if order is None or not ctx.det_mask:
        return []
    say(progress, "Following the particles along the series…")
    labels = list(ctx.det_mask)
    present = np.column_stack([ctx.det_mask[e] for e in labels])
    index = {name: i for i, name in enumerate(ctx.sample_names)}
    shares = []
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

    means, q, tested = _changes(shares)
    spread = np.ptp(means, axis=1)
    changing = (means.max(axis=1) >= MIN_PEAK_SHARE) & (spread >= MIN_CHANGE)
    changing &= ~tested | (np.nan_to_num(q, nan=1.0) < ALPHA)
    if not changing.any():
        return []
    changes = [(labels[i], shape, means[i].tolist()) for i in np.argsort(-spread)
               if changing[i] and (shape := _shape(means[i]))]
    said = series_said(order, _one_for_each_element(changes))
    if said is None:
        return []
    best = labels.index(changes[0][0])
    return [Suggestion(
        title=said.headline, reasoning=said.measured + ("" if tested[best] else " Measure repeats to be sure."), category="series",
        confidence=0.85 if tested[best] else 0.6, node_type="figure_builder", config=figure_spec(
            "Counts", kind="ordered_map", omap_order=", ".join(order), omap_merge=False, group_by="sample"), explain_key="series",
        details=[("Order", " → ".join(order)), ("Isotopes that change", ", ".join(name for name, *_rest in changes[:8]))],
        facts={"order": order, "changes": _one_for_each_element(changes)})]


def _shape(shares) -> str:
    """How the shares go along the series: ``"rises"``, ``"falls"``, ``"peak"`` (one highest place inside), or nothing.

    The numbers in the names may only be names. Shares that go up and down are therefore no series. A single peak is
    only believed in :data:`PEAK_POSITIONS` samples or more, in fewer it is often chance.
    """
    from scipy.stats import spearmanr
    step = float(spearmanr(np.arange(len(shares)), shares)[0])
    if abs(step) >= STEADY:
        return "rises" if step > 0 else "falls"
    top, moves = int(np.argmax(shares)), np.diff(shares)
    slack = 0.1 * np.ptp(shares)
    if len(shares) >= PEAK_POSITIONS and 0 < top < len(shares) - 1 and (moves[:top] >= -slack).all() and (moves[top:] <= slack).all():
        return "peak"
    return ""


def _one_for_each_element(changes) -> list:
    """The isotope of each element that changes most."""
    best = {}
    for one in changes:
        best.setdefault(element_of(one[0]), one)
    return list(best.values())
