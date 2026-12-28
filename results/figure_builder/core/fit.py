"""Makes room for titles, labels and legends, so that nothing is cut."""

from __future__ import annotations

from matplotlib.ticker import FixedLocator

from results.figure_builder.core.legends import is_below, keep_between, place_below_axis


def fit_decorations(fig, handles_: dict, rect, pad: float = 0.008):
    """Shrink a panel's plot so every label, tick, legend and colour bar stays in its rectangle.

    All axes belonging to the panel (main, right axis, colour bar, pair-plot
    cells) are scaled together, so their relative layout is kept.

    Args:
        fig: The figure (already drawn once is not required).
        handles_: The panel's artist record (``ax``, ``ax2``, ``cbar``, ``extra_axes``).
        rect: The panel rectangle ``[x, y, w, h]`` (figure fractions, top-left origin).
        pad: Breathing room kept inside the rectangle, in figure fractions.
    """
    ax = handles_.get('ax')
    if ax is None:
        return
    group = [ax]
    if handles_.get('ax2') is not None:
        group.append(handles_['ax2'])
    if handles_.get('cbar') is not None:
        group.append(handles_['cbar'].ax)
    group.extend(handles_.get('extra_axes') or [])
    visible = [a for a in group if a.get_visible()]
    if not visible:
        return
    canvas = fig.canvas
    if not hasattr(canvas, 'get_renderer'):
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        canvas = FigureCanvasAgg(fig)
    renderer = canvas.get_renderer()
    left, right = rect[0] + pad, rect[0] + rect[2] - pad
    bottom, top = 1 - rect[1] - rect[3] + pad, 1 - rect[1] - pad
    inv = fig.transFigure.inverted()
    legends = [a.get_legend() for a in visible if a.get_legend() is not None]
    for leg in legends:
        leg.set_in_layout(False)
    for one in visible:
        _turn_crowded(one, renderer)
    try:
        _fit_group(visible, renderer, inv, left, right, bottom, top)
    finally:
        for leg in legends:
            leg.set_in_layout(True)
    for a in visible:
        leg = a.get_legend()
        if leg is not None and is_below(a, leg):
            _hang_inside(a, leg, visible, renderer, inv, bottom)
            keep_between(a, leg, renderer, left, right)


def _turn_crowded(ax, renderer):
    """Turn the names under a plot when they run into each other. Names that the user turned stay."""
    names = [label for label in ax.get_xticklabels() if label.get_text().strip()]
    if (len(names) < 2 or not isinstance(ax.xaxis.get_major_locator(), FixedLocator)
            or any(label.get_rotation() for label in names)
            or not any(letter.isalpha() for label in names for letter in label.get_text())):
        return
    boxes = sorted((label.get_window_extent(renderer) for label in names), key=lambda box: box.x0)
    if all(one.x1 + 2 < other.x0 for one, other in zip(boxes, boxes[1:])):
        return
    for label in names:
        label.set_rotation(25)
        label.set_ha('right')
        label.set_rotation_mode('anchor')


def _hang_inside(ax, leg, group, renderer, inv, bottom):
    """Re-hang a below-the-plot legend under the axis labels and lift the plot if it overflows.

    Fitting the labels moves the plot, so the legend is placed again; when it
    then reaches below the panel, the plot (with its partner axes) is raised
    by the overflow, keeping at least 40% of its height.
    """
    for _ in range(4):
        place_below_axis(ax, leg, renderer)
        box = leg.get_window_extent(renderer).transformed(inv)
        overflow = bottom - box.y0
        if overflow <= 1e-4:
            return
        pos = ax.get_position()
        if pos.height - overflow < 0.4 * pos.height:
            return
        for a in group:
            q = a.get_position()
            a.set_position([q.x0, q.y0 + overflow, q.width, q.height - overflow])


def _fit_group(visible, renderer, inv, left, right, bottom, top):
    """Scale a group of axes until their tight boxes fit inside the given bounds."""
    for _ in range(3):
        boxes = []
        for a in visible:
            try:
                tb = a.get_tightbbox(renderer)
            except Exception:
                tb = None
            if tb is not None and tb.width > 0:
                boxes.append(tb.transformed(inv))
        if not boxes:
            return
        x0 = min(b.x0 for b in boxes)
        x1 = max(b.x1 for b in boxes)
        y0 = min(b.y0 for b in boxes)
        y1 = max(b.y1 for b in boxes)
        over_l = max(0.0, left - x0)
        over_r = max(0.0, x1 - right)
        over_b = max(0.0, bottom - y0)
        over_t = max(0.0, y1 - top)
        if max(over_l, over_r, over_b, over_t) < 1e-3:
            return
        movable = [a for a in visible if a.get_axes_locator() is None]
        if not movable:
            return
        positions = [a.get_position() for a in movable]
        gx0 = min(p.x0 for p in positions)
        gx1 = max(p.x1 for p in positions)
        gy0 = min(p.y0 for p in positions)
        gy1 = max(p.y1 for p in positions)
        nx0, nx1 = gx0 + over_l, gx1 - over_r
        ny0, ny1 = gy0 + over_b, gy1 - over_t
        if nx1 - nx0 < 0.25 * (gx1 - gx0) or ny1 - ny0 < 0.25 * (gy1 - gy0):
            return
        sx = (nx1 - nx0) / max(1e-9, gx1 - gx0)
        sy = (ny1 - ny0) / max(1e-9, gy1 - gy0)
        for a, p in zip(movable, positions):
            a.set_position([nx0 + (p.x0 - gx0) * sx, ny0 + (p.y0 - gy0) * sy,
                            p.width * sx, p.height * sy])
