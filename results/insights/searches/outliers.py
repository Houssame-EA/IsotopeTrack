"""Particles that are much larger, or made differently, than the others."""

from __future__ import annotations

import numpy as np

from results.insights.context import AnalysisContext
from results.insights.searches.common import say
from results.insights.suggestion import Suggestion


def _analyse_outlier(ctx: AnalysisContext, progress=None) -> list[Suggestion]:
    """Find elements with a detached population of unusually high particles.

    The interquartile test runs on log-transformed concentrations. On the raw
    scale it would flag essentially every element, because single-particle
    concentrations are heavy-tailed by nature and a long right tail is the norm
    rather than the exception.

    Args:
        ctx: The shared analysis context.
        progress: Optional callable receiving status strings.

    Returns:
        At most one suggestion, for the element with the largest outlying
        fraction.
    """
    out: list[Suggestion] = []
    say(progress, "Scanning for outliers…")

    flagged: list[tuple[float, str, int]] = []
    for el in [e for e in ctx.frequent_elements() if ctx.involves(e)]:
        values = ctx.matrix[el][ctx.det_mask[el]]
        if len(values) < 20:
            continue
        logged = np.log10(values)
        q1, q3 = np.percentile(logged, 25), np.percentile(logged, 75)
        iqr = q3 - q1
        if iqr <= 0:
            continue
        count = int(np.sum(logged > q3 + 3 * iqr))
        fraction = count / len(values)
        if fraction > 0.01:
            flagged.append((fraction, el, count))

    if not flagged:
        return out

    flagged.sort(key=lambda x: -x[0])
    fraction, el, count = flagged[0]
    out.append(Suggestion(
        title=f"Outliers: {el}",
        reasoning=(
            f"{count:,} particles ({fraction * 100:.1f}%) sit more than 3 IQR "
            f"above the {el} log-concentration range, suggesting a separate "
            "high-concentration population."
        ),
        category="outlier",
        confidence=min(fraction * 5 + 0.4, 0.80),
        explain_key="outlier",
        details=[("Element", el), ("Outlying particles", f"{count:,} ({fraction:.1%})")],
        node_type="heatmap_plot",
        config={"highlight_element": el},
    ))
    return out


def _analyse_joint_outlier(ctx: AnalysisContext, progress=None) -> list[Suggestion]:
    """Find particles that are extreme in more than one element at once.

    A particle high in a single element is unremarkable in a heavy-tailed
    dataset. A particle high in two elements simultaneously is a much stronger
    signal, and usually means a genuinely different kind of particle rather
    than the tail of the usual one.

    Extremes are measured with the median and the median absolute deviation on
    log values, so a few very large particles cannot inflate the threshold and
    hide the rest, as the mean and standard deviation would allow.

    Args:
        ctx: The shared analysis context.
        progress: Optional callable receiving status strings.

    Returns:
        At most one suggestion, proposing the scatter of the two elements that
        most often go extreme together.
    """
    out: list[Suggestion] = []
    els = ctx.frequent_elements()
    if len(els) < 2:
        return out

    say(progress, "Looking for joint outliers…")
    extreme: dict[str, np.ndarray] = {}
    for el in els:
        detected = ctx.det_mask[el]
        values = ctx.matrix[el][detected]
        if len(values) < 30:
            continue
        logged = np.log10(values)
        median = float(np.median(logged))
        deviation = float(np.median(np.abs(logged - median)))
        if deviation <= 0:
            continue
        scores = 0.6745 * (logged - median) / deviation
        flags = np.zeros(ctx.n, dtype=bool)
        flags[detected] = scores > 3.5
        if flags.any():
            extreme[el] = flags

    if len(extreme) < 2:
        return out

    stacked = np.vstack(list(extreme.values()))
    hits = stacked.sum(axis=0)
    joint = int(np.sum(hits >= 2))
    if joint < 5:
        return out

    joint_mask = hits >= 2
    pairs: dict[tuple[str, str], int] = {}
    labels = list(extreme)
    for i in range(len(labels)):
        for j in range(i + 1, len(labels)):
            both = int(np.sum(extreme[labels[i]] & extreme[labels[j]] & joint_mask))
            if both:
                pairs[(labels[i], labels[j])] = both
    if not pairs:
        return out

    (first, second), together = max(pairs.items(), key=lambda kv: kv[1])
    out.append(Suggestion(
        title=f"Joint outliers: {first} + {second}",
        reasoning=(
            f"{joint:,} particles are extreme in two or more elements at once, "
            f"{together:,} of them in {first} and {second} together. Being "
            "unusual twice over is far less likely than a single long tail."
        ),
        category="outlier",
        confidence=min(0.55 + joint / ctx.n * 4, 0.88),
        explain_key="outlier",
        details=[("Extreme in two or more elements", f"{joint:,}"),
                 (f"Extreme in {first} and {second}", f"{together:,}")],
        node_type="correlation_plot",
        config={"x_element": first, "y_element": second},
        elements=(first, second),
    ))
    return out


def analyse_outliers(ctx: AnalysisContext, progress=None) -> list[Suggestion]:
    """Run every anomaly test the outlier category covers.

    Args:
        ctx: The shared analysis context.
        progress: Optional callable receiving status strings.

    Returns:
        Single-element outlier suggestions followed by joint ones.
    """
    return _analyse_outlier(ctx, progress) + _analyse_joint_outlier(ctx, progress)
