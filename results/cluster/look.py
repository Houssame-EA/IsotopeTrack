"""The fonts and colours of the clustering figures, in the light and the dark theme."""

from __future__ import annotations

import logging

import numpy as np

from results.figures.base.fonts import font_of, font_properties
from tools.theme import theme
from utils.unit import units

_itk_log = logging.getLogger('IsotopeTrack.results.cluster.look')


def current_plot_palette():
    """Return the colours of the clustering figures and window in the theme of the app.

    Returns:
        dict: Colour of each role (bg, surface, border, text, accent, …) and
            ``dark``, whether the theme is dark.
    """
    pal = theme.palette
    dark = pal.name == 'dark'
    return {
        'bg':          pal.bg_secondary,
        'surface':     pal.bg_primary,
        'surface_alt': pal.bg_tertiary,
        'border':      pal.border_subtle,
        'border_str':  pal.border,
        'text':        pal.text_primary,
        'text_muted':  pal.text_muted,
        'plot_bg':     pal.plot_bg,
        'plot_face':   pal.plot_bg,
        'grid':        pal.border,
        'disabled':    pal.disabled,
        'accent':      pal.accent,
        'success':     pal.success,
        'warning':     pal.warning,
        'danger':      pal.danger,
        'dark':        dark,
    }


ALGO_LINE_STYLES = {
    'K-Means':           dict(color='#2563EB', ls='-',  marker='o'),
    'Hierarchical':      dict(color='#DC2626', ls='-',  marker='s'),
    'DBSCAN':            dict(color='#16A34A', ls='--', marker='^'),
    'HDBSCAN':           dict(color='#7C3AED', ls='--', marker='v'),
    'Spectral':          dict(color='#D97706', ls='-',  marker='D'),
    'SOM':               dict(color='#0891B2', ls='-',  marker='P'),
    'MiniBatch K-Means': dict(color='#4F46E5', ls='--', marker='p'),
    'Birch':             dict(color='#DB2777', ls='-',  marker='H'),
    'Mean Shift':        dict(color='#65A30D', ls='--', marker='X'),
    'OPTICS':            dict(color='#EA580C', ls='--', marker='*'),
    'Gaussian Mixture':  dict(color='#9333EA', ls='-',  marker='8'),
}


def mix(first, second, part):
    """Return a colour between two colours.

    Args:
        first (str): Hex colour.
        second (str): Hex colour.
        part (float): 0 gives the first colour, 1 the second.
    """
    a, b = (np.array([int(c[i:i + 2], 16) for i in (1, 3, 5)]) for c in (first, second))
    return '#%02x%02x%02x' % tuple(np.round(a + (b - a) * part).astype(int))


def font_scale(cfg, role='label'):
    """Return a (FontProperties, color) pair scaled for a given text role.

    All figure text derives its family, style, weight and color from the user's
    font settings via :func:`font_properties`.  This helper additionally
    applies a consistent *relative* size offset per role so the visual
    hierarchy (title > label > tick/legend > cell) scales proportionally with
    the chosen base size.  For example, at base size 12 the legend renders at
    10; at base size 16 it renders at 14.

    Role offsets (relative to the base size, floored so text never vanishes):
        * ``'title'``  → base + 1, bold
        * ``'label'``  → base + 0
        * ``'tick'``   → base - 2
        * ``'legend'`` → base - 3
        * ``'annot'``  → base - 2
        * ``'cell'``   → base - 5

    Args:
        cfg (dict): Configuration dictionary providing font settings.
        role (str): One of ``'title'``, ``'label'``, ``'tick'``, ``'legend'``,
            ``'annot'`` or ``'cell'``.

    Returns:
        tuple[matplotlib.font_manager.FontProperties, str]: A freshly-copied
            FontProperties sized for the role, and the text color string.
    """
    offsets = {'title': 1, 'label': 0, 'tick': -2,
               'legend': -3, 'annot': -2, 'cell': -5}
    floors = {'title': 8, 'label': 7, 'tick': 6,
              'legend': 6, 'annot': 6, 'cell': 5}
    fp = font_properties(cfg).copy()
    family = fp.get_family()
    family = list(family) if isinstance(family, (list, tuple)) else [family]
    if 'DejaVu Sans' not in family:
        fp.set_family(family + ['DejaVu Sans'])
    base = fp.get_size_in_points()
    fp.set_size(max(base + offsets.get(role, 0), floors.get(role, 6)))
    if role == 'title':
        fp.set_weight('bold')
    return fp, _text_color(cfg)


