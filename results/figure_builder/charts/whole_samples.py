"""Charts about whole samples: which are alike, enough particles, number and mass, and the difference of two samples."""

from __future__ import annotations

import numpy as np

from results.figure_builder.charts.matrices import cell_fontsize
from results.figure_builder.core import whole_samples as W
from results.figure_builder.core.axes import style_axes
from results.figure_builder.core.colors import ink
from results.figure_builder.core.expressions import (
    ExpressionError,
    evaluate,
    plain,
    split_list,
)
from results.figure_builder.core.groups import item_label, resolve_groups
from results.figure_builder.core.legends import add_legend, label_n
from results.figure_builder.core.report import handles

COVER_MODES = {'curve': 'How the share of known kinds grows', 'needed': 'Particles measured and needed'}
"""What an "Enough particles" panel shows."""

NM_ROWS = {'elements': 'Elements', 'groups': 'Groups (samples, classes, rules)'}
"""What the rows of a "Number and mass" panel are."""

GREY = '#8a939e'
"""The colour of what is not clear, and of the number of particles."""

FARTHEST = 5.0
"""log2 of the largest ratio that is drawn; larger ones are arrows at the edge."""

CURVE_POINTS = 30
"""Points of a curve."""


def _elements(panel, table):
    """The isotopes of the panel, or the most frequent isotope of each element, and which particles have them.

    Returns:
        ``(expressions, particles × expressions)``.
    """
    def has(expression):
        return np.nan_to_num(np.asarray(evaluate(expression, counts), dtype=float)) > 0
    counts, chosen = table.view('Counts'), split_list(panel.get('isotopes') or '')

    def work_out():
        names = chosen or list(table.labels)
        present = np.column_stack([has(name) for name in names]) if names else np.zeros((len(table), 0), dtype=bool)
        if not chosen:
            keep = W.one_per_element(names, present.sum(axis=0))
            names, present = keep, present[:, [names.index(name) for name in keep]]
        return names, present
    names, present = table.remembered(('whole_samples', tuple(chosen)), work_out)
    if not names:
        raise ExpressionError('No isotope was found in these particles')
    return names, present


def _runs(group, replicate):
    """The runs of a group with enough particles, as ``(name, rows)``."""
    rows = np.flatnonzero(group.mask)
    names = replicate[rows]
    found = [(str(name), rows[names == name]) for name in dict.fromkeys(names.tolist())]
    return [(name, mine) for name, mine in found if len(mine) >= W.FEWEST]


def _shares(present, rows):
    """The percentage of some particles that have each element."""
    return 100.0 * present[rows].mean(axis=0)


def _no_minor(axis):
    from matplotlib.ticker import NullLocator
    axis.set_minor_locator(NullLocator())


