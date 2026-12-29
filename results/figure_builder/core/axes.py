"""The axes of a chart: their limits, ticks and labels."""

from __future__ import annotations

import numpy as np

from results.figure_builder.core.expressions import pretty
from results.figure_builder.core.spec import RIGHT_AXIS_KINDS
from results.figure_builder.core.values import float_or_none, numbers
from results.figures.base.power_ticks import write_powers


def style_axes(ax, panel, table, style, x_default='', y_default='', swap=False):
    """Apply labels, limits, scales' cosmetics, guide lines, frame and ticks."""
    xl = panel.get('x_label') or (pretty(x_default, table, style) if x_default else '')
    yl = panel.get('y_label') or (pretty(y_default, table, style) if y_default else '')
    if swap:
        xl, yl = yl, xl
    if xl:
        ax.set_xlabel(xl)
    if yl:
        ax.set_ylabel(yl)
    if panel.get('title'):
        ax.set_title(panel['title'])
    xmin, xmax = float_or_none(panel.get('x_min')), float_or_none(panel.get('x_max'))
    ymin, ymax = float_or_none(panel.get('y_min')), float_or_none(panel.get('y_max'))
    if xmin is not None or xmax is not None:
        ax.set_xlim(left=xmin, right=xmax)
    if ymin is not None or ymax is not None:
        ax.set_ylim(bottom=ymin, top=ymax)
    for v in numbers(panel.get('hlines')):
        ax.axhline(v, color='#555555', lw=1, ls='--', zorder=1)
    for v in numbers(panel.get('vlines')):
        ax.axvline(v, color='#555555', lw=1, ls='--', zorder=1)
    if panel.get('grid'):
        which_axis = panel.get('grid_axis') or 'both'
        gcol = panel.get('grid_color') or '#d9dde3'
        ax.grid(True, which='major', axis=which_axis, color=gcol, lw=0.6, ls=(0, (4, 3)), zorder=0)
        if panel.get('grid_minor'):
            ax.minorticks_on()
            ax.grid(True, which='minor', axis=which_axis, color=gcol, lw=0.35, ls=':', alpha=0.8,
                    zorder=0)
        ax.set_axisbelow(True)
    frame = panel.get('frame', 'open')
    keep_right = bool(panel.get('y2')) and panel.get('kind') in RIGHT_AXIS_KINDS
    for side in ('top', 'right', 'left', 'bottom'):
        if frame == 'box':
            visible = True
        elif frame == 'none':
            visible = False
        else:
            visible = side in ('left', 'bottom') or (side == 'right' and keep_right)
        ax.spines[side].set_visible(visible)
    if panel.get('minor_ticks'):
        ax.minorticks_on()
    ax.tick_params(which='both', direction=panel.get('tick_dir') or 'out',
                   top=frame == 'box', right=frame == 'box' and not keep_right)
    for axis, key in (('x', 'sci_x'), ('y', 'sci_y')):
        scale = ax.get_xscale() if axis == 'x' else ax.get_yscale()
        if panel.get(key) and scale == 'linear':
            ax.ticklabel_format(style='sci', axis=axis, scilimits=(0, 0), useMathText=True)
    rot = float(panel.get('xtick_rotation') or 0)
    if rot:
        for t in ax.get_xticklabels():
            t.set_rotation(rot)
            t.set_ha('right' if 0 < rot < 90 else 'center')
            if rot % 90 == 0:
                t.set_rotation_mode('default')
    if panel.get('aspect_equal'):
        ax.set_aspect('equal', adjustable='datalim')
    apply_axis_controls(ax, panel)


TICK_FORMATS = {
    'auto': 'Automatic',
    'plain': 'Plain numbers (100, 1000)',
    'sci': 'Scientific (1×10³)',
    'power': 'Powers of ten (10³)',
    'int': 'Whole numbers',
    '1dp': 'One decimal',
    '2dp': 'Two decimals',
    'percent': 'Percent (adds %)',
    'thousands': 'Thousands separator (1,000)',
}
"""Tick label formats offered for each axis."""


def _formatter(fmt: str):
    """A matplotlib tick formatter for one of :data:`TICK_FORMATS` (None = automatic)."""
    from matplotlib import ticker
    if fmt == 'plain':
        return ticker.FuncFormatter(lambda v, _p: f'{v:g}' if abs(v) < 1e6 else f'{v:.0f}')
    if fmt == 'sci':
        def sci(v, _p):
            if v == 0:
                return '0'
            exp = int(np.floor(np.log10(abs(v))))
            mant = v / 10 ** exp
            return f'${mant:g}\\times10^{{{exp}}}$' if abs(mant - 1) > 1e-9 else f'$10^{{{exp}}}$'
        return ticker.FuncFormatter(sci)
    if fmt == 'power':
        return ticker.LogFormatterMathtext()
    if fmt == 'int':
        return ticker.FuncFormatter(lambda v, _p: f'{v:.0f}')
    if fmt == '1dp':
        return ticker.FuncFormatter(lambda v, _p: f'{v:.1f}')
    if fmt == '2dp':
        return ticker.FuncFormatter(lambda v, _p: f'{v:.2f}')
    if fmt == 'percent':
        return ticker.FuncFormatter(lambda v, _p: f'{v:g}%')
    if fmt == 'thousands':
        return ticker.FuncFormatter(lambda v, _p: f'{v:,.0f}')
    return None


def _set_ticks(axis, text, scale):
    """Tick spacing (a single number) or exact tick values (a comma list)."""
    from matplotlib import ticker
    text = str(text or '').strip()
    if not text:
        return
    values = numbers(text)
    if not values:
        return
    if len(values) > 1 or ',' in text or ';' in text:
        axis.set_major_locator(ticker.FixedLocator(values))
        return
    step = values[0]
    if step <= 0:
        return
    if scale == 'log':
        axis.set_major_locator(ticker.LogLocator(base=step if step > 1 else 10))
    else:
        axis.set_major_locator(ticker.MultipleLocator(step))


