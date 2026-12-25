"""One isotope, under the one name that the app uses for it: ``"56Fe"``.

The signals, the parameters, the detected peaks, the thresholds, the limits, the
calibration, the particles and the results are all kept by this name.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from functools import lru_cache

from core.model.elements import element_data

SAME_MASS = 0.5
"""Two masses that are as close as this, in u, are the same channel."""

_NAME = re.compile(r"(\d+)([A-Z][a-z]?)")
_SUPERSCRIPT = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")


@dataclass(frozen=True, order=True)
class Isotope:
    """An isotope of an element.

    Attributes:
        mass (float): Its mass, in u.
        element (str): Symbol of the element.
    """

    mass: float
    element: str

    @property
    def name(self):
        """str: Mass number and symbol, such as ``"56Fe"``."""
        return f"{round(self.mass)}{self.element}"

    @property
    def superscript(self):
        """str: The name as it is written on plots, such as ``"⁵⁶Fe"``."""
        return str(round(self.mass)).translate(_SUPERSCRIPT) + self.element

    @staticmethod
    def named(name):
        """The isotope with a name.

        Args:
            name (str): Such as ``"56Fe"``.

        Returns:
            Isotope: With the mass of the periodic table, or with its mass
            number as mass when it is not in the table.

        Raises:
            ValueError: The text is not the name of an isotope.
        """
        found = _periodic_table().get(name)
        if found is None:
            parts = _NAME.fullmatch(name)
            if parts is None:
                raise ValueError(f"{name!r} is not the name of an isotope")
            found = Isotope(float(parts[1]), parts[2])
        return found


@lru_cache(maxsize=1)
def _periodic_table():
    """dict[str, Isotope]: The isotopes of the periodic table, by name."""
    return {isotope["label"]: Isotope(isotope["mass"], element["symbol"])
            for element in element_data() for isotope in element["isotopes"]}


def isotopes_of(selection):
    """The isotopes of a selection, one after the other.

    Args:
        selection (dict[str, list[float]] | None): Masses by element symbol,
            as the periodic table gives them.

    Returns:
        list[Isotope]: In the order of the selection.
    """
    return [Isotope(mass, element) for element, masses in (selection or {}).items()
            for mass in masses]


def isotope_at(mass, names=None, within=SAME_MASS):
    """The isotope that is measured at a mass.

    Args:
        mass (float): The mass, in u.
        names (Iterable[str] | None): The isotopes to look through; None for
            those of the periodic table.
        within (float): Largest difference from the mass, in u.

    Returns:
        str | None: The name of the closest isotope, None when none is as close.
    """
    names = _periodic_table() if names is None else names
    difference, name = min(((abs(Isotope.named(name).mass - mass), name) for name in names),
                           default=(math.inf, None))
    return name if difference <= within else None


def isotopes_by_name(selection):
    """The isotopes of a selection, by name.

    Args:
        selection (dict[str, list[float]] | None): Masses by element symbol.

    Returns:
        dict[str, Isotope]: Such as ``{"56Fe": Isotope(55.93494, "Fe")}``.
    """
    return {isotope.name: isotope for isotope in isotopes_of(selection)}