def draw_sample_tree(fig, ax, panel, table, report, style):
    """The samples as a tree: those that have the same elements in as many particles are joined first.

    Each leaf is a run, and the runs of a sample have its colour. A sample whose runs are not together has its name
    more than once.
    """
    from scipy.cluster.hierarchy import dendrogram
    names, present = _elements(panel, table)
    groups = [group for group in resolve_groups(panel, table) if group.mask.sum() >= W.FEWEST]
    if len(groups) < 2:
        raise ExpressionError(f'A tree needs two samples or more, with {W.FEWEST} particles each. Choose "By sample" under Groups')
    replicate = table.column('replicate')
    leaves = [(group, name, rows) for group in groups for name, rows in _runs(group, replicate)] if panel.get('tree_runs', True) else []
    if len({group.key for group, _name, _rows in leaves}) < len(groups) or len(leaves) > W.MOST_LEAVES:
        leaves = [(group, group.label, np.flatnonzero(group.mask)) for group in groups]
    keep = W.compared_elements([_shares(present, group.mask) for group in groups])
    if not keep.size:
        raise ExpressionError('No element is in 1% of the particles of a sample')
    tree = W.tree_of([_shares(present, rows)[keep] for _group, _name, rows in leaves], [group.key for group, _name, _rows in leaves],
                     [name for _group, name, _rows in leaves])
    drawn = dendrogram(tree.merges, no_plot=True, distance_sort=False)
    width = float(panel.get('line_width') or 1.6)
    for down, across in zip(drawn['icoord'], drawn['dcoord']):
        ax.plot(across, down, color=ink('#6b7280'), lw=width, solid_capstyle='butt', zorder=2)
    at = 5 + 10 * np.arange(len(tree.order))
    longest = float(tree.merges[:, 2].max()) or 1.0
    size = min(9.0, 0.7 * 72 * ax.get_position().height * fig.get_figheight() / len(at))
    for y, leaf in zip(at, tree.order):
        ax.plot([-0.03 * longest], [y], marker='s', ms=size, mew=0, color=leaves[leaf][0].color, clip_on=False, zorder=3)
    blocks = []
    for y, leaf in zip(at, tree.order):
        group = leaves[leaf][0]
        if blocks and blocks[-1][0].key == group.key:
            blocks[-1][1].append(y)
        else:
            blocks.append((group, [y]))
    ax.set_xlim(1.03 * longest, -0.06 * longest)
    ax.set_ylim(10 * len(at), 0)
    ax.set_yticks([float(np.mean(ys)) for _group, ys in blocks], [group.label for group, _ys in blocks],
                  fontsize=None if len(blocks) <= 14 else cell_fontsize(fig, ax, 1, len(blocks)))
    _no_minor(ax.yaxis)
    report.counts[panel['id']] = int(sum(len(rows) for _group, _name, rows in leaves))
    report.stats.append(f'Tree of {len(groups)} samples with {len(leaves)} leaves; Hellinger distance of the share of particles with '
                        f'each of {len(keep)} elements, average linkage')
    if tree.broken:
        called = {group.key: group.label for group in groups}
        report.stats.append(f"Runs that are not together: {', '.join(called[name] for name in tree.broken)}")
    style_axes(ax, panel, table, style, x_default='')
    ax.yaxis.tick_right()
    ax.yaxis.set_label_position('right')
    ax.spines['left'].set_visible(False)
    ax.tick_params(axis='y', length=0, pad=6)
    if not panel.get('x_label'):
        ax.set_xlabel('How different')
    handles(report, panel)['samples_in_order'] = [group.key for group, _ys in blocks]


def draw_enough(fig, ax, panel, table, report, style):
    """Whether enough particles were measured to know the kinds of particles in each group."""
    _names, present = _elements(panel, table)
    level = min(99.9, max(1.0, float(panel.get('cover_level') or W.ENOUGH)))
    rows = []
    for group in resolve_groups(panel, table):
        counts = W.kinds_of(present[group.mask])
        if counts.sum() >= W.FEWEST:
            rows.append((group, counts, W.particles_needed(counts, level)))
    if not rows:
        raise ExpressionError(f'No group has {W.FEWEST} particles')
    for group, counts, needed in rows:
        after = f'{needed:,} particles are needed for {level:g}%' if needed else f'{level:g}% was not reached'
        report.stats.append(f'{group.label}: {int(counts.sum()):,} particles of {len(counts):,} kinds; {W.known_share(counts):.1f}% of the '
                            f'next particles would be of a known kind (Good, 1953); {after}')
    report.counts[panel['id']] = int(sum(counts.sum() for _group, counts, _needed in rows))
    if panel.get('cover_mode') == 'needed':
        _needed_dots(fig, ax, panel, table, style, rows, level)
        return
    lowest = level
    for group, counts, _needed in rows:
        total = int(counts.sum())
        steps = np.unique(np.geomspace(min(W.FEWEST, total), total, CURVE_POINTS).astype(int))
        share = [W.known_share(counts, int(step)) for step in steps]
        lowest = min(lowest, *share)
        ax.plot(steps, share, color=group.color, lw=float(panel.get('line_width') or 1.6) * 1.25, label=label_n(group, total, panel))
        ax.plot(steps[-1:], share[-1:], 'o', ms=5, color=group.color)
    ax.axhline(level, color=ink('#374151'), lw=1, ls='--', zorder=1)
    ax.set_xscale('log')
    ax.set_ylim(max(0.0, lowest - 3), 101)
    style_axes(ax, panel, table, style)
    if not panel.get('x_label'):
        ax.set_xlabel('Particles measured')
    if not panel.get('y_label'):
        ax.set_ylabel('% of the next particles known')
    add_legend(ax, panel)


