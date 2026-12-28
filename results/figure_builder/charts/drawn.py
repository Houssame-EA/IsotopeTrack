"""A figure that was drawn elsewhere, with the changes of the user."""

from __future__ import annotations

import numpy as np

from results.figure_builder.core import drawn
from results.figure_builder.core.axes import style_axes
from results.figure_builder.core.colorbars import add_colorbar
from results.figure_builder.core.colors import cmap_name
from results.figure_builder.core.expressions import ExpressionError
from results.figure_builder.core.legends import add_legend
from results.figure_builder.core.values import float_or_none

RASTER = 20_000
"""More points than this are saved as pixels, also in a drawing."""


def draw_drawn(fig, ax, panel, table, report, style):
    """Every part that is shown, then the axes, the colour bar and the legend."""
    figure = panel.get(drawn.KIND) or {}
    data = figure.get('data') or []
    if not data:
        raise ExpressionError('Send a figure from the AI assistant to fill this panel')
    ax.set_xscale('log' if panel.get('log_x') else 'linear')
    ax.set_yscale('log' if panel.get('log_y') else 'linear')
    ax.margins(x=0.03, y=0.05)
    colored, many = _scale(panel, figure.get('scale')), 0
    mapped = None
    for part in panel.get('parts') or []:
        number = part.get('data')
        if not part.get('show', True):
            continue
        name = part.get('name') or '_nolegend_'
        if number is None:
            _legend_entry(ax, part, name)
            continue
        if not 0 <= int(number) < len(data):
            continue
        entry = data[int(number)]
        for piece in entry['pieces']:
            now = drawn.changed_piece(piece, part, entry['was'])
            artist, count = DRAW[piece['type']](ax, now, colored)
            artist.set_label(name)
            name, many = '_nolegend_', many + count
            if mapped is None and now.get('values') and piece['type'] != 'picture':
                mapped = artist
    report.counts[panel['id']] = many
    _names(ax, panel, figure)
    style_axes(ax, panel, table, style, '', '')
    ax.tick_params(which='both', top=False, right=False)
    if panel.get('aspect_equal'):
        ax.set_aspect('equal', adjustable='box')
    if panel.get('no_axes'):
        ax.set_axis_off()
    if mapped is not None and (figure.get('scale') or {}).get('bar'):
        add_colorbar(fig, ax, mapped, panel, report, (figure.get('scale') or {}).get('label') or '')
    add_legend(ax, panel, min_items=1)


def _scale(panel, scale):
    """What gives values their colours.

    Returns:
        dict: ``cmap`` and ``norm`` for matplotlib; empty when nothing is coloured by a scale.
    """
    if not scale:
        return {}
    import matplotlib
    from matplotlib.colors import LogNorm, Normalize
    low, top = float_or_none(panel.get('c_min')), float_or_none(panel.get('c_max'))
    low, top = scale['low'] if low is None else low, scale['top'] if top is None else top
    log = bool(panel.get('log_color')) and top > 0
    if log and not 0 < low < top:
        low = top / 1000
    if low >= top:
        low, top = scale['low'], scale['top']
    return {'cmap': matplotlib.colormaps[cmap_name(panel)], 'norm': (LogNorm if log else Normalize)(low, top)}


def _names(ax, panel, figure):
    """Names instead of numbers beside the ticks, unless the user chose ticks."""
    from matplotlib.ticker import NullLocator
    for name in figure.get('bare') or ():
        if not panel.get(f'{name}_ticks'):
            getattr(ax, f'set_{name}ticks')([])
    for axis, names, own in ((ax.xaxis, figure.get('x_names'), panel.get('x_ticks')),
                             (ax.yaxis, figure.get('y_names'), panel.get('y_ticks'))):
        if names and not own:
            axis.set_ticks([place for place, _ in names], labels=[label for _, label in names])
            axis.set_minor_locator(NullLocator())


def _transform(ax, piece):
    """What the numbers of a piece mean."""
    return {'across': ax.get_yaxis_transform, 'up': ax.get_xaxis_transform}.get(
        piece.get('where'), lambda: ax.transAxes if piece.get('where') == 'axes' else ax.transData)()


def _legend_entry(ax, part, name):
    """A line of the legend that stands for nothing in the plot."""
    ax.plot([], [], color=part.get('color') or '#555555', alpha=part.get('alpha', 1.0), ls=part.get('style') or '-',
            lw=part.get('line') or 0, marker=part.get('marker') or None, ms=part.get('size') or 6, label=name)


