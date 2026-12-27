"""What drawing a figure found: statistics, errors and the axes of each panel."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class RenderReport:
    """What happened while drawing a figure.

    Attributes:
        stats: Human-readable statistics lines, one per result.
        errors: ``{panel_id: message}`` for panels that could not be drawn.
        counts: ``{panel_id: number of particles plotted}``.
        variable_errors: ``{variable: message}`` for invalid variables.
        axes: ``{panel_id: [left, bottom, width, height]}`` drawn axes boxes.
    """

    stats: list = field(default_factory=list)
    errors: dict = field(default_factory=dict)
    counts: dict = field(default_factory=dict)
    variable_errors: dict = field(default_factory=dict)
    axes: dict = field(default_factory=dict)
    artists: dict = field(default_factory=dict)


def handles(report, panel: dict) -> dict:
    """The artist record of ``panel`` in ``report`` (created on demand)."""
    return report.artists.setdefault(panel['id'], {})


def summary_text(items) -> str:
    """Multi-line n / mean ± SD / median summary of named value arrays."""
    lines = []
    for label, v in items:
        v = np.asarray(v, dtype=float)
        v = v[np.isfinite(v)]
        if v.size == 0:
            continue
        sd = np.std(v, ddof=1) if v.size > 1 else 0.0
        lines.append(f'{label}: n = {v.size:,}, mean = {np.mean(v):.3g} ± {sd:.2g}, '
                     f'median = {np.median(v):.3g}')
    return '\n'.join(lines)
