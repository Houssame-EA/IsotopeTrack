"""What is drawn on top of a chart: lines, bands, shapes, notes and boxes with numbers."""

from __future__ import annotations

import numpy as np

from results.figure_builder.core.legends import merge_legend
from results.figure_builder.core.report import summary_text
from results.figure_builder.core.values import float_or_none


def annotate(ax, panel):
    """Draw the panel's free text annotations, with optional arrows."""
    for index, a in enumerate(panel.get('annotations') or []):
        text = a.get('text') or ''
        if not text.strip():
            continue
        coords = 'data' if a.get('coords') == 'data' else 'axes fraction'
        x = float_or_none(a.get('x'))
        y = float_or_none(a.get('y'))
        if x is None or y is None:
            continue
        kw = {'fontsize': float_or_none(a.get('size')) or 'medium',
              'color': a.get('color') or '#222222',
              'fontweight': 'bold' if a.get('bold') else 'normal',
              'fontstyle': 'italic' if a.get('italic') else 'normal',
              'ha': a.get('ha') or 'left', 'va': a.get('va') or 'center', 'rotation': a.get('turn') or 0, 'zorder': 20}
        if a.get('box'):
            kw['bbox'] = {'boxstyle': 'round,pad=0.3', 'fc': 'white', 'ec': '#999999', 'lw': 0.6}
        ax_, ay_ = float_or_none(a.get('arrow_x')), float_or_none(a.get('arrow_y'))
        if ax_ is not None and ay_ is not None:
            t = ax.annotate(text, xy=(ax_, ay_), xytext=(x, y), xycoords=coords,
                            textcoords=coords, arrowprops={'arrowstyle': '->', 'color': kw['color'],
                                                           'lw': 1}, **kw)
        else:
            t = ax.annotate(text, xy=(x, y), xycoords=coords, **kw)
        t._fb_annotation = index


def count_label(panel, default='Particle count') -> str:
    """Axis label for counted particles, in particles per mL when asked."""
    return 'Particles/mL' if panel.get('per_ml') else default


BANDS = {'none': 'None', 'sd1': 'Mean ± 1 SD', 'sd2': 'Mean ± 2 SD', 'iqr': 'Median ± IQR (Q1–Q3)',
         'p5': 'P5 – P95', 'p1': 'P1 – P99'}
"""Statistical ranges that can be shaded behind a chart."""


def band_range(values, kind):
    """``(low, high, label)`` of a :data:`BANDS` range, or None."""
    v = np.asarray(values, dtype=float)
    v = v[np.isfinite(v)]
    if kind not in BANDS or kind == 'none' or v.size < 2:
        return None
    if kind in ('sd1', 'sd2'):
        k = 1 if kind == 'sd1' else 2
        m, sd = float(np.mean(v)), float(np.std(v, ddof=1))
        return m - k * sd, m + k * sd, BANDS[kind]
    if kind == 'iqr':
        lo, hi = np.percentile(v, [25, 75])
    elif kind == 'p5':
        lo, hi = np.percentile(v, [5, 95])
    else:
        lo, hi = np.percentile(v, [1, 99])
    return float(lo), float(hi), BANDS[kind]