def _line(ax, piece, _):
    """A line, with its markers."""
    x, y = drawn.unpacked(piece, 'x'), drawn.unpacked(piece, 'y')
    color = piece.get('color') or '#1f77b4'
    kept = piece.get('fill') if piece.get('fill') in ('', '#ffffff') else None
    line, = ax.plot(x, y, color=color, alpha=piece['alpha'], lw=piece['line'], ls=piece.get('style') or '-',
                    marker=piece.get('marker') or None, ms=piece.get('size') or 0, zorder=piece['z'],
                    drawstyle=piece.get('steps') or 'default', transform=_transform(ax, piece),
                    markerfacecolor=color if kept is None else kept or 'none')
    if not piece['line']:
        line.set_linestyle('None')
    return line, len(x)


def _points(ax, piece, colored):
    """The points of a scatter."""
    x, y = drawn.unpacked(piece, 'x'), drawn.unpacked(piece, 'y')
    sizes = drawn.unpacked(piece, 'sizes')
    size = float(piece.get('size') or 6.0) ** 2
    if sizes is not None:
        sizes = sizes * size / np.median(sizes)
    values, colors = drawn.unpacked(piece, 'values'), drawn.unpacked(piece, 'colors')
    look = ({'c': values, **colored} if values is not None else {'c': colors} if colors is not None
            else {'color': piece.get('color') or '#1f77b4'})
    if piece.get('hollow') and values is None:
        look = {'facecolors': 'none', 'edgecolors': piece.get('color') or '#1f77b4'}
    elif piece.get('marker') not in ('+', 'x'):
        look['edgecolors'] = piece.get('edge') or 'none'
    return ax.scatter(x, y, s=size if sizes is None else sizes, marker=piece.get('marker') or 'o',
                      alpha=piece['alpha'], linewidths=piece.get('line') or 0, zorder=piece['z'],
                      transform=_transform(ax, piece), rasterized=len(x) > RASTER, **look), len(x)


def _shapes(ax, piece, colored):
    """Bars and other areas."""
    from matplotlib.collections import PolyCollection
    points, ends = drawn.unpacked(piece, 'xy'), piece['ends']
    polygons = np.split(points, ends[:-1])
    values, colors = drawn.unpacked(piece, 'values'), drawn.unpacked(piece, 'colors')
    color = piece.get('color') or '#1f77b4'
    face = 'none' if piece.get('hollow') else color if colors is None else colors
    edge = color if piece.get('hollow') else piece.get('edge') or 'none'
    areas = PolyCollection(polygons, closed=not piece.get('hollow') or len(polygons[0]) < 6, facecolors=face,
                           edgecolors=edge, linewidths=piece.get('line') or 0, alpha=piece['alpha'],
                           zorder=piece['z'], transform=_transform(ax, piece), hatch=piece.get('hatch') or None)
    if values is not None:
        areas.set_array(values)
        areas.set_cmap(colored['cmap'])
        areas.set_norm(colored['norm'])
    ax.add_collection(areas)
    if piece.get('where', 'data') == 'data':
        ax.update_datalim(points[np.isfinite(points).all(axis=1)])
        ax.autoscale_view()
    return areas, len(polygons)


def _mesh(ax, piece, colored):
    """A field in colours."""
    values = drawn.unpacked(piece, 'values')
    mesh = ax.pcolormesh(drawn.unpacked(piece, 'x'), drawn.unpacked(piece, 'y'), np.ma.masked_invalid(values),
                         shading='flat', alpha=piece['alpha'], zorder=piece['z'], rasterized=values.size > RASTER,
                         **colored)
    return mesh, values.size


def _picture(ax, piece, _):
    """A picture with its own colours."""
    pixels = np.clip(drawn.unpacked(piece, 'values'), 0, 1)
    return ax.imshow(pixels, extent=piece['extent'], origin=piece['origin'], aspect=ax.get_aspect(),
                     alpha=piece['alpha'], zorder=piece['z']), pixels.shape[0] * pixels.shape[1]


def _texts(ax, piece, _):
    """Texts at their places, such as the numbers in a table."""
    grown, last = piece.get('size') or 0, None
    usual = float(np.median([item['size'] for item in piece['items']]))
    for item in piece['items']:
        last = ax.text(item['x'], item['y'], item['text'], fontsize=item['size'] * (grown / usual if grown else 1),
                       color=piece.get('color') or item['color'] or '#222222', ha=item['ha'], va=item['va'],
                       rotation=item['turn'], fontweight='bold' if item.get('bold') else 'normal',
                       alpha=piece['alpha'], zorder=piece['z'], transform=_transform(ax, item))
    return last, len(piece['items'])


DRAW = {'line': _line, 'points': _points, 'shapes': _shapes, 'mesh': _mesh, 'picture': _picture, 'texts': _texts}
"""What draws each type of piece; gives what was drawn and how much of it there is."""
