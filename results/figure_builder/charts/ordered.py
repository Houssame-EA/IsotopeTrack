"""Ordered map: where each isotope sits along an ordered series of samples."""

from __future__ import annotations

import numpy as np

from results.figure_builder.core.axes import xtick_rotation
from results.figure_builder.core.colorbars import add_colorbar
from results.figure_builder.core.colors import cmap_name, ink
from results.figure_builder.core.expressions import ExpressionError, evaluate, plain
from results.figure_builder.core.groups import base_mask, item_exprs, item_label
from results.figure_builder.core.ordering import merge_replicates, ordered_positions
from results.figure_builder.core.report import handles

PEAK_COLOR = '#f59e0b'
"""Outline of the cell where each isotope is highest."""


def ordered_summary(panel: dict, table) -> dict:
    """The share of particles containing each isotope at every position of the series.

    Args:
        panel: The panel settings.
        table: The particle table.

    Returns:
        dict with ``positions``, ``items`` (expressions kept, ordered by where
        along the series they sit), ``share`` (% of particles containing each
        item, items × positions, the mean of the replicates), ``count``
        (particles containing it), ``min_n`` and ``particles``.

    Raises:
        ExpressionError: With fewer than two positions or no item to show.
    """
    mask = base_mask(panel, table)
    if not mask.any():
        raise ExpressionError('No particles left after the filter')
    sample = np.array([str(s) for s in table.column('sample')], dtype=object)
    replicate = np.array([str(s) for s in table.column('replicate')], dtype=object)
    names = list(dict.fromkeys(sample[mask].tolist()))
    merged = merge_replicates(names) if panel.get('omap_merge', True) else {n: n for n in names}
    position = np.array([merged.get(s, s) for s in sample], dtype=object)
    try:
        positions = ordered_positions([merged[n] for n in names], panel.get('omap_order'))
    except ValueError as exc:
        raise ExpressionError(str(exc)) from exc
    if len(positions) < 2:
        raise ExpressionError('An ordered map needs at least two samples (or positions)')

    exprs = item_exprs(panel, table)
    present = np.column_stack([np.nan_to_num(np.asarray(evaluate(e, table), dtype=float)) > 0
                               for e in exprs])
    share = np.zeros((len(exprs), len(positions)))
    count = np.zeros_like(share, dtype=int)
    for j, name in enumerate(positions):
        here = mask & (position == name)
        keys = sample[here] + '\x00' + replicate[here]
        rows = np.flatnonzero(here)
        fractions = [100.0 * present[rows[keys == key]].mean(axis=0)
                     for key in dict.fromkeys(keys.tolist())]
        share[:, j] = np.mean(fractions, axis=0)
        count[:, j] = present[rows].sum(axis=0)

    min_n = max(1, int(panel.get('omap_min_n') or 1))
    min_share = float(panel.get('omap_min_share') or 0)
    keep = np.flatnonzero(((share >= min_share) & (count >= min_n)).any(axis=1))
    if not keep.size:
        raise ExpressionError('No isotope reaches the minimum share; lower it')
    visible = np.where(count[keep] >= min_n, share[keep], 0.0)
    centre = (visible * np.arange(len(positions))).sum(axis=1) / visible.sum(axis=1)
    keep = keep[np.argsort(centre, kind='stable')]
    return {'positions': positions, 'items': [exprs[i] for i in keep], 'share': share[keep],
            'count': count[keep], 'min_n': min_n, 'particles': int(mask.sum())}


def draw_ordered_map(fig, ax, panel, table, report, style):
    """Draw, for every isotope, its share of particles at each position, relative to its peak.

    Rows are ordered from early to late along the series; a box marks the
    position where each isotope is highest and a dot a position with too few
    particles to show.
    """
    data = ordered_summary(panel, table)
    positions, items = data['positions'], data['items']
    share, count = data['share'], data['count']
    n_pos, n_items = len(positions), len(items)
    shown = count >= data['min_n']
    peak = np.where(shown, share, 0.0).max(axis=1)
    relative = np.ma.masked_where(~shown, share / peak[:, None])

    image = ax.imshow(relative, cmap=cmap_name(panel), vmin=0, vmax=1, aspect='auto',
                      interpolation='nearest')
    rows = [item_label(panel, e, table, style, short=True) for e in items]
    columns = [(panel.get('group_labels') or {}).get(p, p) for p in positions]
    rotation = xtick_rotation(panel)
    ax.set_xticks(range(n_pos))
    ha = 'right' if 0 < rotation < 90 else 'left' if -90 < rotation < 0 else 'center'
    ax.set_xticklabels(columns, rotation=rotation, ha=ha, rotation_mode='anchor', fontsize='small')
    ax.set_yticks(range(n_items))
    ax.set_yticklabels(rows, fontsize='small')
    ax.set_xlim(-0.5, n_pos - 0.5)
    ax.tick_params(length=0)
    for side in ax.spines.values():
        side.set_visible(False)
    if panel.get('title'):
        ax.set_title(panel['title'], fontweight='bold')
    if panel.get('x_label'):
        ax.set_xlabel(panel['x_label'])

    dark = ink()
    for i in range(n_items):
        for j in range(n_pos):
            if not shown[i, j]:
                ax.text(j, i, '·', ha='center', va='center', color=dark, fontsize='small')
        j = int(np.argmax(np.where(shown[i], share[i], -1.0)))
        ax.plot([j - 0.5, j + 0.5, j + 0.5, j - 0.5, j - 0.5],
                [i - 0.5, i - 0.5, i + 0.5, i + 0.5, i - 0.5], color=PEAK_COLOR, lw=1.4,
                clip_on=False)

    add_colorbar(fig, ax, image, panel, report, 'Share of particles, relative to the row maximum')
    handles(report, panel)['matrix'] = {
        'values': np.where(shown, share, np.nan), 'rows': rows, 'cols': columns,
        'label': '% of particles', 'n': count, 'p': None}
    report.counts[panel['id']] = data['particles']
    report.stats.append(f'Ordered map: {n_pos} positions, {n_items} isotopes; order: '
                        + ' → '.join(positions))
    for i, expr in enumerate(items):
        where = positions[int(np.argmax(np.where(shown[i], share[i], -1.0)))]
        report.stats.append(f'{plain(item_label(panel, expr, table, style, short=True))}: highest '
                            f'at {where} ({peak[i]:.1f}% of particles)')