def _text_color(cfg):
    """Resolve the colour for figure text in a theme-consistent way.

    The user's explicit font colour (``font_color``) always wins. When it is
    left at the default black (``#000000``) — i.e. the user never overrode it —
    the active theme's text colour is used instead, so titles, labels, ticks
    and annotations read correctly in both light and dark mode across every
    figure in the dialog.

    Args:
        cfg (dict): Configuration dictionary.

    Returns:
        str: Hex colour string for figure text.
    """
    chosen = (font_of(cfg).color or '').strip()
    if chosen.lower() not in ('', '#000000', '#000', 'black'):
        return chosen
    return plot_theme(cfg)['text']


def muted_color(cfg):
    """Theme-aware muted colour for placeholder / empty-state text."""
    pal = cfg.get('_theme') or current_plot_palette()
    return pal.get('text_muted', '#64748B')


def empty_message(ax, cfg, text):
    """Draw a centered, theme- and font-consistent placeholder message.

    Used for empty/no-data states so they share the same font family and a
    legible muted colour across every figure instead of a bare hardcoded
    ``fontsize`` + grey.

    Args:
        ax (matplotlib.axes.Axes): Target axes.
        cfg (dict): Configuration dictionary.
        text (str): Message to display.
    """
    fp_lbl, _ = font_scale(cfg, 'label')
    ax.text(0.5, 0.5, text, ha='center', va='center',
            transform=ax.transAxes,
            fontproperties=fp_lbl, color=muted_color(cfg))


def plot_theme(cfg):
    """Return plot colours (face, grid, text) for the active theme.

    Reads the palette stashed in ``cfg['_theme']`` by the dialog's
    ``_apply_theme``; falls back to light-mode values when absent (e.g. when a
    figure is drawn before the theme is applied or outside the dialog).

    Args:
        cfg (dict): Configuration dictionary.

    Returns:
        dict: Keys ``face``, ``grid``, ``text``, ``dark`` (bool).
    """
    pal = cfg.get('_theme') or current_plot_palette()
    return {
        'face': pal.get('plot_face', '#FAFAFA'),
        'grid': pal.get('grid', '#CBD5E1'),
        'text': pal.get('text', '#1E293B'),
        'border': pal.get('border_str', '#CBD5E1'),
        'dark': bool(pal.get('dark', cfg.get('_dark', False))),
    }


def bar_edge(cfg):
    """Return the colour that separates neighbouring bars: the plot background.

    White edges glow on a dark plot, so bars are outlined in the plot's own
    face colour instead, which reads as a thin gap in both themes.
    """
    return plot_theme(cfg)['face']


def style_ax(ax, cfg, xlabel='', ylabel='', title=''):
    """Apply consistent visual styling to a matplotlib Axes.

    Args:
        ax (matplotlib.axes.Axes): Target axes to style.
        cfg (dict): Configuration dictionary providing font settings.
        xlabel (str): X-axis label text; omitted when empty.
        ylabel (str): Y-axis label text; omitted when empty.
        title (str): Axes title text; omitted when empty.
    """
    th = plot_theme(cfg)
    fp_lbl, _ = font_scale(cfg, 'label')
    fp_title, _ = font_scale(cfg, 'title')
    fp_tick, _ = font_scale(cfg, 'tick')
    col = th['text']
    ax.set_facecolor(th['face'])
    ax.grid(True, alpha=0.25, linewidth=0.5, color=th['grid'])
    for spine in ax.spines.values():
        spine.set_color(th['border'])
        spine.set_linewidth(0.8)
    if xlabel:
        ax.set_xlabel(units.relabel(xlabel), fontproperties=fp_lbl, color=col)
    if ylabel:
        ax.set_ylabel(units.relabel(ylabel), fontproperties=fp_lbl, color=col)
    if title:
        ax.set_title(title, fontproperties=fp_title, color=col, pad=10)
    ax.tick_params(labelsize=fp_tick.get_size_in_points(), colors=col)
    for lab in (*ax.get_xticklabels(), *ax.get_yticklabels()):
        lab.set_fontproperties(fp_tick)
        lab.set_color(col)
