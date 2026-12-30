"""Draws the figure of the app beside the one of the AI, from the values of the check and with the texts of the app."""
from __future__ import annotations

import copy
import textwrap

import matplotlib
import numpy as np
from matplotlib.colors import to_hex, to_rgba
from matplotlib.figure import Figure
from matplotlib.gridspec import GridSpec

from results.ai.check_values import START, pretty
from results.ai.figures import PALETTE, STYLE, style_figure

MOST_ENTRIES = 10
LONGEST = 34
LONGEST_TITLE = 48
LOG_NAMES = {'': '', 'log10': 'log10 of the ', 'ln': 'ln of the '}


def _short(name):
    """A name that fits in a legend."""
    return name if len(name) <= LONGEST else name[:LONGEST - 12] + '…' + name[-11:]


def _color(mark, number):
    """The colour of a series, the same as in the figure of the AI."""
    try:
        color = to_rgba(mark.color)
        if color[3] > 0 and to_hex(color) != '#ffffff':
            return to_hex(color)
    except (TypeError, ValueError):
        pass
    return PALETTE[number % len(PALETTE)]


def _place(figure, ax):
    """An empty plot at the place of a plot of the AI."""
    spec = ax.get_subplotspec()
    grid = spec.get_gridspec() if spec is not None else None
    kind = {'projection': ax.name} if ax.name != 'rectilinear' else {}
    if isinstance(grid, GridSpec):
        mine = GridSpec(grid.nrows, grid.ncols, figure=figure, width_ratios=grid.get_width_ratios(), height_ratios=grid.get_height_ratios())
        return figure.add_subplot(mine[spec.rowspan.start:spec.rowspan.stop, spec.colspan.start:spec.colspan.stop], **kind)
    return figure.add_axes(ax.get_position().bounds, **kind)


def _title(column, log=''):
    return LOG_NAMES[log] + pretty(column)


def _draw(ax, model, number, piece):
    """Draw one series; returns the texts for its axes, across and up, when it has some."""
    kind, mark, first, second, column, group, log = piece
    if kind == 'histogram':
        ax.stairs(second, first, color=_color(mark, number), lw=1.8, orientation='horizontal' if mark.sideways else 'vertical',
                  label=_short(group or mark.name or 'All particles'))
        if mark.fit is not None:
            ax.plot(*(mark.fit[::-1] if mark.sideways else mark.fit), color=_color(mark, number), lw=1.2)
        whole = np.allclose(second, np.round(second), atol=1e-6)
        texts = _title(column, log), 'Particles' if whole else 'Share of the particles'
        return texts[::-1] if mark.sideways else texts
    if kind == 'points':
        ax.scatter(first, second, s=9, alpha=0.7, linewidths=0, color=_color(mark, number), label=_short(group or 'All particles'), rasterized=len(first) > 5000)
        return _title(column[0], log[0]), _title(column[1], log[1])
    if kind == 'box' and mark.names:
        parts = ax.violinplot([second], positions=[mark.place], widths=0.7, orientation='horizontal' if mark.sideways else 'vertical')
        for part in [*parts['bodies'], *(one for name, one in parts.items() if name != 'bodies')]:
            part.set_color(_color(mark, number))
    elif kind == 'box':
        ax.boxplot([second], positions=[mark.place], widths=0.55, showfliers=False, patch_artist=True, manage_ticks=False,
                   orientation='horizontal' if mark.sideways else 'vertical',
                   boxprops={'facecolor': _color(mark, number), 'alpha': 0.55}, medianprops={'color': '#0b0b0b'})
    if kind == 'box':
        return ('', _title(column, log)) if not mark.sideways else (_title(column, log), '')
    if kind == 'curve':
        ax.plot(first, second, color=_color(mark, number), lw=1.6, label=_short(mark.name or group or '') or None,
                drawstyle={0.0: 'default', 0.5: 'steps-mid', 1.0: 'steps-pre'}.get(mark.place, 'default'))
        return _title(column, log), ''
    if kind == 'ternary':
        ax.scatter(*first.T, s=8, alpha=0.6, linewidths=0, color=_color(mark, number), label=_short(group or 'All particles'))
        for corner, label in zip('tlr', column[1]):
            getattr(ax, f'set_{corner}label')(label)
        return None
    if kind == 'grid':
        mesh = ax.hist2d(first, second, bins=(mark.x, mark.low), cmap='viridis', cmin=1)[3]
        ax.figure.colorbar(mesh, ax=ax, label='Particles')
        return _title(column[0], log[0]), _title(column[1], log[1])
    if kind == 'map':
        return _draw_map(ax, model, mark[0], second, column)
    if kind == 'pie':
        sizes = np.nan_to_num(second)
        rest = max(0.0, 1.0 - sizes.sum())
        names = [*mark[0].names, *(['Other'] if rest > 1e-6 and sizes.all() else [])]
        shown = [(_short(name), size, color) for name, size, color in zip(names, (*sizes, rest), (*mark[0].color, '#999999')) if size > 0]
        parts = ax.pie([size for _, size, _ in shown], labels=[name for name, *_ in shown], colors=[color for *_, color in shown])
        for part in parts[0]:
            part.set_label('_nolegend_')
        return None
    return _draw_bars(ax, mark, second, column)


