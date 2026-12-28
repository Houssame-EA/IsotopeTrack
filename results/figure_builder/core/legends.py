"""The legend of a panel, inside or outside the chart."""

from __future__ import annotations

from results.figure_builder.core.groups import Group


def label_n(g: Group, n: int, panel) -> str:
    """Legend label for a group, with its count when requested."""
    return f'{g.label} (n={n})' if panel.get('show_n', True) else g.label


def legend_kwargs(panel, n_items: int, default_loc: str | None = None) -> dict:
    """Matplotlib legend placement keywords for the panel's legend setting."""
    loc = panel.get('legend_loc') or 'best'
    if loc == 'best' and default_loc:
        loc = default_loc
    cols = max(1, int(panel.get('legend_cols') or 1))
    framed = bool(panel.get('legend_frame', True)) and loc not in ('outside right', 'below', 'above', 'ternary')
    kw = {'frameon': framed, 'fontsize': panel.get('legend_size') or 'small', 'ncol': cols}
    if framed:
        kw.update(framealpha=0.88, facecolor=panel.get('panel_bg') or 'white', edgecolor='#d0d5dd', fancybox=True,
                  borderpad=0.5, handletextpad=0.5)
    if panel.get('legend_title'):
        kw['title'] = panel['legend_title']
    xy = panel.get('legend_xy') or []
    if loc == 'custom' and len(xy) == 2:
        kw.update(loc='upper left', bbox_to_anchor=(float(xy[0]), float(xy[1])), borderaxespad=0)
        kw['_custom'] = True
        return kw
    if loc == 'custom':
        loc = 'best'
    if loc == 'outside right':
        kw.update(loc='upper left', bbox_to_anchor=(1.02, 1.0), borderaxespad=0)
    elif loc == 'below':
        kw.update(loc='upper center', bbox_to_anchor=(0.5, -0.16),
                  ncol=max(cols, min(4, n_items)))
    elif loc == 'above':
        kw.update(loc='lower center', bbox_to_anchor=(0.5, 1.02),
                  ncol=max(cols, min(4, n_items)))
    elif loc == 'ternary':
        kw.update(loc='upper center', bbox_to_anchor=(0.5, -0.3),
                  ncol=max(cols, min(3, n_items)))
    else:
        kw['loc'] = loc
    return kw


def add_legend(ax, panel, extra=None, default_loc=None, min_items=2):
    """Add a legend when the panel has enough labelled series."""
    if not panel.get('legend', True):
        return
    h, labels = ax.get_legend_handles_labels()
    for x in extra or []:
        if x is not None:
            h.append(x)
            labels.append(x.get_label())
    if len(h) >= min_items:
        kw = legend_kwargs(panel, len(h), default_loc)
        custom = kw.pop('_custom', False)
        leg = ax.legend(h, labels, markerscale=1.4, **kw)
        leg._fb_custom = custom


def place_below_axis(ax, leg, renderer, pad: float = 0.03) -> None:
    """Hang a below-the-plot legend just under the X tick labels and axis title.

    A fixed offset would land on the axis title of a short panel; measuring
    the axis keeps the legend clear of it whatever the panel's height.
    """
    try:
        if getattr(ax, 'name', '') == 'ternary':
            box = ax.get_tightbbox(renderer, bbox_extra_artists=[])
        else:
            box = ax.xaxis.get_tightbbox(renderer)
    except Exception:
        box = None
    if box is None:
        return
    y = ax.transAxes.inverted().transform((0, box.y0))[1] - pad
    leg.set_bbox_to_anchor((0.5, y), transform=ax.transAxes)


def keep_between(ax, leg, renderer, left, right) -> None:
    """Move a legend under the plot sideways until it is between two places of the figure.

    Args:
        ax: The plot.
        leg: Its legend, placed by :func:`place_below_axis`.
        renderer: What draws the figure.
        left (float): Where the panel begins, as a share of the width of the figure.
        right (float): Where it ends.
    """
    figure = ax.figure.transFigure
    box = leg.get_window_extent(renderer).transformed(figure.inverted())
    move = max(0.0, left - box.x0) - max(0.0, box.x1 - right)
    if box.width > right - left:
        move = (left + right - box.x0 - box.x1) / 2
    if abs(move) < 1e-4:
        return
    anchor = leg.get_bbox_to_anchor().transformed(ax.transAxes.inverted())
    share = move * (figure.transform((1, 0)) - figure.transform((0, 0)))[0] / ax.get_window_extent(renderer).width
    leg.set_bbox_to_anchor((min(0.79, max(0.21, anchor.x0 + share)), anchor.y0), transform=ax.transAxes)


def is_below(ax, leg) -> bool:
    """Whether a legend hangs under the plot."""
    anchor = leg.get_bbox_to_anchor()
    if anchor is None:
        return False
    a = anchor.transformed(ax.transAxes.inverted())
    return a.y0 < 0 and 0.2 < a.x0 < 0.8


