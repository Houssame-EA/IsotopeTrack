"""Reads what is drawn on a figure of the AI: histograms, points, boxes, numbers with names, maps, pies and curves."""
from __future__ import annotations

import functools
from dataclasses import dataclass

import numpy as np
from matplotlib.category import StrCategoryFormatter
from matplotlib.collections import PathCollection, QuadMesh
from matplotlib.colors import to_hex
from matplotlib.container import BarContainer, ErrorbarContainer
from matplotlib.patches import PathPatch, Polygon, StepPatch, Wedge
from matplotlib.ticker import FixedFormatter

from results.ai.figures import BOX_VALUES, axes_title


@dataclass
class Marks:
    """One series of a plot.

    Attributes:
        kind (str): ``histogram``, ``points``, ``box``, ``bar`` for numbers with names, ``map`` for a grid of them,
            ``pie``, ``curve`` or ``grid`` for a histogram of two quantities.
        name (str): Its entry in the legend, or the name of its group.
        x (numpy.ndarray): Edges of the bins, places of the points, or empty.
        y (numpy.ndarray): Heights, places of the points, or the values of a box.
        color: Its colour.
        names (list[str]): Name of each bar.
        sideways (bool): Drawn from left to right.
        place (float): Where a box is; for a curve, which part of a step its points are.
        width (float): Width of a bar.
        fit (tuple | None): Curve of the log-normal fit over a histogram, once it was found right.
        dots (bool): Numbers with names that are drawn as points.
        low (numpy.ndarray | None): Lower ends of the error bars.
        high (numpy.ndarray | None): Upper ends of the error bars.
        ends (bool): Whether the error bars were found right.
        at (numpy.ndarray | None): Where the names of the numbers are.
        rows (tuple): For a map, the names of its rows, and ``names`` those of its columns.
    """

    kind: str
    name: str
    x: np.ndarray
    y: np.ndarray
    color: object = None
    names: tuple = ()
    sideways: bool = False
    place: float = 0.0
    width: float = 0.8
    fit: tuple | None = None
    dots: bool = False
    low: np.ndarray | None = None
    high: np.ndarray | None = None
    rows: tuple = ()
    ends: bool = False
    at: np.ndarray | None = None


def _name(artist):
    label = str(artist.get_label() or '')
    return '' if label.startswith('_') else label


def _steps(patch):
    """Edges and heights of a histogram that is drawn as an outline."""
    corners = np.asarray(patch.get_xy(), dtype=float)
    x, y = corners[:, 0], corners[:, 1]
    closed = len(x) > 4 and (len(x) + 3) % 4 == 0 and x[0] == x[-1] and y[0] == y[-1]
    last = (len(x) + 3) // 2 if closed else len(x)
    x, y = x[:last], y[:last]
    if last < 6 or last % 2 or not (np.array_equal(x[::2], x[1::2]) and np.array_equal(y[1:-1:2], y[2::2])):
        return None
    edges = x[::2]
    return (edges, y[1:-1:2]) if (np.diff(edges) > 0).all() else None


def _side_by_side(starts, widths):
    """Whether bars touch, as in a histogram."""
    ends = starts[:-1] + widths[:-1]
    return len(starts) >= 3 and (widths > 0).all() and np.allclose(ends, starts[1:], rtol=0, atol=1e-6 * float(widths.max()))


def _tick_names(ax, sideways):
    """The texts under the bars or boxes, as ``(place, text)``."""
    axis = ax.yaxis if sideways else ax.xaxis
    known = getattr(axis.units, '_mapping', None)
    if known:
        return [(float(place), str(name)) for name, place in known.items()]
    return [(float(place), text) for place, text in
            zip(axis.get_majorticklocs(), (tick.get_text() for tick in axis.get_majorticklabels())) if text]


def given_names(formatter):
    """The names that ``set_xticks(places, names)`` gave, by their places.

    Args:
        formatter (matplotlib.ticker.Formatter): Of an axis.

    Returns:
        dict[float, str]: Empty for any other formatter; the names in it can be changed.
    """
    function = getattr(formatter, 'func', None)
    if isinstance(function, functools.partial) and function.args and isinstance(function.args[0], dict):
        return function.args[0]
    return {}


def _has_names(ax, sideways):
    """Whether an axis has names in place of numbers."""
    axis = ax.yaxis if sideways else ax.xaxis
    formatter = axis.get_major_formatter()
    return bool(getattr(axis.units, '_mapping', None)) or isinstance(formatter, (FixedFormatter, StrCategoryFormatter)) or bool(given_names(formatter))


