"""Axes of Matplotlib that follow the notation of the Settings."""

import numpy as np
from matplotlib.ticker import ScalarFormatter

from utils import notation


def write_powers(axis):
    """Let the numbers of an axis follow the notation that the user chose.

    An axis with ticks of its own, such as names, stays as it is.

    Args:
        axis (matplotlib.axis.Axis): The axis, which is not logarithmic.
    """
    if notation.is_scientific() and type(axis.get_major_formatter()) is ScalarFormatter:
        axis.set_major_formatter(PowerTicks())


class PowerTicks(ScalarFormatter):
    """The numbers of an axis, with a power of ten when its name says that it shows an amount."""

    def _is_amount(self):
        """Whether the axis shows an amount, such as a mass."""
        return notation.kind_of_name(self.axis.get_label_text()) is not None

    def get_offset(self):
        """The factor at the end of the axis, which amounts do not need."""
        return "" if self._is_amount() else super().get_offset()

    def __call__(self, value, pos=None):
        """The number at a tick."""
        if not self._is_amount():
            return super().__call__(value, pos)
        places = self.axis.get_majorticklocs()
        spacing = float(np.min(np.diff(places))) if len(places) > 1 else abs(value) or 1.0
        return notation.tick_texts([float(value)], spacing, with_power)[0]


def with_power(value, digits):
    """A number with a power of ten, in the font of the other numbers."""
    factor, power = notation.parts(value, digits)
    return rf"$\mathregular{{{factor}\times10^{{{power}}}}}$"
