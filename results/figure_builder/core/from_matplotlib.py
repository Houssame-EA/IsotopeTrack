"""Reads a matplotlib figure into panels whose parts can be changed, see :mod:`results.figure_builder.core.drawn`."""

from __future__ import annotations

import logging

import matplotlib
import numpy as np
from matplotlib import collections as mcollections
from matplotlib import colors as mcolors
from matplotlib import patches as mpatches
from matplotlib.container import BarContainer, ErrorbarContainer, StemContainer
from matplotlib.image import AxesImage
from matplotlib.lines import AxLine, Line2D
from matplotlib.markers import MarkerStyle
from matplotlib.path import Path
from matplotlib.text import Annotation
from matplotlib.ticker import FixedFormatter, FixedLocator, FuncFormatter, NullLocator

from results.figure_builder.core.drawn import ALL_MARKERS, KIND, pack_all, unpacked
from results.figure_builder.core.styles import LINE_STYLES

_itk_log = logging.getLogger("IsotopeTrack.results.figure_builder.from_matplotlib")

MOST_POINTS = 400_000
"""A figure with more numbers stays a picture."""

MOST_NOTES = 12
"""Texts that become notes, which the user can edit one by one; more, as in a table, become one part."""

LEGEND_PLACES = {0: 'best', 1: 'upper right', 2: 'upper left', 3: 'lower left', 4: 'lower right', 5: 'center right',
                 7: 'center right'}
"""Places of matplotlib that the Figure Builder has too."""


CONTAINERS = {ErrorbarContainer: 'Error bars', StemContainer: 'Stems', BarContainer: 'Bars'}
"""What matplotlib draws together, and its name for the user."""


HEADING = 0.35
"""Room for a title over several plots, in inches."""


class NotReadable(Exception):
    """Something in the figure has no counterpart."""


def panels_of(figure):
    """The panels of a figure.

    Args:
        figure (matplotlib.figure.Figure): The figure.

    Returns:
        list[dict] | None: Settings for :func:`results.figure_builder.core.spec.make_panel`, with the place of each on
        the figure when there are several; None when something in the figure has no counterpart, so that only a
        picture of it is right.
    """
    try:
        return _panels(figure)
    except NotReadable as problem:
        _itk_log.info("A figure stays a picture: %s", problem)
    except Exception:
        _itk_log.exception("A figure could not be read; it stays a picture")
    return None


def _panels(figure):
    """See :func:`panels_of`; raises when it cannot be done."""
    figure.draw_without_rendering()
    bars = {ax._colorbar.mappable: ax._colorbar for ax in figure.axes if getattr(ax, '_colorbar', None) is not None}
    drawn = [ax for ax in figure.axes if getattr(ax, '_colorbar', None) is None and ax.get_visible()]
    drawn = [ax for ax in drawn if ax.has_data() or ax.texts]
    headings = [figure._suptitle, figure._supxlabel, figure._supylabel]
    if not drawn or figure.subfigs or any(text not in headings for text in figure.texts):
        raise NotReadable("texts beside the plots, or nothing drawn")
    size = [round(float(value), 3) for value in figure.get_size_inches()]
    made = [_Reader(ax, bars, size).panel() for ax in drawn]
    title, x_label, y_label = (text.get_text() if text else '' for text in headings)
    for panel in made:
        panel['x_label'], panel['y_label'] = panel['x_label'] or x_label, panel['y_label'] or y_label
    if len(made) == 1:
        made[0]['title'] = '\n'.join(filter(None, (title, made[0]['title'])))
    else:
        made[0][KIND]['heading'] = title
    if figure.legends:
        made[-1]['legend'] = True
    if len(made) > 1:
        above = HEADING / size[1] if title else 0.0
        for panel, (left, top, wide, high) in zip(made, _places(figure, drawn)):
            panel['rect'] = [left, above + top * (1 - above), wide, high * (1 - above)]
    return made


def _places(figure, axes):
    """Where the plots are, with their labels, as left, top, width and height between 0 and 1."""
    renderer = figure._get_renderer()
    boxes = np.array([ax.get_tightbbox(renderer).transformed(figure.transFigure.inverted()).extents for ax in axes])
    low, high = boxes[:, :2].min(axis=0), boxes[:, 2:].max(axis=0)
    boxes = (boxes - np.tile(low, 2)) / np.tile(high - low, 2)
    return [[round(float(value), 4) for value in (left, 1 - top, right - left, top - bottom)]
            for left, bottom, right, top in boxes]