def colors_of_names(ax):
    """What a colour stands for, from the legend and from what has a name of its own."""
    named = {}
    legend = ax.get_legend()
    handles = list(zip(legend.legend_handles, (text.get_text() for text in legend.get_texts()))) if legend is not None else []
    handles += [(artist, _name(artist)) for artist in (*ax.lines, *ax.collections, *ax.patches) if _name(artist)]
    handles += [(one.patches[0], _name(one)) for one in ax.containers if isinstance(one, BarContainer) and one.patches and _name(one)]
    handles += [(one.lines[0], _name(one)) for one in ax.containers if isinstance(one, ErrorbarContainer) and one.lines[0] is not None and _name(one)]
    for artist, name in handles:
        color = _color_of(artist)
        if color:
            named.setdefault(color, name)
    return named


def _color_of(artist):
    """The colour of something that is drawn."""
    for look in ('get_facecolor', 'get_color', 'get_edgecolor'):
        try:
            color = getattr(artist, look)()
            color = color[0] if np.ndim(color) == 2 and len(color) else color
            if np.ndim(color) == 1 and len(color) == 4 and color[3] == 0:
                continue
            return to_hex(color)
        except (AttributeError, TypeError, ValueError, IndexError):
            continue
    return ''


def _nearest(ticks, place, reach=0.5):
    """The text nearest to a place."""
    if not ticks:
        return ''
    where, text = min(ticks, key=lambda tick: abs(tick[0] - place))
    return text if abs(where - place) <= reach + 1e-9 else ''


def _places_of_names(ticks, places):
    """Where the name of each number is."""
    known = np.array([where for where, _ in ticks]) if ticks else np.zeros(0)
    return np.array([known[np.argmin(np.abs(known - place))] for place in places]) if len(known) else np.asarray(places, dtype=float)


def _bars(ax, container):
    """The bars of one series."""
    patches = [patch for patch in container.patches if patch.get_width() is not None]
    if not patches:
        return None
    sideways = getattr(container, 'orientation', None) == 'horizontal'
    boxes = np.array([[one.get_x(), one.get_y(), one.get_width(), one.get_height()] for one in patches], dtype=float)
    starts, widths, heights = (boxes[:, 1], boxes[:, 3], boxes[:, 2]) if sideways else (boxes[:, 0], boxes[:, 2], boxes[:, 3])
    color = patches[0].get_facecolor()
    categories = getattr((ax.yaxis if sideways else ax.xaxis).units, '_mapping', None)
    if not categories and _side_by_side(starts, widths):
        return Marks('histogram', _name(container), np.append(starts, starts[-1] + widths[-1]), heights, color, sideways=sideways)
    ticks = _tick_names(ax, sideways)
    middles = starts + widths / 2
    names = tuple(_nearest(ticks, place) for place in middles)
    return Marks('bar', _name(container), middles, heights, color, names, sideways, width=float(widths[0]), at=_places_of_names(ticks, middles))


def _named_points(ax, x, y, name, color):
    """Points over names, such as a median for each sample; None when no axis has names."""
    for sideways in (False, True):
        if not _has_names(ax, sideways) or (_has_names(ax, not sideways) and not sideways):
            continue
        places, heights = (y, x) if sideways else (x, y)
        ticks = _tick_names(ax, sideways)
        names = tuple(_nearest(ticks, place, 0.49) for place in places)
        if ticks and any(names):
            return Marks('bar', name, places, heights, color, names, sideways, dots=True, at=_places_of_names(ticks, places))
    return None


def _ends_of(container, count, sideways):
    """The ends of the error bars of a container, or None."""
    for lines in container.lines[2]:
        parts = [part for part in lines.get_segments() if len(part) == 2]
        if len(parts) != count or not count:
            continue
        ends = np.array(parts, dtype=float)
        along, still = (0, 1) if sideways else (1, 0)
        if np.ptp(ends[:, :, still], axis=1).max() == 0:
            return ends[:, :, along].min(axis=1), ends[:, :, along].max(axis=1)
    return None


