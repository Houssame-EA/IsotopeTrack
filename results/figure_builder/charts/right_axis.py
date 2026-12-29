"""A second Y axis on the right of a panel."""

from __future__ import annotations

import numpy as np

from results.figure_builder.core.estimates import denominator, estimate
from results.figure_builder.core.expressions import evaluate, pretty
from results.figure_builder.core.report import handles
from results.figure_builder.core.spec import PALETTE

FEWEST = 10
"""Particles a bar of the histogram needs before it has a point on the right axis."""

SUMMARIES = {"share": "% of the particles that have it", "median": "Median of the particles that have it",
             "mean": "Mean, or the ratio of the sums for a / b, ± 95%"}
"""What the right axis of a histogram can show for the particles of each bar."""


def expression(panel) -> str:
    """What the right axis shows, or an empty text when the panel has none."""
    return (panel.get("y2") or "").strip()


def add_right_axis(ax, panel, report, label):
    """Make the axis in its own colour.

    Args:
        ax (matplotlib.axes.Axes): The plot.
        panel (dict): Its settings: ``y2_color``, ``y2_label`` and ``log_y2``.
        report: What is recorded while drawing.
        label (str): Its name while the user has not typed one.

    Returns:
        tuple: The new axes and their colour.
    """
    color = panel.get("y2_color") or PALETTE[1]
    right = ax.twinx()
    handles(report, panel)["ax2"] = right
    right.set_zorder(ax.get_zorder() + 0.1)
    right.patch.set_visible(False)
    if panel.get("log_y2"):
        right.set_yscale("log")
    right.set_ylabel(panel.get("y2_label") or label, color=color)
    right.tick_params(axis="y", colors=color, direction=panel.get("tick_dir") or "out")
    right.spines["right"].set_color(color)
    right.spines["right"].set_visible(True)
    for side in ("top", "left", "bottom"):
        right.spines[side].set_visible(False)
    return right, color


def along_histogram(ax, panel, table, report, style, groups, edges):
    """A line over a histogram: how many particles of each bar have something else, or how much of it.

    Args:
        ax (matplotlib.axes.Axes): The histogram.
        panel (dict): Its settings; ``y2`` is the expression, and ``y2_mode`` a key of :data:`SUMMARIES`.
        table: The particle table.
        report: What is recorded while drawing.
        style (dict): The settings of the figure.
        groups: The groups of the histogram; the line is about all of their particles.
        edges (np.ndarray): The edges of the bars.
    """
    other = np.nan_to_num(np.asarray(evaluate(panel["y2"], table), dtype=float))
    value = np.asarray(evaluate(panel["value"], table), dtype=float)
    shown = np.logical_or.reduce([group.mask for group in groups]) & np.isfinite(value)
    if panel.get("drop_zeros", True):
        shown &= value != 0
    bar = np.digitize(value, edges) - 1
    bar[value == edges[-1]] = len(edges) - 2
    centres = np.sqrt(edges[:-1] * edges[1:]) if panel.get("log_x") else (edges[:-1] + edges[1:]) / 2
    mode = panel.get("y2_mode") or "share"
    share = mode not in ("median", "mean")
    below = denominator(panel["y2"]) if mode == "mean" else None
    weights = np.nan_to_num(np.asarray(evaluate(below, table), dtype=float)) if below else None
    points, half = np.full(len(centres), np.nan), np.zeros(len(centres))
    for place in range(len(centres)):
        rows = shown & (bar == place)
        mine = other[rows]
        if mine.size < FEWEST:
            continue
        found = mine[mine > 0]
        if share:
            points[place] = 100.0 * found.size / mine.size
        elif found.size < FEWEST:
            continue
        elif mode == "mean":
            middle = estimate(found, None if weights is None else weights[rows][mine > 0])
            if middle is not None:
                points[place], half[place] = middle.value, middle.half
        else:
            points[place] = float(np.median(found))
    name = pretty(panel["y2"], table, style)
    right, color = add_right_axis(ax, panel, report, {"median": f"Median {name}", "mean": name}.get(mode, f"% with {name}"))
    there = np.isfinite(points)
    right.errorbar(centres[there], points[there], yerr=half[there] if mode == "mean" else None, color=color, capsize=3,
                   lw=float(panel.get("line_width") or 1.6), marker="o", ms=3.5, zorder=5)
    if share:
        right.set_ylim(0, 100)
