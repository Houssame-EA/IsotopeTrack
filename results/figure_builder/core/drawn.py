"""Figures that were drawn elsewhere, such as by the AI assistant, as panels whose parts can still be changed.

A panel of the kind ``'drawn'`` stores what was drawn, plain and JSON-serialisable::

    {'size': [6.5, 4.2],
     'data': [{'was': {'color': '#1f77b4', 'alpha': 0.5, ...}, 'pieces': [...]}],
     'scale': {'cmap': 'viridis', 'low': 0.0, 'top': 5.0, 'log': False, 'label': 'Fe (fg)', 'bar': True},
     'x_names': [[0, 'Sample A'], [1, 'Sample B']], 'y_names': []}

The rows in the panel's ``parts`` are what the user edits: one for each line, set of points, set of bars and so on,
with the number of its entry in ``data``. A setting that is still as in ``was`` leaves each piece as it was drawn,
so a panel looks like its figure until something is changed.

A piece has a ``type``: ``line``, ``points``, ``shapes`` (bars, areas), ``mesh`` (fields in colours), ``picture`` or
``texts``. ``where`` tells what its numbers mean: ``data``, ``across`` (x from 0 to 1 of the panel), ``up`` (y from 0
to 1 of the panel) or ``axes`` (both).
"""

from __future__ import annotations

from results.figure_builder.core.images import pack, unpack
from results.figure_builder.core.styles import MARKERS

KIND = 'drawn'
"""The kind of these panels."""

EDITED = 'color', 'alpha', 'size', 'line', 'style', 'marker'
"""What a row of ``parts`` can change of its pieces."""

ALL_MARKERS = {'': 'None', **MARKERS, '<': 'Triangle left', '>': 'Triangle right', 'd': 'Thin diamond',
               'p': 'Pentagon', 'H': 'Hexagon turned', '|': 'Vertical line', '_': 'Horizontal line', ',': 'Pixel'}
"""The markers that a part can have."""

KEPT = 'data',
"""What a row of ``parts`` has besides what the user sees."""


def pack_all(**arrays) -> dict:
    """Arrays as short text, see :func:`results.figure_builder.core.images.pack`."""
    return {name: pack(values) for name, values in arrays.items()}


def unpacked(piece, name):
    """An array of a piece, None when it has none."""
    return unpack(piece[name]) if piece.get(name) else None


def changes(part, was) -> dict:
    """What the user changed of a part.

    Args:
        part (dict): Its row in the panel's ``parts``.
        was (dict): How it was drawn.

    Returns:
        dict: The new values, without those that are as they were.
    """
    def same(new, old):
        if isinstance(new, (int, float)) and isinstance(old, (int, float)):
            return abs(new - old) < 0.005 + 1e-6 * abs(old)
        return (new or '') == (old or '')
    return {name: part[name] for name in EDITED if name in part and not same(part[name], was.get(name))}


def changed_piece(piece, part, was) -> dict:
    """A piece as it is drawn now.

    A change goes to those pieces of a part that looked like the part, so that the caps of error bars keep their
    marker when the points get another one.

    Args:
        piece (dict): As it was drawn.
        part (dict): Its row in the panel's ``parts``.
        was (dict): How the part was drawn.

    Returns:
        dict: The piece with the changes.
    """
    new = {name: value for name, value in changes(part, was).items()
           if name == 'alpha' or (piece.get(name) or 0) == (was.get(name) or 0)}
    now = {**piece, **new}
    if 'color' in new:
        if piece.get('edge') and piece['edge'] == piece.get('color'):
            now['edge'] = new['color']
        now.pop('colors', None)
        if piece['type'] != 'mesh':
            now.pop('values', None)
    return now


def shape_of(panel) -> float | None:
    """Width over height of the figure that a panel comes from; None for other panels."""
    size = (panel.get(KIND) or {}).get('size')
    return float(size[0]) / float(size[1]) if size else None