def _map_of(ax):
    """A picture or mesh whose rows and columns have names."""
    for image in ax.images:
        grid = np.ma.masked_invalid(np.ma.asarray(image.get_array()).astype(float)).filled(np.nan)
        if grid.ndim == 2:
            return grid, 0.0
    for mesh in ax.collections:
        if isinstance(mesh, QuadMesh) and _has_names(ax, False) and _has_names(ax, True):
            grid = np.ma.masked_invalid(np.ma.asarray(mesh.get_array()).astype(float)).filled(np.nan)
            corners = mesh.get_coordinates()
            return grid.reshape(corners.shape[0] - 1, corners.shape[1] - 1), 0.5
    return None


def _maps(ax):
    """The grid of a heat map as marks, when there is one."""
    found = _map_of(ax)
    if found is None:
        return []
    grid, middle = found
    across = {round(place - middle, 3): text for place, text in _tick_names(ax, False)}
    down = {round(place - middle, 3): text for place, text in _tick_names(ax, True)}
    columns = tuple(across.get(float(number), '') for number in range(grid.shape[1]))
    rows = tuple(down.get(float(number), '') for number in range(grid.shape[0]))
    return [Marks('map', '', np.zeros(0), grid.ravel(), names=columns, rows=rows, place=middle)] if all(columns) and all(rows) else []


def _pies(ax):
    """The slices of a pie as marks, when there is one."""
    slices = [patch for patch in ax.patches if isinstance(patch, Wedge)]
    if not slices:
        return []
    sizes = np.array([(patch.theta2 - patch.theta1) % 360 or 360.0 for patch in slices]) / 360.0
    names = [str(patch.get_label() or '') for patch in slices]
    if any(not name or name.startswith('_') for name in names):
        legend = ax.get_legend()
        names = [text.get_text() for text in legend.get_texts()] if legend is not None and len(legend.get_texts()) == len(slices) else names
    names = tuple('' if name.startswith('_') else name for name in names)
    return [Marks('pie', '', np.zeros(0), sizes, [patch.get_facecolor() for patch in slices], names)]


def _grids(ax):
    """A histogram of two quantities, when there is one."""
    made = []
    for mesh in ax.collections:
        if isinstance(mesh, QuadMesh) and not (_has_names(ax, False) and _has_names(ax, True)):
            corners = mesh.get_coordinates()
            counts = np.ma.asarray(mesh.get_array()).astype(float).filled(0.0).reshape(corners.shape[0] - 1, corners.shape[1] - 1)
            made.append(Marks('grid', '', corners[0, :, 0], np.nan_to_num(counts).ravel(), low=corners[:, 0, 1]))
    return made


def _error_bars(ax, made):
    """Read the error bars, with the points that belong to them.

    Returns:
        tuple[set, bool]: The artists that were read, and whether some could not be placed.
    """
    read, lost = set(), False
    for container in ax.containers:
        if not isinstance(container, ErrorbarContainer):
            continue
        line, caps, bars = container.lines
        read.update(map(id, (*caps, *bars)))
        owner = next((mark for mark in made if mark.kind == 'bar' and mark.low is None and len(mark.y) == len(bars[0].get_segments())), None) if bars else None
        if line is not None and str(line.get_label()) != 'None' and len(line.get_xdata()):
            x, y = (np.asarray(part, dtype=float) for part in line.get_data(orig=False))
            if owner is None or not np.allclose(np.sort(owner.y), np.sort(x if owner.sideways else y), equal_nan=True):
                read.add(id(line))
                owner = _named_points(ax, x, y, _name(container), line.get_color())
                if owner is None:
                    lost = True
                    continue
                made.append(owner)
        ends = _ends_of(container, len(owner.y), owner.sideways) if owner is not None else None
        if ends is None:
            lost = lost or bool(bars)
        else:
            owner.low, owner.high = ends
    return read, lost