def draw_marks(ax, panel, values, vertical: bool):
    """Shaded statistic band and detection-limit line of a panel.

    Args:
        values: The plotted values pooled over visible groups (for the band).
        vertical: True when the values run along X (histograms), so marks
            are vertical; False when they run along Y (box, bar, strip...).
    """
    pooled = np.concatenate([np.asarray(v, dtype=float).ravel() for v in values]) if len(values) else np.array([])
    band = band_range(pooled, panel.get('stat_band') or 'none')
    color = panel.get('band_color') or '#9ca3af'
    from matplotlib import transforms
    if band is not None:
        lo, hi, label = band
        scale = ax.get_xscale() if vertical else ax.get_yscale()
        if scale == 'log':
            lo = max(lo, 1e-12)
        if vertical:
            ax.axvspan(lo, hi, color=color, alpha=0.22, lw=0, zorder=0.5, label=label)
        else:
            ax.axhspan(lo, hi, color=color, alpha=0.22, lw=0, zorder=0.5, label=label)
    dl = float_or_none(panel.get('dl_value'))
    if dl is not None:
        shown = float_or_none(panel.get('dl_shown'))
        shown = dl if shown is None else shown
        text = (panel.get('dl_label') or '').strip() or f'DL: {shown:g}'
        dcol = panel.get('dl_color') or '#dc2626'
        if panel.get('marks_in_legend'):
            line = (ax.axvline if vertical else ax.axhline)(dl, color=dcol, lw=1.4, ls='--', zorder=7,
                                                           label=f'{text} ({shown:.3g})')
            merge_legend(ax, panel, [line])
            return
        if vertical:
            ax.axvline(dl, color=dcol, lw=1.4, ls='--', zorder=7)
            t = ax.text(dl, 0.98, f' {text}', transform=transforms.blended_transform_factory(ax.transData,
                        ax.transAxes), ha='left', va='top', color=dcol, fontsize='x-small', zorder=8)
        else:
            ax.axhline(dl, color=dcol, lw=1.4, ls='--', zorder=7)
            t = ax.text(0.99, dl, f'{text} ', transform=transforms.blended_transform_factory(ax.transAxes,
                        ax.transData), ha='right', va='bottom', color=dcol, fontsize='x-small', zorder=8)
        t._fb_cell = True


SHAPE_TYPES = {
    'xband': 'Shaded X range (vertical band)',
    'yband': 'Shaded Y range (horizontal band)',
    'box': 'Shaded rectangle',
    'vline': 'Vertical line',
    'hline': 'Horizontal line',
    'line': 'Line y = slope × x + intercept',
}
"""Kinds of shapes a panel can carry."""

HATCHES = {'': 'None', '//': 'Diagonal', '\\\\': 'Back-diagonal', 'xx': 'Cross', '..': 'Dots',
           '--': 'Horizontal', '||': 'Vertical'}


def draw_shapes(ax, panel):
    """Draw the panel's grey areas, rectangles and reference lines.

    Empty bounds run to the edge of the plot. Shapes are drawn behind the
    data unless their layer is "front"; labelled shapes join the legend.
    The visible range is kept as it was before the shapes were added.

    Returns:
        list: Legend handles of labelled shapes.
    """
    shapes = panel.get('shapes') or []
    if not shapes or getattr(ax, 'name', '') in ('ternary', 'polar'):
        return []
    from matplotlib.patches import Rectangle
    xlim, ylim = ax.get_xlim(), ax.get_ylim()
    handles_out = []
    for sh in shapes:
        kind = sh.get('type') or 'xband'
        color = sh.get('color') or '#9ca3af'
        alpha = float_or_none(sh.get('alpha'))
        alpha = 0.25 if alpha is None else max(0.0, min(1.0, alpha))
        z = 6 if sh.get('layer') == 'front' else 0.6
        label = (sh.get('label') or '').strip() or None
        hatch = sh.get('hatch') or None
        lw = float_or_none(sh.get('width')) or 1.2
        ls = sh.get('style') or '-'
        x1, x2 = float_or_none(sh.get('x1')), float_or_none(sh.get('x2'))
        y1, y2 = float_or_none(sh.get('y1')), float_or_none(sh.get('y2'))
        lo_x, hi_x = sorted(xlim)
        lo_y, hi_y = sorted(ylim)
        artist = None
        if kind == 'xband':
            a, b = (lo_x if x1 is None else x1), (hi_x if x2 is None else x2)
            artist = ax.axvspan(min(a, b), max(a, b), color=color, alpha=alpha, zorder=z, lw=0,
                                hatch=hatch, label=label)
        elif kind == 'yband':
            a, b = (lo_y if y1 is None else y1), (hi_y if y2 is None else y2)
            artist = ax.axhspan(min(a, b), max(a, b), color=color, alpha=alpha, zorder=z, lw=0,
                                hatch=hatch, label=label)
        elif kind == 'box':
            a, b = (lo_x if x1 is None else x1), (hi_x if x2 is None else x2)
            c, d = (lo_y if y1 is None else y1), (hi_y if y2 is None else y2)
            artist = Rectangle((min(a, b), min(c, d)), abs(b - a), abs(d - c), facecolor=color,
                               alpha=alpha, zorder=z, hatch=hatch, label=label,
                               edgecolor=color if hatch else 'none', lw=0.8 if hatch else 0)
            ax.add_patch(artist)
        elif kind == 'vline' and x1 is not None:
            artist = ax.axvline(x1, color=color, lw=lw, ls=ls, zorder=z, label=label,
                                alpha=max(alpha, 0.6))
        elif kind == 'hline' and y1 is not None:
            artist = ax.axhline(y1, color=color, lw=lw, ls=ls, zorder=z, label=label,
                                alpha=max(alpha, 0.6))
        elif kind == 'line':
            slope = float_or_none(sh.get('slope'))
            icpt = float_or_none(sh.get('intercept')) or 0.0
            slope = 1.0 if slope is None else slope
            if ax.get_xscale() == 'log':
                xs = np.logspace(np.log10(max(lo_x, 1e-300)), np.log10(hi_x), 200)
            else:
                xs = np.linspace(lo_x, hi_x, 200)
            artist, = ax.plot(xs, slope * xs + icpt, color=color, lw=lw, ls=ls, zorder=z,
                              label=label, alpha=max(alpha, 0.6))
        if artist is not None and label:
            handles_out.append(artist)
            if sh.get('text'):
                _shape_text(ax, kind, label, color, (x1, x2, y1, y2), (lo_x, hi_x, lo_y, hi_y))
    ax.set_xlim(xlim)
    ax.set_ylim(ylim)
    return handles_out