def _needed_dots(fig, ax, panel, table, style, rows, level):
    """How many particles each group has, and how many it needs, on a log axis."""
    at = np.arange(len(rows), dtype=float)
    total = [int(counts.sum()) for _group, counts, _needed in rows]
    size = min(10.0, 0.5 * 72 * ax.get_position().height * fig.get_figheight() / len(rows))
    small = None if len(rows) <= 14 else cell_fontsize(fig, ax, 1, len(rows))
    reached = [(y, needed, many) for y, many, (_group, _counts, needed) in zip(at, total, rows) if needed]
    for y, needed, many in reached:
        ax.plot([needed, many], [y, y], color='#d5dae1', lw=max(1.5, size * 0.4), zorder=1)
    ax.plot(total, at, 'o', ms=size, color=GREY, ls='none', label='measured', zorder=3)
    ax.plot([needed for _y, needed, _many in reached], [y for y, _needed, _many in reached], 'o', ms=size, ls='none',
            color=panel.get('color') or '#2a78d6', label=f'needed for {level:g}%', zorder=4)
    for y, many, (_group, _counts, needed) in zip(at, total, rows):
        if not needed:
            ax.annotate('too few', (many, y), xytext=(size * 0.5 + 4, 0), textcoords='offset points', va='center', fontsize=small or 'small', color=ink('#374151'))
    ax.set_xscale('log')
    ax.set_yticks(at, [group.label for group, _counts, _needed in rows], fontsize=small)
    ax.set_ylim(len(rows) - 0.4, -0.6)
    _no_minor(ax.yaxis)
    style_axes(ax, panel, table, style)
    if not panel.get('x_label'):
        ax.set_xlabel('Particles')
    add_legend(ax, panel)


def draw_number_mass(fig, ax, panel, table, report, style):
    """How many particles have an element, next to how much of the measured mass it is."""
    names, present = _elements(panel, table)
    grams = table.view('Element Mass (fg)')
    mass = np.column_stack([np.nan_to_num(np.asarray(evaluate(name, grams), dtype=float)) for name in names])
    groups = resolve_groups(panel, table)
    rows, of_groups = [], panel.get('nm_rows') == 'groups'
    if of_groups:
        wanted = (split_list(panel.get('value') or '') or names[:1])[0]
        if wanted not in names:
            raise ExpressionError(f'{wanted} is not one of the isotopes of this panel')
        for group in groups:
            both = W.number_and_mass(present[group.mask], mass[group.mask])
            if both:
                rows.append((group.label, both[0][names.index(wanted)], both[1][names.index(wanted)]))
    else:
        mine = np.logical_or.reduce([group.mask for group in groups]) if groups else np.zeros(len(table), dtype=bool)
        both = W.number_and_mass(present[mine], mass[mine])
        if both:
            order = [at for at in np.argsort(-(both[0] + both[1]), kind='stable') if both[1][at] > 0][:max(1, int(panel.get('top_n') or 15))]
            rows = [(item_label(panel, names[at], table, style, short=True), both[0][at], both[1][at]) for at in order]
    if not rows:
        raise ExpressionError('These particles have no mass. Do the sensitivity calibration first')
    at = np.arange(len(rows), dtype=float)
    number, weight = (np.array([row[place] for row in rows]) for place in (1, 2))
    size = min(10.0, 0.5 * 72 * ax.get_position().height * fig.get_figheight() / len(rows))
    ax.hlines(at, number, weight, color='#d5dae1', lw=max(1.5, size * 0.4), zorder=1)
    what = item_label(panel, wanted, table, style, short=True) if of_groups else 'it'
    ax.plot(number, at, 'o', ms=size, color=GREY, label=f'% of the particles that have {what}', zorder=3)
    ax.plot(weight, at, 'o', ms=size, color=panel.get('color') or '#2a78d6', label=f'% of the measured mass that is {what}', zorder=4)
    ax.set_yticks(at, [row[0] for row in rows], fontsize=None if len(rows) <= 14 else cell_fontsize(fig, ax, 1, len(rows)))
    ax.set_ylim(len(rows) - 0.4, -0.6)
    ax.set_xlim(left=0)
    _no_minor(ax.yaxis)
    report.counts[panel['id']] = int(sum(group.mask.sum() for group in groups))
    for name, share, part in rows:
        report.stats.append(f'{plain(name)}: {share:.1f}% of the particles, {part:.1f}% of the mass')
    style_axes(ax, panel, table, style)
    if not panel.get('x_label'):
        ax.set_xlabel('%')
    add_legend(ax, panel)


