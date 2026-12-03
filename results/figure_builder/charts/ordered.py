"""Ordered map: how the particles change along an ordered series of samples."""

from __future__ import annotations

import numpy as np
from matplotlib.colors import to_rgb

from results.figure_builder.core.common import (
    add_colorbar,
    base_mask,
    cmap_name,
    handles,
    ink,
    item_exprs,
    item_label,
    panel_palette,
    xtick_rotation,
)
from results.figure_builder.core.expressions import ExpressionError, evaluate, plain
from results.figure_builder.core.ordering import merge_replicates, ordered_positions

MIX_NAMES = ('1 isotope', '2', '3', '4 or more')
"""Classes of the isotopes-per-particle strip."""

STRIP_SHARE = 0.15
"""Height of each strip above the map, as a fraction of the panel."""

GAP_SHARE = 0.075
"""Space above the map and between strips, as a fraction of the panel."""


def ordered_summary(panel: dict, table) -> dict:
    """Per-position and per-replicate numbers behind the ordered map.

    Args:
        panel: The panel settings.
        table: The particle table.

    Returns:
        dict with ``positions``, ``items`` (expressions kept, ordered by where
        along the series they sit), ``share`` (% of particles containing each
        item, items × positions, the mean of the replicates), ``count``
        (particles containing it), ``q`` (Benjamini-Hochberg q of a
        Kruskal-Wallis test across positions, NaN when not testable),
        ``replicate_n`` (particles of every replicate, per position) and
        ``mix`` (positions × 4, % of particles with 1, 2, 3 and 4+ isotopes).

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
    carried = np.zeros(len(table), dtype=int)
    for label in table.labels:
        carried += np.nan_to_num(table.column(label)) > 0

    share = np.zeros((len(exprs), len(positions)))
    count = np.zeros_like(share, dtype=int)
    per_replicate: list[list[np.ndarray]] = []
    replicate_n: list[list[int]] = []
    mix = np.zeros((len(positions), len(MIX_NAMES)))
    for j, name in enumerate(positions):
        here = mask & (position == name)
        keys = sample[here] + '\x00' + replicate[here]
        rows = np.flatnonzero(here)
        fractions, sizes = [], []
        for key in dict.fromkeys(keys.tolist()):
            members = rows[keys == key]
            fractions.append(100.0 * present[members].mean(axis=0))
            sizes.append(int(members.size))
        per_replicate.append(fractions)
        replicate_n.append(sizes)
        share[:, j] = np.mean(fractions, axis=0)
        count[:, j] = present[rows].sum(axis=0)
        classes = np.clip(carried[rows], 0, len(MIX_NAMES))
        found = np.bincount(classes, minlength=len(MIX_NAMES) + 1)[1:]
        mix[j] = 100.0 * found / max(found.sum(), 1)

    min_n = max(1, int(panel.get('omap_min_n') or 1))
    min_share = float(panel.get('omap_min_share') or 0)
    keep = np.flatnonzero(((share >= min_share) & (count >= min_n)).any(axis=1))
    if not keep.size:
        raise ExpressionError('No isotope reaches the minimum share; lower it')
    visible = np.where(count[keep] >= min_n, share[keep], 0.0)
    centre = (visible * np.arange(len(positions))).sum(axis=1) / visible.sum(axis=1)
    keep = keep[np.argsort(centre, kind='stable')]
    return {'positions': positions, 'items': [exprs[i] for i in keep], 'share': share[keep],
            'count': count[keep], 'q': _position_test(per_replicate, keep),
            'replicate_n': replicate_n, 'mix': mix, 'min_n': min_n, 'particles': int(mask.sum())}


def _position_test(per_replicate, keep) -> np.ndarray:
    """q of "the share differs between positions" for the kept items.

    Replicates are the observations. Positions with a single replicate are
    left out, and with fewer than two usable positions every q is NaN.
    """
    from scipy.stats import false_discovery_control, kruskal
    usable = [np.asarray(r) for r in per_replicate if len(r) >= 2]
    p = np.full(len(keep), np.nan)
    if len(usable) >= 2:
        for row, item in enumerate(keep):
            groups = [u[:, item] for u in usable]
            if np.ptp(np.concatenate(groups)) > 0:
                p[row] = kruskal(*groups).pvalue
    q = np.full_like(p, np.nan)
    tested = np.isfinite(p)
    if tested.any():
        q[tested] = false_discovery_control(p[tested])
    return q


def _blend(color, other, amount):
    """*color* mixed towards *other* by *amount* (0 to 1)."""
    a, b = np.array(to_rgb(color)), np.array(to_rgb(other))
    return tuple(a + (b - a) * amount)


def _q_text(q: float) -> str:
    """A q value for the side column."""
    if not np.isfinite(q):
        return '–'
    return '<0.001' if q < 0.001 else f'{q:.3f}'


def _strip(fig, ax, box, positions, title):
    """A small axis above the map that shares its positions."""
    top = fig.add_axes(box)
    top.set_zorder(ax.get_zorder() + 0.1)
    top.set_facecolor(ax.get_facecolor())
    top.set_xlim(-0.5, len(positions) - 0.5)
    top.set_xticks(range(len(positions)))
    top.tick_params(labelbottom=False)
    for side in ('top', 'right'):
        top.spines[side].set_visible(False)
    top.annotate(title, (0, 1), xycoords='axes fraction', xytext=(0, 4),
                 textcoords='offset points', ha='left', va='bottom', fontsize='small')
    return top


def draw_ordered_map(fig, ax, panel, table, report, style):
    """Draw the map of isotopes along the series, with its two summary strips.

    The map shows, for every isotope, the share of particles containing it at
    each position relative to the isotope's own highest share; rows are ordered
    from early to late along the series. Above it, the particles of every
    replicate and how many isotopes the particles carry.
    """
    data = ordered_summary(panel, table)
    positions, items = data['positions'], data['items']
    share, count, q = data['share'], data['count'], data['q']
    n_pos, n_items = len(positions), len(items)
    shown = count >= data['min_n']
    peak = np.where(shown, share, 0.0).max(axis=1)
    relative = np.ma.masked_where(~shown, share / peak[:, None])

    strips = [name for name, key in (('counts', 'omap_counts'), ('mix', 'omap_mix'))
              if panel.get(key, True)]
    box = ax.get_position()
    strip_h, gap = STRIP_SHARE * box.height, GAP_SHARE * box.height
    map_h = box.height - len(strips) * (strip_h + gap) - (gap if strips else 0)
    ax.set_position([box.x0, box.y0, box.width, map_h])

    accent = panel_palette(panel)[0]
    background = ax.get_facecolor()[:3]
    dark = ink()
    extra = []
    level = box.y0 + map_h + gap
    for name in reversed(strips):
        place = [box.x0, level, box.width, strip_h]
        level += strip_h + gap
        if name == 'counts':
            top = _strip(fig, ax, place, positions, 'Particles per replicate (bar: median)')
            top.bar(range(n_pos), [np.median(s) for s in data['replicate_n']], width=0.7,
                    color=accent)
            for j, sizes in enumerate(data['replicate_n']):
                spread = np.linspace(-0.2, 0.2, len(sizes)) if len(sizes) > 1 else [0.0]
                top.plot(j + np.asarray(spread), sizes, 'o', ms=2.8, color=dark, ls='none')
        else:
            top = _strip(fig, ax, place, positions, 'Isotopes per particle (% of particles)')
            shades = [_blend(accent, background, 0.65), _blend(accent, background, 0.3), accent,
                      _blend(accent, dark, 0.6)]
            base = np.zeros(n_pos)
            for k, label in enumerate(MIX_NAMES):
                top.bar(range(n_pos), data['mix'][:, k], bottom=base, width=0.7, color=shades[k],
                        label=label)
                base += data['mix'][:, k]
            top.set_ylim(0, 100)
            top.legend(loc='center left', bbox_to_anchor=(1.01, 0.5), frameon=False,
                       fontsize='x-small', handlelength=1.0, borderaxespad=0)
        top.tick_params(labelsize='small')
        extra.append(top)
    if panel.get('title'):
        (extra[-1] if extra else ax).set_title(panel['title'], loc='center', fontweight='bold',
                                               pad=22)

    image = ax.imshow(relative, cmap=cmap_name(panel), vmin=0, vmax=1, aspect='auto',
                      interpolation='nearest')
    rows = [item_label(panel, e, table, style, short=True) for e in items]
    columns = [(panel.get('group_labels') or {}).get(p, p) for p in positions]
    rotation = xtick_rotation(panel)
    ax.set_xticks(range(n_pos))
    ax.set_xticklabels(columns, rotation=rotation, ha='right' if 0 < rotation < 90 else 'center',
                       rotation_mode='anchor', fontsize='small')
    ax.set_yticks(range(n_items))
    ax.set_yticklabels(rows, fontsize='small')
    ax.set_xlim(-0.5, n_pos - 0.5)
    ax.tick_params(length=0)
    for side in ax.spines.values():
        side.set_visible(False)
    if panel.get('x_label'):
        ax.set_xlabel(panel['x_label'])

    for i in range(n_items):
        for j in range(n_pos):
            if not shown[i, j]:
                ax.text(j, i, '·', ha='center', va='center', color=dark, fontsize='small')
        j = int(np.argmax(np.where(shown[i], share[i], -1.0)))
        ax.plot([j - 0.5, j + 0.5, j + 0.5, j - 0.5, j - 0.5],
                [i - 0.5, i - 0.5, i + 0.5, i + 0.5, i - 0.5], color='#f59e0b', lw=1.4,
                clip_on=False)

    side_columns = [('peak %', 22, [f'{v:.1f}' for v in peak])]
    if panel.get('omap_test', True):
        side_columns.append(('differs q', 68, [_q_text(v) for v in q]))
    for header, offset, values in side_columns:
        ax.annotate(header, (1, 1), xycoords='axes fraction', xytext=(offset, 3),
                    textcoords='offset points', ha='center', va='bottom', fontsize='x-small',
                    fontweight='bold')
        for i, value in enumerate(values):
            ax.annotate(value, (1, i), xycoords=('axes fraction', 'data'), xytext=(offset, 0),
                        textcoords='offset points', ha='center', va='center', fontsize='x-small')

    bar_panel = dict(panel)
    if bar_panel.get('cbar_loc') in (None, '', 'right'):
        bar_panel['cbar_loc'] = 'bottom'
    add_colorbar(fig, ax, image, bar_panel, report, 'Share of particles, relative to the row maximum')
    record = handles(report, panel)
    record['cbar_panel'] = bar_panel
    record['extra_axes'] = extra
    record['matrix'] = {'values': np.where(shown, share, np.nan), 'rows': rows, 'cols': columns,
                        'label': '% of particles', 'n': count, 'p': None}
    report.counts[panel['id']] = data['particles']
    report.stats.append(f'Ordered map: {n_pos} positions, {n_items} isotopes; order: '
                        + ' → '.join(positions))
    for i, expr in enumerate(items):
        where = positions[int(np.argmax(np.where(shown[i], share[i], -1.0)))]
        test = f', differs between positions q = {_q_text(q[i])}' if np.isfinite(q[i]) else ''
        report.stats.append(f'{plain(item_label(panel, expr, table, style, short=True))}: highest at '
                            f'{where} ({peak[i]:.1f}% of particles){test}')
    if panel.get('omap_test', True):
        if np.isfinite(q).any():
            report.stats.append('q: Kruskal-Wallis across positions on the replicate shares, '
                                'Benjamini-Hochberg corrected')
        else:
            report.stats.append('No test: at least two positions need two or more replicates')
