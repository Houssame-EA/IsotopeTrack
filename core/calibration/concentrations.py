"""Concentrations of ionic standards: read from their names, and in ppb."""
from __future__ import annotations

import re

PPB = {"ppb": 1.0, "ppm": 1000.0, "ppt": 0.001, "ng/L": 0.001, "µg/L": 1.0, "mg/L": 1000.0}
"""How many ppb one of each unit is."""

BLANKS = ("blank", "blanc", "blk", "background", "bkg", "zero")
"""Words in the name of a standard that has none of the element."""

_NUMBER = r"(\d+(?:\.\d+)?)"
_PER_LITRE = r"(?:/l|\s*l[-/]1)"
_PATTERNS = (
    (rf"{_NUMBER}\s*ppb", "ppb"),
    (rf"{_NUMBER}\s*[\u03bc\u00b5u]g{_PER_LITRE}", "µg/L"),
    (rf"{_NUMBER}\s*ppm", "ppm"),
    (rf"{_NUMBER}\s*mg{_PER_LITRE}", "mg/L"),
    (rf"{_NUMBER}\s*ppt", "ppt"),
    (rf"{_NUMBER}\s*ng{_PER_LITRE}", "ng/L"),
    (rf"{_NUMBER}\s*$", None),
    (rf"^{_NUMBER}(?:\D|$)", None),
)
"""How a concentration is written in a name, with its unit; the first one that fits counts."""


def in_ppb(value, unit):
    """A concentration in ppb.

    Args:
        value (float): The concentration.
        unit (str): Its unit, see :data:`PPB`.

    Returns:
        float: The same in ppb.
    """
    return value * PPB[unit]


def concentration_in(name):
    """The concentration that the name of a standard tells.

    Args:
        name (str): Such as ``"Au 5 ppb"``, ``"blank"`` or ``"10"``.

    Returns:
        tuple[float, str | None] | None: The value and its unit, None for a
        number without a unit. None when the name tells no concentration.
    """
    name = name.lower().strip()
    if any(word in name for word in BLANKS):
        return 0.0, None
    for pattern, unit in _PATTERNS:
        found = re.search(pattern, name)
        if found:
            return float(found[1]), unit
    numbers = (float(number) for number in re.findall(rf"\b{_NUMBER}\b", name))
    return next(((number, None) for number in numbers if 0.01 <= number <= 10000), None)