def draw_change(fig, ax, panel, table, report, style):
    """How much more, or less, often each element is found in the second group than in the first."""
    from matplotlib.lines import Line2D
    names, present = _elements(panel, table)
    groups = [group for group in resolve_groups(panel, table) if group.mask.sum() >= W.FEWEST]
    if len(groups) < 2:
        raise ExpressionError(f'Two samples are needed, with {W.FEWEST} particles each. Choose "By sample" under Groups')
    first, second = groups[:2]
    replicate = table.column('replicate')

    def runs_of(group):
        runs = [rows for _name, rows in _runs(group, replicate)] or [np.flatnonzero(group.mask)]
        return [present[rows].sum(axis=0) for rows in runs], [len(rows) for rows in runs]
    here, there = runs_of(first), runs_of(second)
    found = W.changes(here, there)
    if not found:
        raise ExpressionError('No element is in 1% of the particles of one of the two')
    found = sorted(sorted(found, key=lambda one: -max(one.first, one.second))[:max(1, int(panel.get('top_n') or 25))], key=lambda one: one.fold)
    size = min(8.0, 0.45 * 72 * ax.get_position().height * fig.get_figheight() / len(found))
    for at, one in enumerate(found):
        color = GREY if not one.clear else second.color if one.fold > 0 else first.color
        ax.plot([one.fold - one.half, one.fold + one.half], [at, at], color=color, lw=max(1.4, size * 0.25), solid_capstyle='butt', zorder=2)
        outside = abs(one.fold) > FARTHEST
        ax.plot([np.sign(one.fold) * FARTHEST if outside else one.fold], [at], ('>' if one.fold > 0 else '<') if outside else 'o', ms=size, color=color, zorder=3)
        report.stats.append(f'{plain(item_label(panel, names[one.at], table, style, short=True))}: {one.first:.1f}% in {first.label}, {one.second:.1f}% in '
                            f'{second.label}, {one.times:.2f} times {"more" if one.fold > 0 else "fewer"} (95% range {2 ** (one.fold - one.half):.2f} to '
                            f'{2 ** (one.fold + one.half):.2f}){"" if one.clear else ", not clear"}')
    ax.axvline(0, color=ink('#374151'), lw=1, zorder=1)
    ax.set_yticks(range(len(found)), [item_label(panel, names[one.at], table, style, short=True) for one in found],
                  fontsize=None if len(found) <= 14 else max(7.5, cell_fontsize(fig, ax, 1, len(found))))
    ax.set_ylim(-0.6, len(found) - 0.4)
    _no_minor(ax.yaxis)
    reach = min(1.04 * FARTHEST, max(1.1, 1.08 * max(abs(one.fold) + min(one.half, 1.0) for one in found)))
    ax.set_xlim(-reach, reach)
    step = 1 if reach < 3.5 else 2
    ticks = [tick for tick in range(-6, 7) if abs(tick) <= reach and tick % step == 0]
    ax.set_xticks(ticks, ['same' if not tick else f'{2 ** abs(tick)}×\n{"more" if tick > 0 else "fewer"}' for tick in ticks])
    _no_minor(ax.xaxis)
    report.counts[panel['id']] = int(first.mask.sum() + second.mask.sum())
    report.stats.append('Range from the runs, never smaller than that of counting' if min(len(here[1]), len(there[1])) > 1 else
                        'Range from counting only, because a sample has one run')
    style_axes(ax, panel, table, style)
    if not panel.get('x_label'):
        ax.set_xlabel('Particles with the element')
    marks = [Line2D([], [], marker='o', ls='none', ms=6, color=color, label=text) for color, text, shown in (
        (second.color, f'more in {second.label}', any(one.clear and one.fold > 0 for one in found)),
        (first.color, f'more in {first.label}', any(one.clear and one.fold < 0 for one in found)),
        (GREY, 'not clear', any(not one.clear for one in found))) if shown]
    add_legend(ax, panel, marks, min_items=1)
