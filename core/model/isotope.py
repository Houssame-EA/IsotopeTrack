"""One isotope, and every name the app has for it.

The same isotope has a different name in different places:

- its mass, ``55.934942``, in the signals and in the selected isotopes;
- ``"Fe-55.9349"`` in the detection parameters, the thresholds, the limits and
  the calibration;
- ``("Fe", 55.934942)`` in the detected peaks;
- ``"56Fe"`` in the particles, the results and on screen.

``"56Fe"`` is to become the only one. Until then, :class:`Isotope` is the only
place where one name is turned into another.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True, order=True)
class Isotope:
    """An isotope of an element.

    Attributes:
        mass (float): Its mass in the periodic table, in u.
        element (str): Symbol of the element.
    """

    mass: float
    element: str

    @property
    def name(self):
        """str: Mass number and symbol, such as ``"56Fe"``."""
        return f"{round(self.mass)}{self.element}"

    @property
    def key(self):
        """str: Symbol and mass, such as ``"Fe-55.9349"``."""
        return f"{self.element}-{self.mass:.4f}"

    @property
    def pair(self):
        """tuple[str, float]: Symbol and mass, such as ``("Fe", 55.934942)``."""
        return self.element, self.mass

    @classmethod
    def of_pair(cls, pair):
        """The isotope of a pair.

        Args:
            pair (tuple[str, float]): Such as ``("Fe", 55.934942)``.

        Returns:
            Isotope: The isotope.
        """
        element, mass = pair
        return cls(mass, element)

    @staticmethod
    @lru_cache(maxsize=4096)
    def of_key(key):
        """The isotope of a key.

        Args:
            key (str): Such as ``"Fe-55.9349"``.

        Returns:
            Isotope: Its mass has the four decimals of the key.

        Raises:
            ValueError: The text is no such key.
        """
        element, _, mass = key.rpartition("-")
        if not element:
            raise ValueError(f"{key!r} is not the key of an isotope")
        return Isotope(float(mass), element)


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
