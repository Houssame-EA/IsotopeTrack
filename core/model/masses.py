"""Which of the measured masses each isotope takes."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from core.model.isotope import SAME_MASS

CHOSEN_WITHIN = 0.02
"""How far from a mass that the user chose the one of another sample may be, in u."""

NOT_MEASURED = None
"""What is chosen for an isotope that is to have no signal."""


@dataclass(frozen=True)
class MassRules:
    """How the measured mass of an isotope is found.

    An isotope takes the measured mass that is closest to its own one, unless
    the user chose another.

    Attributes:
        largest (float): How far that mass may be, in u.
        chosen (dict[str, float | None]): What the user chose instead, by the
            name of the isotope; :data:`NOT_MEASURED` for no signal.
    """

    largest: float = SAME_MASS
    chosen: dict = field(default_factory=dict)

    def measured(self, name, mass, masses):
        """The mass at which an isotope was measured.

        Args:
            name (str): Name of the isotope, such as ``"56Fe"``.
            mass (float): Its mass in the periodic table, in u.
            masses (Iterable[float] | None): What was measured.

        Returns:
            float | None: One of *masses*, None when none belongs to it.
        """
        masses = np.asarray([] if masses is None else masses, dtype=float)
        wanted = self.chosen.get(name, mass)
        if wanted is NOT_MEASURED or not masses.size:
            return None
        closest = float(masses[np.argmin(np.abs(masses - wanted))])
        return closest if abs(closest - wanted) <= (CHOSEN_WITHIN if name in self.chosen else self.largest) else None

    def is_left_out(self, name):
        """Whether the user chose that an isotope has no signal."""
        return name in self.chosen and self.chosen[name] is NOT_MEASURED

    def to_project(self):
        """The rules as plain values, for a project file; None when nothing was changed."""
        return {"largest": self.largest, "chosen": dict(self.chosen)} if self != MassRules() else None

    @classmethod
    def from_project(cls, saved):
        """Read what :meth:`to_project` gave.

        Args:
            saved (dict | None): The plain values.

        Returns:
            MassRules: The rules, those of a new project when there are none.
        """
        if not saved:
            return cls()
        return cls(float(saved["largest"]),
                   {str(name): None if mass is None else float(mass) for name, mass in saved["chosen"].items()})