def marks_of(ax):
    """What is drawn on a plot.

    Args:
        ax (matplotlib.axes.Axes): The plot, after it was drawn once.

    Returns:
        tuple[list[Marks], list[Marks], bool]: The series that can be checked, the curves, and whether there is more,
        such as a picture.
    """
    made, curves, in_bars, more = [], [], set(), False
    for container in ax.containers:
        if isinstance(container, BarContainer):
            in_bars.update(map(id, container.patches))
            bars = _bars(ax, container)
            more = more or bars is None
            made += [bars] if bars else []
    groups = BOX_VALUES.get(ax) or []
    pies = _pies(ax)
    for patch in ax.patches:
        if id(patch) in in_bars or isinstance(patch, Wedge) or (groups and isinstance(patch, PathPatch)):
            continue
        found = None
        if isinstance(patch, StepPatch):
            heights, edges, _ = patch.get_data()
            found = np.asarray(edges, dtype=float), np.asarray(heights, dtype=float)
        elif isinstance(patch, Polygon):
            found = _steps(patch)
        if found is None:
            more = more or not _is_shade(ax, patch)
            continue
        color = patch.get_facecolor() if patch.get_fill() and patch.get_facecolor()[3] > 0 else patch.get_edgecolor()
        made.append(Marks('histogram', _name(patch), *found, color))
    for values, places, labels, sideways, violin in groups:
        ticks = _tick_names(ax, sideways)
        for number, (each, place) in enumerate(zip(values, places)):
            name = labels[number] if labels and number < len(labels) else _nearest(ticks, place)
            made.append(Marks('box', str(name), np.zeros(0), each, sideways=sideways, place=float(place), names=('violin',) if violin else ()))
    read, lost = _error_bars(ax, made)
    maps, grids = _maps(ax), _grids(ax)
    for collection in ax.collections:
        if id(collection) in read:
            continue
        if isinstance(collection, PathCollection):
            points = np.ma.asarray(collection.get_offsets()).astype(float).filled(np.nan)
            colors = collection.get_facecolors()
            color = colors[0] if len(colors) == 1 else None
            seen = np.isfinite(points).all(axis=1)
            made.append((_named_points(ax, *points[seen].T, _name(collection), color) if seen.any() else None)
                        or Marks('points', _name(collection), points[:, 0], points[:, 1], color))
        elif not groups and not (isinstance(collection, QuadMesh) and (maps or grids)):
            more = True
    for line in ax.lines:
        if id(line) in read or groups:
            continue
        x, y = (np.ma.asarray(part, dtype=float).filled(np.nan) if len(part) else np.zeros(0) for part in line.get_data(orig=False))
        seen = np.isfinite(x) & np.isfinite(y)
        dotted = line.get_marker() not in ('None', None, '', ' ')
        over_names = _named_points(ax, x[seen], y[seen], _name(line), line.get_color()) if dotted and seen.any() else None
        if over_names is not None:
            made.append(over_names)
        elif dotted and line.get_linestyle() in ('None', 'none', ' ', '') and len(x) > 2:
            made.append(Marks('points', _name(line), x, y, line.get_color()))
        elif len(x) > 2:
            curves.append(Marks('curve', _name(line), x, y, line.get_color(), place={'steps-mid': 0.5, 'steps-pre': 1.0, 'steps': 1.0}.get(line.get_drawstyle(), 0.0)))
    made += maps + pies + grids
    more = more or lost or (bool(ax.images) and not maps)
    colors = colors_of_names(ax)
    for mark in (*made, *curves):
        if not mark.name and mark.kind in ('bar', 'points', 'curve', 'histogram') and mark.color is not None:
            try:
                mark.name = colors.get(to_hex(mark.color), '')
            except (TypeError, ValueError):
                continue
    return [mark for mark in made if len(mark.y)], curves, more


def _is_shade(ax, patch):
    """Whether a patch only shades a part of the plot, as ``axvspan`` does."""
    ways = [getattr(ax, name)(which) for name in ('get_xaxis_transform', 'get_yaxis_transform') for which in ('grid', 'tick1')]
    return any(patch.get_data_transform() == way for way in ways)


def texts_of(ax):
    """The texts that tell what a plot shows: along x, along y, and its title with that of the figure."""
    figure = ax.get_figure()
    above = [axes_title(ax), figure._suptitle.get_text() if getattr(figure, '_suptitle', None) else '']
    along = []
    for axis, shared, together in ((ax.xaxis, '_supxlabel', ax.get_shared_x_axes()), (ax.yaxis, '_supylabel', ax.get_shared_y_axes())):
        texts = [axis.get_label().get_text(), getattr(figure, shared).get_text() if getattr(figure, shared, None) else '']
        texts += [getattr(other, axis.axis_name + 'axis').get_label().get_text() for other in together.get_siblings(ax)]
        along.append(next((text for text in texts if text), ''))
    return along[0], along[1], above[0], above[1]


def bar_text(ax):
    """The text beside the colours of a heat map."""
    for one in (*ax.images, *ax.collections):
        bar = getattr(one, 'colorbar', None)
        if bar is not None:
            return bar.ax.get_ylabel() or bar.ax.get_xlabel()
    return ''
