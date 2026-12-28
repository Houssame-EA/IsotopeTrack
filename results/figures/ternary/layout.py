"""Where the triangles of a figure, their tables and the colour bar stand."""

import math

from results.figures.ternary.drawing import ROOT

LETTERS = 18
"""How many times the size of the font goes into the side of a triangle at least; the font gets smaller for it."""

PAD = 0.6
"""Room at the edges, as a multiple of the size of the font."""

TITLE = 1.6
"""Height of a title, as a multiple of the size of the font."""

SMALLER = (0.9, 0.8, 0.7, 0.6, 0.5)
"""Sizes of the font in a table to try, as a multiple of that of the names."""

ENOUGH = 0.87
"""Part of its possible size that a triangle has to keep beside a table, before the table gets smaller."""


def lay_out(figure, plots, columns, bar, chosen):
    """Make all triangles of the same size, as large as their names and tables allow.

    Args:
        figure (matplotlib.figure.Figure): The figure.
        plots (list[TernaryPlot]): The triangles.
        columns (int): How many stand next to each other.
        bar (matplotlib.colorbar.Colorbar | None): The colour bar.
        chosen (float): The size of the font that the user chose, in points.
    """
    renderer, point = figure.canvas.get_renderer(), figure.dpi / 72
    width, height = figure.bbox.size
    rows, titled = math.ceil(len(plots) / columns), any(plot.title for plot in plots)
    side, size = 0.75 * min(width / columns, height / rows * 2 / ROOT), 0.0
    for _ in range(3):
        now = max(4.0, min(chosen, side / point / LETTERS))
        if abs(now - size) < 0.03 * now:
            break
        size, letter = now, now * point
        room = (width - _place_bar(figure, bar, size, renderer)) / columns, height / rows
        left, below, right, above, away = plots[0].reach(size, side, renderer)
        over = above + TITLE * letter * titled
        free = room[0] - left - right - 2 * PAD * letter, room[1] - below - over - 2 * PAD * letter
        side = max(10.0, min(free[0], free[1] * 2 / ROOT))
    for plot in plots:
        plot.write(size)
    pad, tables, largest = PAD * letter, [plot.table for plot in plots if plot.table], side
    title = max(plot.axes.title.get_window_extent(renderer).width for plot in plots) if titled else 0.0
    across, up, top = *_usual(pad + left, pad + below, free, side, titled), 0.0
    for smaller in SMALLER if tables else ():
        wide, high = (max(ends) * point for ends in zip(*(
            table.write(max(5.0, smaller * size), renderer) for table in tables)))
        beside = not titled or 2 * (pad + wide) + title + 2 * pad <= room[0]
        top = room[1] - pad - (0 if beside else TITLE * letter)
        beyond, low = room[0] - pad - right - pad - wide, top - high
        side = max(10.0, min(largest, beyond + ((low - pad - below) / 2 - away) * 2 / ROOT))
        across, up = _usual(pad + left, pad + below, free, side, titled)
        up = min(up, low - 2 * away + ROOT * (beyond - side))
        across = max(across, pad + wide + (away - (low - up) / 2) * 2 / ROOT)
        if side >= ENOUGH * largest:
            break
    for place, plot in enumerate(plots):
        row, column = divmod(place, columns)
        plot.place(column * room[0] + across, height - (row + 1) * room[1] + up, side,
                   room[1] - up - pad - 1.2 * letter)
        if plot.table:
            plot.table.move_to((pad - across) / side, (top - up) / side * 2 / ROOT)


def _usual(left, below, free, side, titled):
    """Where a triangle stands in its part of the figure when nothing is in its way, in pixels.

    It is in the middle, or right below its title.

    Args:
        left (float): Where the room for the triangle begins at the left.
        below (float): Where it begins below.
        free (tuple): Width and height of that room.
        side (float): Side of the triangle.
        titled (bool): Whether a title stands above it.
    """
    return left + (free[0] - side) / 2, below + (free[1] - side * ROOT / 2) * (1 if titled else 0.5)


def _place_bar(figure, bar, size, renderer):
    """Put the colour bar at the right side of the figure.

    Returns:
        float: The width that it takes with its numbers and its label, in pixels.
    """
    if bar is None:
        return 0.0
    width, thick = figure.bbox.width, size * figure.dpi / 72
    bar.ax.tick_params(labelsize=size)
    bar.ax.yaxis.label.set_size(size)
    bar.ax.set_position((0.5, 0.2, thick / width, 0.6))
    taken = bar.ax.get_tightbbox(renderer).width + PAD * thick
    bar.ax.set_position((1 - taken / width, 0.2, thick / width, 0.6))
    return taken + PAD * thick