def _color(value):
    """A colour and its opacity; an empty text for no colour."""
    if value is None or (isinstance(value, str) and value == 'none'):
        return '', 1.0
    red, green, blue, alpha = mcolors.to_rgba(value)
    return ('', 1.0) if alpha == 0 else (mcolors.to_hex((red, green, blue)), round(float(alpha), 3))


def _colors(rows):
    """One colour, or one for each row, and their opacity."""
    rows = np.atleast_2d(rows) if len(rows) else np.zeros((0, 4))
    if not len(rows):
        return '', None, 1.0
    alphas = np.unique(rows[:, 3])
    if len(alphas) > 1:
        raise NotReadable("several opacities in one set")
    alpha = round(float(alphas[0]), 3)
    if alpha == 0:
        return '', None, 1.0
    if len(np.unique(rows, axis=0)) == 1:
        return mcolors.to_hex(rows[0][:3]), None, alpha
    return '', rows[:, :3], alpha


def _style_of(style):
    """The name of a line style."""
    names = {'solid': '-', 'dashed': '--', 'dotted': ':', 'dashdot': '-.'}
    style = names.get(style, style)
    if isinstance(style, tuple):
        dashes = style[1]
        return '-' if not dashes else ':' if dashes[0] < 2 else '--'
    return style if style in LINE_STYLES else ''


