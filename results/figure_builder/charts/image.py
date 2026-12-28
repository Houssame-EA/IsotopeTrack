"""An image that was copied in another window and pasted in the figure."""

from __future__ import annotations

import numpy as np

from results.figure_builder.core import images
from results.figure_builder.core.axes import style_axes
from results.figure_builder.core.colorbars import add_colorbar
from results.figure_builder.core.colors import cmap_name
from results.figure_builder.core.expressions import ExpressionError
from results.figure_builder.core.legends import add_legend
from results.figure_builder.core.values import float_or_none


def draw_image(fig, ax, panel, table, report, style):
    """Rows of pixels in colours, with the lengths along both axes.

    One isotope has a colour map and a colour bar, several are laid over each
    other and named in the legend.
    """
    image = panel.get('image') or {}
    if image.get('picture'):
        _draw_picture(ax, panel, image, report)
        return
    layers = image.get('layers') or []
    if not layers:
        raise ExpressionError('Copy an image in another window, then paste it here (Ctrl+V, or ⌘V on a Mac)')
    pixels = [images.unpack(layer['values']) for layer in layers]
    rows, columns = pixels[0].shape
    width = float(image.get('width') or columns)
    names = image.get('rows') or []
    height = rows if names else float(image.get('height') or rows)
    log, missing = bool(panel.get('log_color')), panel.get('missing_color') or '#bdbdbd'
    how = {'extent': (0, width, height, 0), 'aspect': 'auto', 'zorder': 1,
           'interpolation': 'bilinear' if panel.get('smooth') else 'nearest'}
    if len(layers) == 1:
        _draw_one(fig, ax, panel, report, pixels[0], layers[0], image.get('unit') or '', log, missing, how)
    else:
        _draw_several(ax, pixels, layers, log, missing, how)
    report.counts[panel['id']] = rows * columns
    style_axes(ax, panel, table, style, '', '')
    if not panel.get('x_label'):
        ax.set_xlabel(image.get('x_name') or '')
    if not panel.get('y_label'):
        ax.set_ylabel(image.get('y_name') or '')
    if names and not panel.get('y_ticks'):
        from matplotlib.ticker import NullLocator
        ax.set_yticks(np.arange(rows) + 0.5, labels=names)
        ax.yaxis.set_minor_locator(NullLocator())
    low, high = sorted(ax.get_ylim())
    ax.set_ylim((low, high) if panel.get('invert_y') else (high, low))
    if panel.get('aspect_equal') and not names:
        ax.set_aspect('equal', adjustable='box')
    _scale_bar(ax, float_or_none(panel.get('scale_bar')), image.get('length_unit') or '')
    if panel.get('no_axes'):
        ax.set_axis_off()
    if len(layers) > 1:
        add_legend(ax, panel, min_items=1)


def _draw_picture(ax, panel, image, report):
    """A finished picture in its own shape, without axes."""
    from matplotlib.image import imread
    from io import BytesIO
    pixels = imread(BytesIO(images.picture_bytes(image)), format='png')
    wide, high = image['size']
    ax.imshow(pixels, extent=(0, wide, high, 0), aspect='equal', interpolation='antialiased', zorder=1)
    ax.set_axis_off()
    if panel.get('title'):
        ax.set_title(panel['title'])
    report.counts[panel['id']] = 0


def _draw_one(fig, ax, panel, report, values, layer, unit, log, missing, how):
    """An image with a colour map and a colour bar."""
    import matplotlib
    from matplotlib.colors import LogNorm, Normalize
    top = float_or_none(panel.get('c_max'))
    low, top = images.limits(values, float_or_none(panel.get('c_min')), layer.get('top') if top is None else top, log)
    cmap = matplotlib.colormaps[cmap_name(panel)].copy()
    cmap.set_bad(missing)
    shown = np.ma.masked_invalid(np.maximum(values, low) if log else values)
    drawn = ax.imshow(shown, cmap=cmap, norm=(LogNorm if log else Normalize)(low, top), **how)
    add_colorbar(fig, ax, drawn, {**panel, 'c_min': low, 'c_max': top}, report, unit)


def _draw_several(ax, pixels, layers, log, missing, how):
    """Images over each other, each in its own color, with their names for the legend."""
    from matplotlib.colors import to_rgb
    colors = [layer.get('color') or '#ffffff' for layer in layers]
    levels = [images.levels(values, *images.limits(values, None, layer.get('top'), log), log)
              for values, layer in zip(pixels, layers)]
    picture = images.mixed(zip(levels, colors))
    empty = np.isnan(picture).any(axis=-1)
    picture[empty] = to_rgb(missing)
    ax.imshow(picture, **how)
    for color, layer in zip(colors, layers):
        ax.plot([], [], 's', color=color, markeredgecolor='#374151', markeredgewidth=0.5, label=layer.get('name') or '')


def _scale_bar(ax, length, unit):
    """A bar of this length at the lower right, with its length above it."""
    if not length or length <= 0:
        return
    from matplotlib.patheffects import withStroke
    left, right = ax.get_xlim()
    end = 1 - 0.04
    begin = end - length / abs(right - left)
    outline = [withStroke(linewidth=2.5, foreground='#000000')]
    ax.plot([begin, end], [0.07, 0.07], transform=ax.transAxes, color='#ffffff', lw=3, solid_capstyle='butt', zorder=6,
            path_effects=[withStroke(linewidth=5, foreground='#000000')])
    ax.text((begin + end) / 2, 0.1, f'{length:g} {unit}'.strip(), transform=ax.transAxes, color='#ffffff', ha='center',
            va='bottom', fontweight='bold', zorder=6, path_effects=outline)