def _shape_text(ax, kind, label, color, bounds, limits):
    """Write a shape's label on the plot, next to the line or inside the band."""
    from matplotlib import transforms
    x1, x2, y1, y2 = bounds
    lo_x, hi_x, lo_y, hi_y = limits
    kw = {'color': color, 'fontsize': 'x-small', 'zorder': 8}
    if kind == 'vline':
        t = ax.text(x1, 0.98, f' {label}', transform=transforms.blended_transform_factory(ax.transData,
                    ax.transAxes), ha='left', va='top', **kw)
    elif kind == 'hline':
        t = ax.text(0.99, y1, f'{label} ', transform=transforms.blended_transform_factory(ax.transAxes,
                    ax.transData), ha='right', va='bottom', **kw)
    elif kind == 'xband':
        a, b = (lo_x if x1 is None else x1), (hi_x if x2 is None else x2)
        mid = np.sqrt(a * b) if ax.get_xscale() == 'log' and a > 0 and b > 0 else (a + b) / 2
        t = ax.text(mid, 0.98, label, transform=transforms.blended_transform_factory(ax.transData,
                    ax.transAxes), ha='center', va='top', **kw)
    elif kind == 'yband':
        a, b = (lo_y if y1 is None else y1), (hi_y if y2 is None else y2)
        mid = np.sqrt(a * b) if ax.get_yscale() == 'log' and a > 0 and b > 0 else (a + b) / 2
        t = ax.text(0.01, mid, label, transform=transforms.blended_transform_factory(ax.transAxes,
                    ax.transData), ha='left', va='center', **kw)
    elif kind == 'box':
        t = ax.text(min(x1 if x1 is not None else lo_x, x2 if x2 is not None else hi_x),
                    max(y1 if y1 is not None else lo_y, y2 if y2 is not None else hi_y), f' {label}',
                    ha='left', va='top', **kw)
    else:
        return
    t._fb_cell = True


def draw_summary_box(ax, panel, items, kind=None):
    """Put a small statistics box inside the plot when the panel asks for one.

    ``kind`` says what the values are, see :func:`kind_of_values`.
    """
    if not panel.get('summary_box') or not items:
        return
    text = summary_text(items, kind)
    if not text:
        return
    loc = panel.get('summary_loc') or 'upper right'
    pos = {'upper right': (0.98, 0.98, 'right', 'top'), 'upper left': (0.02, 0.98, 'left', 'top'),
           'lower right': (0.98, 0.02, 'right', 'bottom'),
           'lower left': (0.02, 0.02, 'left', 'bottom')}.get(loc, (0.98, 0.98, 'right', 'top'))
    t = ax.text(pos[0], pos[1], text, transform=ax.transAxes, ha=pos[2], va=pos[3],
                fontsize='x-small', zorder=20, linespacing=1.4,
                bbox={'boxstyle': 'round,pad=0.4', 'fc': 'white', 'ec': '#d0d5dd', 'lw': 0.6,
                      'alpha': 0.92})
    t._fb_cell = True