class _Reader:
    """Reads one plot."""

    def __init__(self, ax, bars, size):
        """Prepare to read.

        Args:
            ax (matplotlib.axes.Axes): The plot.
            bars (dict): Its colour bars, by what they belong to.
            size (list[float]): Width and height of the figure in inches.
        """
        if ax.name != 'rectilinear' or ax.child_axes:
            raise NotReadable(f"{ax.name} axes, or a plot in the plot")
        if len(ax._twinned_axes.get_siblings(ax)) > 1:
            raise NotReadable("two scales in one plot")
        self.ax, self.bars, self.size = ax, bars, size
        self.found, self.own, self.entries = [], {}, {}
        self.scale, self.numbers = None, 0
        self.order = {id(artist): number for number, artist in enumerate(ax.get_children())}

    # ── The plot ──────────────────────────────────────────────────────

    def panel(self):
        """The settings of the panel."""
        ax = self.ax
        texts, notes = self._texts()
        self._containers()
        for artist in ax.lines:
            self._add(artist, self._line(artist))
        for artist in ax.collections:
            self._add(artist, self._collection(artist))
        for artist in ax.patches:
            self._add(artist, self._patches([artist]))
        for artist in ax.images:
            self._add(artist, self._image(artist))
        if ax.tables or ax.artists:
            raise NotReadable("a table, or something added by hand")
        parts, data = self._parts(texts)
        if self.numbers > MOST_POINTS:
            raise NotReadable("too many points")
        spines = [ax.spines[side].get_visible() for side in ('left', 'bottom', 'top', 'right')]
        bare = [name for name, axis in (('x', ax.xaxis), ('y', ax.yaxis)) if not len(axis.get_majorticklocs())]
        hidden = not ax.axison or not ax.get_frame_on() and len(bare) == 2
        made = {
            'kind': KIND, 'title': ax.get_title() or ax.get_title('left') or ax.get_title('right'),
            'parts': parts, 'annotations': notes,
            'x_label': ax.get_xlabel(), 'y_label': ax.get_ylabel(), 'no_axes': hidden,
            'minor_ticks': not isinstance(ax.xaxis.get_minor_locator(), NullLocator),
            'frame': 'box' if all(spines) else 'open' if spines[0] or spines[1] else 'none',
            'aspect_equal': ax.get_aspect() == 1.0,
            KIND: {'size': self.size, 'data': data, 'scale': self.scale, 'bare': bare,
                   'x_names': self._names(ax.xaxis), 'y_names': self._names(ax.yaxis)}}
        for name, scale, limits in (('x', ax.get_xscale(), ax.get_xlim()), ('y', ax.get_yscale(), ax.get_ylim())):
            if scale not in ('linear', 'log'):
                raise NotReadable(f"a {scale} axis")
            made[f'log_{name}'] = scale == 'log'
            made[f'{name}_min'], made[f'{name}_max'] = (f'{value:.6g}' for value in sorted(limits))
            made[f'invert_{name}'] = bool(limits[0] > limits[1])
        for name, axis in (('x', ax.xaxis), ('y', ax.yaxis)):
            if isinstance(axis.get_major_locator(), FixedLocator) and name not in bare and not made[KIND][f'{name}_names']:
                made[f'{name}_ticks'] = ', '.join(f'{place:.6g}' for place in axis.get_majorticklocs())
        lined = [axis._major_tick_kw.get('gridOn', False) for axis in (ax.xaxis, ax.yaxis)]
        made['grid'], made['grid_axis'] = any(lined), 'both' if all(lined) else 'x' if lined[0] else 'y'
        labels = ax.get_xticklabels()
        made['xtick_rotation'] = int(round((labels[0].get_rotation() + 90) % 180 - 90)) if labels else 0
        if self.scale:
            name, back = self.scale['cmap'], self.scale['cmap'].endswith('_r')
            made.update(colormap=name[:-2] if back else name, reverse_cmap=back,
                        cbar_label=self.scale['label'], log_color=self.scale['log'])
        made.update(self._legend(parts))
        order = list(self.entries)
        parts.sort(key=lambda part: order.index(part['name']) if part['name'] in order else len(order))
        return made

    @staticmethod
    def _names(axis):
        """The ticks that have names instead of numbers, such as samples."""
        formatter, locator = axis.get_major_formatter(), axis.get_major_locator()
        written = isinstance(formatter, (FixedFormatter, FuncFormatter)) and isinstance(locator, FixedLocator)
        if not written and type(formatter).__name__ != 'StrCategoryFormatter':
            return []
        places = axis.get_majorticklocs()
        return [[round(float(place), 6), label] for place, label in zip(places, formatter.format_ticks(places))]

    def _legend(self, parts):
        """Whether there is a legend, and where; entries without a part of their own get one."""
        legend = self.ax.get_legend()
        if legend is None:
            return {'legend': False}
        shown = self.entries = {text.get_text(): handle for text, handle in zip(legend.get_texts(), legend.legend_handles)}
        for part in parts:
            if part['name'] not in shown:
                part['name'] = ''
        there = {part['name'] for part in parts}
        for name, handle in shown.items():
            if name in there:
                continue
            line = isinstance(handle, Line2D)
            color, alpha = _color(handle.get_color() if line else np.atleast_2d(handle.get_facecolor())[0])
            marker = handle.get_marker() if line and handle.get_marker() in ALL_MARKERS else '' if line else 's'
            parts.append({'show': True, 'what': 'Legend', 'name': name, 'color': color, 'alpha': alpha, 'size': 6.0,
                          'line': float(handle.get_linewidth()) if line and handle.get_linestyle() != 'None' else 0.0,
                          'style': '-', 'marker': marker, 'data': None})
        place = LEGEND_PLACES.get(legend._loc, 'best')
        if legend._bbox_to_anchor is not None:
            anchor = legend.get_bbox_to_anchor().transformed(self.ax.transAxes.inverted())
            place = ('outside right' if anchor.x0 >= 0.98 else 'below' if anchor.y0 < 0 else
                     'above' if anchor.y0 >= 0.98 else place)
        return {'legend': True, 'legend_loc': place,
                'legend_title': legend.get_title().get_text(), 'legend_cols': max(1, legend._ncols),
                'legend_frame': legend.get_frame_on()}

    # ── Parts ─────────────────────────────────────────────────────────

    def _add(self, artist, piece):
        """Keep what was read of an artist, with its name in the legend."""
        if piece is None or not artist.get_visible():
            return
        label = str(artist.get_label() or '')
        piece['z'] = float(artist.get_zorder()) + 1e-4 * self.order.get(id(artist), 0)
        self.found.append((id(artist), '' if label.startswith('_') else label, piece))

    def _containers(self):
        """What belongs together: bars, error bars and stems."""
        for number, container in enumerate(self.ax.containers):
            what = next((name for sort, name in CONTAINERS.items() if isinstance(container, sort)), None)
            if what is None:
                continue
            label = str(container.get_label() or '')
            mine = number, '' if label.startswith('_') else label, what
            self.own.update((id(child), mine) for child in container.get_children())

    def _parts(self, texts):
        """The rows for the user and the entries that they stand for. What looks the same and has no name is one."""
        groups = {}
        for artist, label, piece in self.found:
            number, own, what = self.own.get(artist, (None, '', ''))
            look = tuple(piece.get(name) for name in ('color', 'line', 'style', 'marker', 'alpha', 'edge'))
            key = (('in', number) if number is not None else ('named', label, piece['type']) if label
                   else ('like', piece['type'], look, piece.get('where')))
            groups.setdefault(key, (own or label, what, []))[2].append(piece)
        if texts:
            groups['texts'] = ('', '', [texts])
        parts, data = [], []
        for name, what, pieces in groups.values():
            pieces = _joined(pieces)
            first = next((piece for piece in pieces if piece.get('color')), pieces[0])
            was = {'color': first.get('color') or '', 'alpha': first.get('alpha', 1.0),
                   'size': first.get('size') or 0.0,
                   'line': next((piece['line'] for piece in pieces if piece.get('line')), 0.0),
                   'style': first.get('style') or '-', 'marker': first.get('marker') or ''}
            parts.append({'show': True, 'what': what or _what(pieces), 'name': name, **was, 'data': len(data)})
            data.append({'was': was, 'pieces': pieces})
        return parts, data

    def _where(self, transform):
        """What the numbers of an artist mean."""
        ax = self.ax
        if transform == ax.transAxes:
            return 'axes'
        if transform == ax.transData:
            return 'data'
        x_data, y_data = transform.contains_branch_seperately(ax.transData)
        if x_data and y_data:
            return 'data'
        if x_data or y_data:
            return 'up' if x_data else 'across'
        raise NotReadable("something placed beside the axes")

    def _count(self, many):
        """Remember how many numbers there are."""
        self.numbers += int(many)

    # ── Pieces ────────────────────────────────────────────────────────

    def _line(self, line):
        """A line with or without markers."""
        if isinstance(line, AxLine):
            raise NotReadable("an endless line")
        x, y = (np.ma.filled(np.ma.asarray(values, dtype=float), np.nan) for values in line.get_data(orig=False))
        self._count(len(x))
        color, alpha = _color(line.get_color())
        style, marker = line.get_linestyle(), line.get_marker()
        marker = marker if marker not in (None, 'None', 'none', '', ' ') else ''
        if marker and marker not in ALL_MARKERS:
            marker = 'o'
        drawn = style not in ('None', 'none', '', ' ') and line.get_linewidth() > 0
        return {'type': 'line', 'where': self._where(line.get_transform()), **pack_all(x=x, y=y), 'color': color,
                'alpha': alpha if line.get_alpha() is None else float(line.get_alpha()),
                'line': float(line.get_linewidth()) if drawn else 0.0, 'style': _style_of(style) if drawn else '-',
                'marker': marker, 'size': float(line.get_markersize()) if marker else 0.0,
                'fill': _color(line.get_markerfacecolor())[0], 'steps': line.get_drawstyle()}

    def _mapped(self, artist):
        """The values of an artist that is coloured by a scale, None for one that is not."""
        values = artist.get_array()
        if values is None:
            return None
        cmap, norm = artist.get_cmap().name, artist.norm
        if cmap not in matplotlib.colormaps or type(norm) not in (mcolors.Normalize, mcolors.LogNorm):
            raise NotReadable("a colour scale of its own")
        bar = self.bars.get(artist)
        label = (bar.ax.get_ylabel() or bar.ax.get_xlabel()) if bar else ''
        scale = {'cmap': cmap, 'low': float(norm.vmin), 'top': float(norm.vmax),
                 'log': isinstance(norm, mcolors.LogNorm), 'label': label, 'bar': bar is not None}
        if self.scale and {**self.scale, 'label': '', 'bar': 0} != {**scale, 'label': '', 'bar': 0}:
            raise NotReadable("several colour scales")
        if self.scale is None or bar is not None:
            self.scale = scale
        return np.ma.filled(np.ma.asarray(values, dtype=float), np.nan)

    def _collection(self, artist):
        """Points, areas, sets of lines and fields in colours."""
        if isinstance(artist, mcollections.PathCollection):
            return self._points(artist)
        if isinstance(artist, mcollections.LineCollection):
            return self._segments(artist)
        if isinstance(artist, mcollections.QuadMesh):
            return self._mesh(artist)
        if isinstance(artist, mcollections.PolyCollection):
            return self._areas(artist)
        raise NotReadable(type(artist).__name__)

    def _points(self, artist):
        """The points of a scatter."""
        places = np.ma.filled(np.ma.asarray(artist.get_offsets(), dtype=float), np.nan)
        self._count(len(places))
        values, alpha = self._mapped(artist), artist.get_alpha()
        faces = np.zeros((0, 4)) if values is not None else artist.get_facecolor()
        color, rows, opacity = _colors(faces)
        edge, _, edge_alpha = _colors(artist.get_edgecolor())
        hollow = not color and rows is None and values is None
        sizes = np.asarray(artist.get_sizes(), dtype=float)
        piece = {'type': 'points', 'where': self._where(artist.get_offset_transform()),
                 **pack_all(x=places[:, 0], y=places[:, 1]), 'color': edge if hollow else color, 'hollow': hollow,
                 'alpha': float(alpha) if np.ndim(alpha) == 0 and alpha is not None else
                 edge_alpha if hollow else opacity,
                 'marker': _marker_of(artist), 'size': float(np.sqrt(np.median(sizes))) if len(sizes) else 6.0,
                 'line': float(np.atleast_1d(artist.get_linewidth())[0]), 'edge': '' if hollow else edge}
        if len(np.unique(sizes)) > 1:
            piece.update(pack_all(sizes=np.resize(sizes, len(places))))
        if rows is not None:
            piece.update(pack_all(colors=np.resize(rows, (len(places), 3))))
        if values is not None:
            piece.update(pack_all(values=values))
        return piece

    def _segments(self, artist):
        """Lines that belong together, as one line with gaps."""
        if artist.get_array() is not None:
            raise NotReadable("lines in the colours of a scale")
        color, rows, alpha = _colors(artist.get_edgecolor())
        if rows is not None:
            raise NotReadable("lines in several colours")
        pieces = [np.vstack([np.asarray(part, dtype=float), [np.nan, np.nan]]) for part in artist.get_segments()
                  if len(part)]
        if not pieces:
            return None
        points = np.vstack(pieces)
        self._count(len(points))
        return {'type': 'line', 'where': self._where(artist.get_transform()),
                **pack_all(x=points[:, 0], y=points[:, 1]), 'color': color,
                'alpha': alpha if artist.get_alpha() is None else float(artist.get_alpha()),
                'line': float(np.atleast_1d(artist.get_linewidth())[0]), 'marker': '', 'size': 0.0, 'fill': '',
                'style': _style_of(artist.get_linestyle()[0]) or '-', 'steps': 'default'}

    def _mesh(self, artist):
        """A field in colours, such as a density or a table of numbers."""
        corners = np.ma.filled(np.ma.asarray(artist.get_coordinates(), dtype=float), np.nan)
        x, y = corners[0, :, 0], corners[:, 0, 1]
        if not (np.allclose(corners[..., 0], x) and np.allclose(corners[..., 1], y[:, None])):
            raise NotReadable("a field that is not made of rectangles")
        values = self._mapped(artist)
        shape = len(y) - 1, len(x) - 1
        if values is None or values.size != shape[0] * shape[1]:
            raise NotReadable("a smooth field")
        self._count(values.size)
        return {'type': 'mesh', 'where': 'data', **pack_all(x=x, y=y, values=values.reshape(shape)), 'color': '',
                'alpha': 1.0 if artist.get_alpha() is None else float(artist.get_alpha())}

    def _areas(self, artist):
        """Areas, such as a band, a violin or hexagons."""
        moved = artist.get_offsets()
        moved = np.asarray(moved, dtype=float) if len(moved) > 1 else np.zeros((1, 2))
        paths = artist.get_paths()
        polygons = [np.asarray(path.vertices, dtype=float) + shift
                    for path in paths for shift in (moved if len(paths) == 1 else moved[:1])]
        return self._shapes(polygons, artist.get_facecolor(), artist.get_edgecolor(),
                            float(np.atleast_1d(artist.get_linewidth())[0]), artist.get_alpha(),
                            self._where(artist.get_transform()), self._mapped(artist))

    def _patches(self, patches):
        """Bars and other areas."""
        first = patches[0]
        if isinstance(first, (mpatches.FancyArrowPatch, mpatches.FancyBboxPatch)):
            raise NotReadable("arrows or boxes")
        where = self._where(first.get_data_transform())
        path, turn = first.get_path(), first.get_patch_transform()
        if path.codes is None or np.isin(path.codes, (Path.MOVETO, Path.LINETO, Path.CLOSEPOLY)).all():
            path = path.transformed(turn)
            starts = np.flatnonzero(path.codes == Path.MOVETO) if path.codes is not None else [0]
            polygons = [part for part in np.split(np.asarray(path.vertices, dtype=float), starts[1:]) if len(part) > 1]
            if path.codes is not None and path.codes[-1] == Path.CLOSEPOLY:
                polygons[-1] = polygons[-1][:-1]
        else:
            to_screen = first.get_transform()
            back = first.get_data_transform().inverted()
            polygons = [back.transform(part) for part in path.transformed(to_screen).to_polygons(closed_only=False)]
        face = first.get_facecolor() if first.get_fill() else (0, 0, 0, 0)
        return self._shapes(polygons, [face], [first.get_edgecolor()], float(first.get_linewidth()),
                            first.get_alpha(), where, None, first.get_hatch() or '')

    def _shapes(self, polygons, faces, edges, line, alpha, where, values, hatch=''):
        """Polygons with their colours."""
        polygons = [part for part in polygons if len(part)]
        if not polygons:
            return None
        points = np.vstack(polygons)
        self._count(len(points))
        color, rows, opacity = _colors(np.asarray(faces, dtype=float)) if values is None else ('', None, 1.0)
        edge, edge_rows, edge_alpha = _colors(np.asarray(edges, dtype=float)) if len(edges) else ('', None, 1.0)
        hollow = values is None and not color and rows is None
        if hollow and edge_rows is not None:
            raise NotReadable("outlines in several colours")
        piece = {'type': 'shapes', 'where': where, **pack_all(xy=points),
                 'ends': np.cumsum([len(part) for part in polygons]).tolist(), 'hollow': hollow,
                 'color': edge if hollow else color, 'alpha': float(alpha) if np.ndim(alpha) == 0 and alpha is not None
                 else edge_alpha if hollow else opacity,
                 'edge': '' if hollow else edge, 'line': line if edge else 0.0, 'hatch': hatch}
        if rows is not None:
            piece.update(pack_all(colors=np.resize(rows, (len(polygons), 3))))
        if values is not None:
            piece.update(pack_all(values=np.resize(values, len(polygons))), edge='face', line=line)
        return piece

    def _image(self, artist):
        """A picture, or rows of numbers in colours."""
        if type(artist) is not AxesImage:
            raise NotReadable(type(artist).__name__)
        pixels = np.ma.filled(np.ma.asarray(artist.get_array(), dtype=float), np.nan)
        self._count(pixels.size)
        left, right, bottom, top = artist.get_extent()
        common = {'alpha': 1.0 if artist.get_alpha() is None else float(artist.get_alpha()), 'color': '',
                  'where': 'data'}
        if pixels.ndim == 2:
            values, (rows, columns) = self._mapped(artist).reshape(pixels.shape), pixels.shape
            if artist.origin == 'upper':
                bottom, top = top, bottom
            return {'type': 'mesh', **pack_all(x=np.linspace(left, right, columns + 1),
                                               y=np.linspace(bottom, top, rows + 1), values=values), **common}
        if np.nanmax(pixels) > 1:
            pixels = pixels / 255
        return {'type': 'picture', **pack_all(values=pixels), 'extent': [left, right, bottom, top],
                'origin': artist.origin, **common}

    def _texts(self):
        """The texts: as one part when there are many, else as notes."""
        items, notes = [], []
        for text in self.ax.texts:
            words = text.get_text()
            if not text.get_visible() or not words.strip():
                continue
            arrow = isinstance(text, Annotation) and text.arrow_patch is not None
            if isinstance(text, Annotation):
                x, y, where = self._place_of_note(text)
            else:
                x, y = text.convert_xunits(text._x), text.convert_yunits(text._y)
                where = self._where(text.get_transform())
            item = {'x': float(x), 'y': float(y), 'text': words, 'size': float(text.get_fontsize()),
                    'color': _color(text.get_color())[0], 'ha': text.get_ha(), 'va': text.get_va(),
                    'turn': float(text.get_rotation()), 'where': where, 'bold': text.get_weight() in ('bold', 700)}
            box = text.get_bbox_patch() is not None
            items.append(item)
            notes.append({'text': words, 'x': f"{item['x']:.6g}", 'y': f"{item['y']:.6g}",
                          'coords': 'axes' if where == 'axes' else 'data', 'size': item['size'],
                          'color': item['color'], 'bold': item['bold'], 'italic': text.get_style() == 'italic',
                          'box': box, 'ha': item['ha'], 'va': item['va'], 'turn': item['turn'],
                          'arrow_x': '', 'arrow_y': ''})
            if arrow:
                tip = self.ax.transData.inverted().transform(text._get_position_xy(self._renderer()))
                if where == 'axes':
                    tip = self.ax.transAxes.inverted().transform(self.ax.transData.transform(tip))
                notes[-1].update(arrow_x=f'{tip[0]:.6g}', arrow_y=f'{tip[1]:.6g}')
        if not items:
            return None, []
        mixed = any(item['where'] in ('up', 'across') for item in items)
        if len(items) <= MOST_NOTES and not mixed:
            return None, notes
        self._count(len(items))
        colors = {item['color'] for item in items}
        return {'type': 'texts', 'items': items, 'alpha': 1.0, 'color': colors.pop() if len(colors) == 1 else '',
                'size': float(np.median([item['size'] for item in items])), 'where': 'data', 'z': 5.0}, []

    def _renderer(self):
        return self.ax.figure._get_renderer()

    def _place_of_note(self, text):
        """Where the text of a note is, in axis values or from 0 to 1 of the panel."""
        place = text._get_xy_transform(self._renderer(), text.anncoords).transform(text.xyann)
        if text.xycoords == 'axes fraction' or text.xycoords is self.ax.transAxes:
            return *self.ax.transAxes.inverted().transform(place), 'axes'
        return *self.ax.transData.inverted().transform(place), 'data'