def _shrink_for_legend(fig, ax, leg, rect, renderer, partners, original, allow_width=True):
    """Shrink ``ax`` (and its partners) until ``leg`` fits inside ``rect``; True on success.

    ``allow_width=False`` is used for legends above or below the plot: those
    cannot be fixed by narrowing the plot, only by fewer columns. A legend
    under the plot is re-hung below the axis labels on every step.
    """
    right = rect[0] + rect[2]
    bottom, top = 1 - rect[1] - rect[3], 1 - rect[1]
    below = is_below(ax, leg)
    for _ in range(6):
        if below:
            place_below_axis(ax, leg, renderer)
        box = leg.get_window_extent(renderer).transformed(fig.transFigure.inverted())
        pos = ax.get_position()
        dx = max(0.0, box.x1 - (right - 0.005))
        dy_low = max(0.0, (bottom + 0.005) - box.y0)
        dy_high = max(0.0, box.y1 - (top - 0.005))
        if dx <= 1e-4 and dy_low <= 1e-4 and dy_high <= 1e-4:
            return True
        if dx > 1e-4 and not allow_width:
            return False
        w = pos.width - dx
        y0, h = pos.y0, pos.height
        if dy_low > 1e-4:
            y0 += dy_low
            h -= dy_low
        if dy_high > 1e-4:
            h -= dy_high
        if w < 0.55 * original.width or h < 0.5 * original.height:
            return False
        for a in [ax] + partners:
            a.set_position([pos.x0, y0, w, h])
    return False


def fit_outside_legend(fig, ax, rect):
    """Make a legend placed outside the plot fit inside its panel.

    The plot shrinks to make room. If an outside-right legend is too wide,
    it is moved below the plot; if that does not fit either, it goes back
    inside the plot.
    """
    leg = ax.get_legend()
    if leg is None or leg.get_bbox_to_anchor() is None or getattr(leg, '_fb_custom', False):
        return
    canvas = fig.canvas
    if not hasattr(canvas, 'get_renderer'):
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        canvas = FigureCanvasAgg(fig)
    renderer = canvas.get_renderer()
    original = ax.get_position()
    partners = [o for o in fig.axes if o is not ax and abs(o.get_zorder() - ax.get_zorder()) < 0.5
                and getattr(o, '_colorbar', None) is None]
    if _shrink_for_legend(fig, ax, leg, rect, renderer, partners, original):
        return
    for a in [ax] + partners:
        a.set_position(original)
    handles = list(getattr(leg, 'legend_handles', None) or getattr(leg, 'legendHandles', []))
    labels = [t.get_text() for t in leg.get_texts()]
    title = leg.get_title().get_text() or None
    size = leg.get_texts()[0].get_fontsize() if labels else None
    anchor = leg.get_bbox_to_anchor().transformed(ax.transAxes.inverted())
    was_right = anchor.x0 > 0.9
    vertical = anchor.y0 < 0 or anchor.y0 > 1
    if vertical and not was_right:
        loc = leg._loc
        ncols = getattr(leg, '_ncols', 1)
        bbox = (anchor.x0, anchor.y0)
        leg.remove()
        for n in range(max(1, ncols - 1), 0, -1):
            trial = ax.legend(handles, labels, loc=loc, bbox_to_anchor=bbox, ncol=n,
                              frameon=False, fontsize=size, title=title)
            if _shrink_for_legend(fig, ax, trial, rect, renderer, partners, original,
                                  allow_width=False):
                return
            for a in [ax] + partners:
                a.set_position(original)
            trial.remove()
        ax.legend(handles, labels, loc='best', frameon=False, fontsize=size, title=title)
        return
    leg.remove()
    if was_right:
        for n in range(min(3, max(1, len(labels))), 0, -1):
            below = ax.legend(handles, labels, loc='upper center', bbox_to_anchor=(0.5, -0.14),
                              ncol=n, frameon=False, fontsize=size, title=title)
            if _shrink_for_legend(fig, ax, below, rect, renderer, partners, original,
                                  allow_width=False):
                return
            for a in [ax] + partners:
                a.set_position(original)
            below.remove()
    ax.legend(handles, labels, loc='best', frameon=False, fontsize=size, title=title)


def merge_legend(ax, panel, extra_handles):
    """Rebuild a panel's legend so it also lists ``extra_handles``."""
    if not extra_handles or not panel.get('legend', True):
        return
    leg = ax.get_legend()
    handles_, labels = [], []
    if leg is not None:
        handles_ = list(getattr(leg, 'legend_handles', None) or getattr(leg, 'legendHandles', []))
        labels = [t.get_text() for t in leg.get_texts()]
        leg.remove()
    handles_ += list(extra_handles)
    labels += [h.get_label() for h in extra_handles]
    kw = legend_kwargs(panel, len(handles_))
    custom = kw.pop('_custom', False)
    new = ax.legend(handles_, labels, **kw)
    new._fb_custom = custom
