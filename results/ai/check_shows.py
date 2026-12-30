"""``shows(ax, ...)``: with it the AI tells in a short, fixed form what a plot shows, so that the app can work it out again.

What it tells is not believed. The app works out the numbers from the particles with it, and compares them with the plot.
"""
from __future__ import annotations

import re
import weakref
from dataclasses import dataclass

from results.ai.check_values import PREFIXES

TOLD = weakref.WeakKeyDictionary()
"""What was told about each plot."""

HELP = """After drawing, tell the app what a plot shows when it is a ratio, a formula or only a part of the particles, so that it can check it:
  shows(ax, 'mass:Si/mass:Al', where='n_elements >= 2 and mass:Al > 1')   x= and y= for a scatter plot, stat='median' for bars
  where={'27Al': 'mass:27Al > 3.7', '28Si': 'mass:28Si > 1.6'} when each isotope has a condition of its own
  names: counts:, mass:, moles:, d: (diameter) with an isotope or element, n_elements, time; and, or, not, + - * / log10()"""


@dataclass(frozen=True)
class Told:
    """What the AI told about a plot.

    Attributes:
        x (str): Formula of the values, or of those along x.
        y (str): Formula of those along y.
        where (str): Which particles; empty for all.
        stat (str): What bars show, such as ``median``.
        each (tuple[tuple[str, str], ...]): Isotopes with a condition of their own.
    """

    x: str = ''
    y: str = ''
    where: str = ''
    stat: str = ''
    each: tuple = ()

    @property
    def filters(self):
        """str: The conditions, for the user."""
        text = self.where or '; '.join(text for _, text in self.each)
        return re.sub(r'\d+\.\d{4,}', lambda number: f"{float(number.group()):.4g}", text)


def shows(ax, value='', x='', y='', where='', stat='', **_more):
    """Tell the app what a plot shows; it checks the plot against the particles with it.

    Args:
        ax (matplotlib.axes.Axes): The plot, or several.
        value (str): Formula of the values, such as ``'mass:Si/mass:Al'``.
        x (str): Formula along x, for a scatter plot.
        y (str): Formula along y, for a scatter plot.
        where (str | dict): Condition for the particles, such as ``'mass:Fe > 5'``, or one for each isotope.
        stat (str): What bars show: ``number``, ``percent``, ``median``, ``mean``, ``geometric mean`` or ``sum``.
    """
    each = tuple((str(isotope), str(text)) for isotope, text in where.items()) if isinstance(where, dict) else ()
    for one in getattr(ax, 'flat', ax if isinstance(ax, (list, tuple)) else [ax]):
        try:
            TOLD[one] = Told(str(x or value or ''), str(y or ''), '' if each else str(where or ''), str(stat or ''), each)
        except TypeError:
            continue


def plain_column(text, values):
    """The column that a formula is, when it is only one quantity of one isotope.

    Args:
        text (str): Such as ``"mass:48Ti"``.
        values (Values): The data.

    Returns:
        tuple[str, str] | None: Quantity and isotope.
    """
    found = re.fullmatch(r"(\w+):(\d+[A-Z][a-z]?)", values.translated(text).strip())
    quantity = {short: name for name, short in PREFIXES.items()}.get(found.group(1)) if found else None
    return (quantity, found.group(2)) if quantity and found.group(2) in values.labels else None