def _marker_of(artist):
    """The marker of a scatter."""
    drawn = artist.get_paths()[0]
    for name in filter(None, ALL_MARKERS):
        style = MarkerStyle(name)
        path = style.get_path().transformed(style.get_transform())
        if path.vertices.shape == drawn.vertices.shape and np.allclose(path.vertices, drawn.vertices):
            return name
    return 'o'


def _joined(pieces):
    """The same pieces, with those shapes in one that look alike, such as the bars of a histogram."""
    if len(pieces) < 2 or any(piece['type'] != 'shapes' or piece.get('values') or piece.get('colors')
                              for piece in pieces):
        return pieces
    look = {tuple(piece.get(name) for name in ('where', 'edge', 'line', 'alpha', 'hollow', 'hatch'))
            for piece in pieces}
    if len(look) > 1:
        return pieces
    ends, sizes = [], 0
    for piece in pieces:
        ends += [sizes + end for end in piece['ends']]
        sizes = ends[-1]
    whole = {**pieces[0], **pack_all(xy=np.vstack([unpacked(piece, 'xy') for piece in pieces])), 'ends': ends}
    if len({piece['color'] for piece in pieces}) > 1:
        rows = [mcolors.to_rgb(piece['color']) for piece in pieces for _ in piece['ends']]
        whole.update(color='', **pack_all(colors=rows))
    return [whole]


def _what(pieces):
    """What a part is, in a word."""
    kinds = [piece['type'] for piece in pieces]
    if 'line' in kinds:
        first = pieces[kinds.index('line')]
        return 'Points' if first['marker'] and not first['line'] else 'Line'
    return {'points': 'Points', 'shapes': 'Area', 'mesh': 'Colour map', 'picture': 'Picture',
            'texts': 'Texts'}[kinds[0]]
