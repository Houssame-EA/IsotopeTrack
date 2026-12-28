"""The colours and point sizes of a panel."""

from __future__ import annotations

import numpy as np

from results.figure_builder.core.expressions import evaluate
from results.figure_builder.core.spec import PALETTE


def ink(default: str = '#111827') -> str:
    """Colour for dark details (medians, dots, value labels) that follows the figure's text colour."""
    from matplotlib import rcParams
    c = str(rcParams.get('text.color', 'black')).lower()
    return default if c in ('black', 'k', '#000000', '#000') else rcParams['text.color']


def panel_palette(panel) -> list[str]:
    """The palette injected into ``panel`` by :func:`render`."""
    return panel.get('_palette') or PALETTE


def cmap_name(panel) -> str:
    """Colour map name, reversed when asked."""
    name = panel.get('colormap') or 'viridis'
    return f'{name}_r' if panel.get('reverse_cmap') else name


def edge_kwargs(panel) -> dict:
    """Marker edge keyword arguments."""
    width = float(panel.get('edge_width') or 0)
    if width <= 0:
        return {'linewidths': 0}
    return {'linewidths': width, 'edgecolors': panel.get('edge_color') or '#ffffff'}


def marker_sizes(panel, table, base: float):
    """Per-particle marker sizes from ``size_by`` (None when unused)."""
    expr = (panel.get('size_by') or '').strip()
    if not expr:
        return None
    v = evaluate(expr, table)
    ok = np.isfinite(v)
    if not ok.any():
        return None
    lo, hi = np.nanpercentile(v[ok], [2, 98])
    span = hi - lo if hi > lo else 1.0
    t = np.clip((np.where(ok, v, lo) - lo) / span, 0, 1)
    return base * 0.25 + t * base * 3.5
