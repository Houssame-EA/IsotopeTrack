"""Numbers with a power of ten, for the axes and the texts of plots.

The user chooses the notation in the Settings, on the page Units & Format. It
goes for amounts: counts, masses, moles, diameters and concentrations. Numbers of
particles, times, ratios and percentages are always written plainly.
"""
from __future__ import annotations

import math
import re

from utils.unit import kind_of, units

RAISED = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")
MOST_DIGITS = 6
"""Digits after the point at an axis."""

_COUNTS = re.compile(r"\bcounts\b|\bcps\b|/mL\b", re.IGNORECASE)


def kind_of_name(name):
    """What an axis or a column shows, by its name.

    Args:
        name (str | None): Such as ``"Element Mass (fg)"``, also with a unit that
            the user chose, or ``"Signal [cps]"``.

    Returns:
        str | None: ``mass``, ``moles``, ``diameter``, ``concentration`` or
        ``counts``; None for what is always written plainly, such as a percentage.
    """
    name = str(name or "")
    if "%" in name:
        return None
    return kind_of(units.base_label(name)) or ("counts" if _COUNTS.search(name) else None)


def is_scientific():
    """Whether the user wants amounts with a power of ten."""
    return units.current.number_format == "scientific"


def parts(value, digits):
    """A number as a factor and a power of ten, such as ``("2.50", 3)``.

    Args:
        value (float): The number, which is finite.
        digits (int): Digits of the factor after its point.
    """
    factor, power = f"{value:.{digits}e}".split("e")
    return factor, int(power)


def raised(value, digits=2):
    """A number with a power of ten as plain text, such as ``"2.50×10³"``."""
    factor, power = parts(value, digits)
    return f"{factor}×10{str(power).translate(RAISED)}"


def tick_digits(value, spacing):
    """Digits after the point of the factor, so that a tick is exact and differs from its neighbours.

    Args:
        value (float): The number at the tick, which is not zero.
        spacing (float): How far it is from the next one.
    """
    least = max(0, math.floor(math.log10(abs(value)) + 1e-9) - math.floor(math.log10(spacing) + 1e-9))
    return next((digits for digits in range(least, MOST_DIGITS)
                 if abs(float(f"{value:.{digits}e}") - value) < 1e-3 * spacing), MOST_DIGITS)


def tick_texts(values, spacing, write=raised):
    """The numbers at an axis with powers of ten.

    Args:
        values (Iterable[float]): The numbers.
        spacing (float): How far they are from each other.
        write (callable): Writes a number with so many digits.

    Returns:
        list[str]: The texts; numbers from 1 to 10 have no power.
    """
    texts = []
    for value in values:
        if abs(value) < spacing * 1e-6:
            texts.append("0")
            continue
        digits = tick_digits(value, spacing)
        texts.append(f"{value:.{digits}f}" if 1 <= abs(value) < 10 else write(value, digits))
    return texts
