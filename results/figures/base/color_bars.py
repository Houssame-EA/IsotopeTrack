"""Which value has which colour in a Matplotlib figure, and the bar that shows it."""

import math

import matplotlib
import numpy as np
from matplotlib.colors import ListedColormap, LogNorm, Normalize
from matplotlib.ticker import FuncFormatter, LogLocator, NullFormatter

from results.figures.base.fonts import text_style
from results.figures.base.power_ticks import write_powers
from utils.unit import units

PALE = 0.87
"""How bright a colour can be to be seen on white, from 0 to 1."""


def clear_colors(name):
    """The colours of a colour map, without the pale ones at its ends.

    Dots and other small marks in those colours cannot be seen on a white
    figure.

    Args:
        name (str): Name of the colour map.

    Returns:
        matplotlib.colors.ListedColormap: The other colours, in their order.
    """
    whole = matplotlib.colormaps[name]
    clear = np.flatnonzero(whole(np.linspace(0, 1, 512))[:, :3] @ (0.299, 0.587, 0.114) < PALE) / 511
    return ListedColormap(whole(np.linspace(clear[0], clear[-1], 256)), name)


def color_scale(values, log=False, low=None, high=None):
    """Find which value has which colour.

    Args:
        values (numpy.ndarray): The values, NaN where there is none.
        log (bool): Whether the colours follow the logarithm of the values. The
            scale still names the values themselves.
        low (float | None): The value with the first colour, or None for 0, and
            with *log* for the smallest value.
        high (float | None): The value with the last colour, or None for the largest value.

    Returns:
        matplotlib.colors.Normalize: The scale.
    """
    there = values[np.isfinite(values) & (values > 0)]
    largest = float(there.max()) if there.size else 1.0
    if not log:
        return Normalize(0.0 if low is None else low, largest if high is None else high)
    smallest = float(there.min()) if there.size else largest / 10
    if low is not None and high is not None and 0 < low < high:
        smallest, largest = low, high
    return LogNorm(smallest, largest if largest > smallest else 10 * smallest)


def add_color_bar(figure, colors, label, config, axes=None, place=None):
    """Show which value has which colour.

    Args:
        figure (matplotlib.figure.Figure): The figure.
        colors (matplotlib.cm.ScalarMappable): What has the colours.
        label (str): What the values are, with their unit.
        config (dict): The settings of the figure, for the font.
        axes (matplotlib.axes.Axes | None): The plot that the bar stands beside.
        place (matplotlib.axes.Axes | None): Where the bar goes, instead.

    Returns:
        matplotlib.colorbar.Colorbar: The bar.
    """
    where = {"ax": axes, "shrink": 0.8, "pad": 0.02, "aspect": 24} if place is None else {"cax": place}
    bar = figure.colorbar(colors, **where)
    bar.outline.set_visible(False)
    bar.ax.set_navigate(False)
    if isinstance(bar.norm, LogNorm):
        if bar.norm.vmax / bar.norm.vmin < 100:
            bar.ax.yaxis.set_major_locator(LogLocator(subs=(1.0, 2.0, 5.0)))
        bar.ax.yaxis.set_major_formatter(FuncFormatter(log_tick))
        bar.ax.yaxis.set_minor_formatter(NullFormatter())
    else:
        write_powers(bar.ax.yaxis)
    style = text_style(config)
    bar.ax.tick_params(labelsize=style["fontsize"], colors=style["color"], labelfontfamily=style["fontfamily"])
    for number in bar.ax.get_yticklabels():
        number.set(fontweight=style["fontweight"], fontstyle=style["fontstyle"])
    bar.set_label(units.relabel(label), **style)
    return bar


def log_tick(value, _=None):
    """A number at a logarithmic scale: plain for everyday numbers, else ``a × 10ⁿ``.

    The power is written in the font of the other numbers, also in fonts that
    have no small raised digits.
    """
    if value <= 0:
        return ""
    if 1e-3 <= value < 1e4:
        return f"{value:g}"
    power = math.floor(math.log10(value) + 1e-9)
    digits = round(value / 10 ** power, 3)
    ten = f"10^{{{power}}}"
    number = ten if digits == 1 else rf"{digits:g}\times{ten}"
    return rf"$\mathregular{{{number}}}$"