def apply_axis_controls(ax, panel):
    """Tick spacing, tick formats, reversed axes and axis colour of one panel."""
    from matplotlib import ticker
    _set_ticks(ax.xaxis, panel.get('x_ticks'), ax.get_xscale())
    _set_ticks(ax.yaxis, panel.get('y_ticks'), ax.get_yscale())
    for axis, key in ((ax.xaxis, 'x_format'), (ax.yaxis, 'y_format')):
        fmt = _formatter(panel.get(key) or 'auto')
        if fmt is not None:
            axis.set_major_formatter(fmt)
            axis.set_minor_formatter(ticker.NullFormatter())
        elif axis.get_scale() == 'linear' and not panel.get(f'sci_{key[0]}'):
            write_powers(axis)
    if panel.get('invert_x') and not ax.xaxis_inverted():
        ax.invert_xaxis()
    if panel.get('invert_y') and not ax.yaxis_inverted():
        ax.invert_yaxis()
    color = panel.get('axis_color')
    if color:
        for spine in ax.spines.values():
            spine.set_color(color)
        ax.tick_params(which='both', colors=color)
        ax.xaxis.label.set_color(color)
        ax.yaxis.label.set_color(color)


NARROW_LOG = 10.0
"""Ratio of a log axis's two ends below which its ticks are written as plain numbers."""

SHORT_LOG = 150.0
"""Ratio of a log axis's two ends below which its ticks run 1, 2, 5, 10 in plain numbers."""


def _span(axis) -> float:
    """Ratio of the two ends of a log axis's view, infinite when it reaches zero."""
    lo, hi = sorted(axis.get_view_interval())
    return hi / lo if lo > 0 else float('inf')


def tidy_log_ticks(ax) -> None:
    """Give short log axes plain tick labels at round values.

    An axis showing less than a decade has at most one power of ten in
    view, so matplotlib labels the ticks between as ``2×10⁰`` or
    ``2.025×10⁰``; this writes ``2`` and ``2.025`` at evenly chosen values
    instead. An axis showing about two decades or less often has a single
    labelled tick; it gets ticks at 1, 2 and 5 times each power of ten,
    written as ``0.5``, ``1``, ``2``. An axis with a tick format or tick
    positions of its own is left as it is, and the choice is made when the
    figure is drawn, so zooming out brings the powers of ten back.
    """
    from matplotlib import ticker

    class Locator(ticker.LogLocator):
        """Powers of ten, or round values when under a decade is in view."""

        def tick_values(self, vmin, vmax):
            lo, hi = sorted((vmin, vmax))
            if lo > 0 and hi / lo < NARROW_LOG:
                return ticker.MaxNLocator(nbins=5, steps=[1, 2, 2.5, 5, 10]).tick_values(lo, hi)
            if lo > 0 and hi / lo < SHORT_LOG:
                decades = np.arange(np.floor(np.log10(lo)), np.ceil(np.log10(hi)) + 1)
                return np.concatenate([m * 10.0 ** decades for m in (1.0, 2.0, 5.0)])
            return super().tick_values(vmin, vmax)

    class Major(ticker.LogFormatterSciNotation):
        """Powers of ten, or plain numbers when under a decade is in view."""

        def __call__(self, x, pos=None):
            if _span(self.axis) < SHORT_LOG:
                return f'{x:.5g}'
            return super().__call__(x, pos)

    class Minor(ticker.LogFormatterSciNotation):
        """Minor tick labels, left out when under a decade is in view."""

        def __call__(self, x, pos=None):
            if _span(self.axis) < SHORT_LOG:
                return ''
            return super().__call__(x, pos)

    if getattr(ax, 'name', '') != 'rectilinear':
        return
    for axis, scale in ((ax.xaxis, ax.get_xscale()), (ax.yaxis, ax.get_yscale())):
        if scale != 'log':
            continue
        if type(axis.get_major_formatter()) is not ticker.LogFormatterSciNotation:
            continue
        if type(axis.get_major_locator()) is not ticker.LogLocator:
            continue
        axis.set_major_locator(Locator())
        axis.set_major_formatter(Major())
        minor = axis.get_minor_formatter()
        if type(minor) is ticker.LogFormatterSciNotation:
            axis.set_minor_formatter(Minor(labelOnlyBase=False,
                                           minor_thresholds=minor.minor_thresholds))


def raise_isotopes(ax, labels) -> None:
    """Write the isotopes named in a panel's title, axis labels and legend with a raised mass number.

    Automatic axis labels already do; this brings the title, the labels
    typed by hand or set by an Insights story, and legend entries such as
    ``With 27Al`` in line with them. Only the
    isotopes the data holds are touched, so a sample called ``10X`` keeps
    its name.

    Args:
        ax: The panel's axes.
        labels: The isotope labels of the particle table.
    """
    from results.figure_builder.core.richtext import with_isotopes
    known = set(labels or ())
    if not known:
        return
    artists = [ax.title, ax.xaxis.label, ax.yaxis.label]
    legend = ax.get_legend()
    if legend is not None:
        artists += list(legend.get_texts())
    for artist in artists:
        text = artist.get_text()
        if text:
            artist.set_text(with_isotopes(text, known))


def xtick_rotation(panel: dict, default: float = 45.0) -> float:
    """X tick rotation of the panel; 0 stays 0, only a missing value gives *default*."""
    value = panel.get('xtick_rotation')
    return default if value is None or value == '' else float(value)