def _draw_bars(ax, series, own, what):
    """Draw numbers with names, as bars or points like the AI did."""
    start, below = 0, {}
    for place, bars in enumerate(series):
        mine = own[start:start + len(bars.y)]
        start += len(bars.y)
        label = _short(bars.name) if bars.name else None
        if bars.ends:
            ax.vlines(bars.x, bars.low, bars.high, color='#0b0b0b', lw=1.2, zorder=3) if not bars.sideways else ax.hlines(bars.x, bars.low, bars.high, color='#0b0b0b', lw=1.2, zorder=3)
        if bars.dots:
            ax.plot(*((mine, bars.x) if bars.sideways else (bars.x, mine)), 'o', ms=6, color=_color(bars, place), label=label)
            continue
        bottom = [below.get(round(float(x), 6), 0.0) for x in bars.x]
        (ax.barh if bars.sideways else ax.bar)(bars.x, mine, bars.width, bottom, color=_color(bars, place), label=label)
        below.update({round(float(x), 6): base + value for x, base, value in zip(bars.x, bottom, np.nan_to_num(mine))})
    what = what[:1].upper() + what[1:]
    if len(what) > LONGEST_TITLE:
        what = textwrap.fill(what, LONGEST_TITLE)
    return (what, '') if series[0].sideways else ('', what)


def _draw_map(ax, model, mark, own, what):
    """Draw a heat map with the colours of the AI."""
    grid = own.reshape(len(mark.rows), len(mark.names))
    source = next((one for one in (*model.images, *model.collections) if one.get_array() is not None and np.size(one.get_array()) == grid.size), None)
    image = ax.imshow(np.ma.masked_invalid(grid), aspect='auto', cmap=source.get_cmap() if source is not None else 'viridis',
                      norm=copy.deepcopy(source.norm) if source is not None else None)
    ax.set_xticks(range(len(mark.names)), [_short(name) for name in mark.names], rotation=90 if len(mark.names) > 6 else 0)
    ax.set_yticks(range(len(mark.rows)), [_short(name) for name in mark.rows])
    ax.figure.colorbar(image, ax=ax, label=textwrap.fill(what[:1].upper() + what[1:], LONGEST_TITLE))
    return None


def _name_places(ax, pieces):
    """Put the names under boxes and bars."""
    known, sideways = {}, False
    for kind, mark, *_ in pieces:
        if kind in ('box', 'bar'):
            known.update({mark.place: mark.name} if kind == 'box' else
                         {float(place): name for one in mark for place, name in zip(one.at, one.names) if name})
            sideways = (mark if kind == 'box' else mark[0]).sideways
    if not known:
        return
    order = sorted(known)
    texts = [_short(known[place]) for place in order]
    crowded = not sideways and len(order) * max(map(len, texts)) > 45
    if crowded:
        ax.set_xticks(order, texts, rotation=30, ha='right', rotation_mode='anchor')
    else:
        (ax.set_yticks if sideways else ax.set_xticks)(order, texts)


def own_figure(model, plots):
    """The figure of the app.

    Args:
        model (matplotlib.figure.Figure): The figure of the AI, for the size, the places and the scales.
        plots (list[tuple[matplotlib.axes.Axes, str, list]]): For each plot its axes, a title and what to draw; without
            anything to draw it stays empty and says that it was not checked.

    Returns:
        matplotlib.figure.Figure: The figure.
    """
    with matplotlib.rc_context(STYLE):
        figure = Figure(figsize=model.get_size_inches(), dpi=100, layout='constrained')
        for theirs, title, pieces in plots:
            ax = _place(figure, theirs)
            if not pieces:
                ax.set_axis_off()
                ax.text(0.5, 0.5, "Not checked", ha='center', va='center', color='#52514e')
                continue
            texts = '', ''
            for number, piece in enumerate(pieces):
                new = _draw(ax, theirs, number, piece) or ('', '')
                texts = texts[0] or new[0], texts[1] or new[1]
            if theirs.name == 'rectilinear' and pieces[0][0] not in ('map', 'pie'):
                ax.set_xlabel(texts[0])
                ax.set_ylabel(texts[1] or _said(pieces))
            ax.set_title(title)
            for name in ('x', 'y') if theirs.name == 'rectilinear' and pieces[0][0] not in ('map', 'pie') else ():
                scale = getattr(theirs, f'get_{name}scale')()
                if scale in ('linear', 'log'):
                    getattr(ax, f'set_{name}scale')(scale)
                getattr(ax, f'set_{name}lim')(getattr(theirs, f'get_{name}lim')())
            _name_places(ax, pieces)
            entries = ax.get_legend_handles_labels()[0]
            if 1 < len(entries) <= MOST_ENTRIES:
                ax.legend()
        style_figure(figure)
    return figure


def drawable(pieces):
    """What of the pieces has something to draw."""
    return [piece for piece in pieces if piece[0] == 'bar' or np.size(piece[3])]


def _said(pieces):
    """The name of the axis up for curves, which count particles or show their share."""
    kind, _, _, second, column, *_ = pieces[0]
    if kind != 'curve':
        return ''
    if column[0] == START and not np.allclose(second, np.round(second), atol=1e-6):
        return 'Particles per second'
    return 'Particles' if np.allclose(second, np.round(second), atol=1e-6) and np.max(second) > 1 else 'Share of the particles'
