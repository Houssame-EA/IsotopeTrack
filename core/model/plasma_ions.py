"""Ions of the plasma, the water and the air, which have peaks beside those of the isotopes."""
from __future__ import annotations

import re
from functools import lru_cache

ATOMS = {"H": 1.00782503, "C": 12.0, "N": 14.0030740, "O": 15.9949146, "Cl": 34.9688527, "Ar": 39.9623831}
"""Mass of the most common isotope of each element that they are made of, in u."""

ELECTRON = 0.00054858

FORMULAS = """OH H2O H3O C2 C2H CN C2H2 HCN C2H3 CO N2 CH2N C2H4 N2H CHO C2H5 NO HNO CH3O H2NO O2 HO2 H2O2 H3O2 ClH
C3H3 C3H5 CO2 N2O CO2H C3H7 N2OH NO2 HNO2 ClO ClOH ArH ArC ArN ArO ArOH ArH2O ArCl Ar2 Ar2H""".split()

CLOSE = 0.003
"""How far a peak may be from the mass of an ion, in u."""

_BELOW, _PART = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉"), re.compile(r"([A-Z][a-z]?)(\d*)")


@lru_cache(maxsize=1)
def _ions():
    """dict[str, float]: Mass of each ion in u, by its name."""
    return {formula.translate(_BELOW) + "⁺": sum(ATOMS[atom] * int(count or 1) for atom, count in _PART.findall(formula))
            - ELECTRON for formula in FORMULAS}


def ion_at(mass):
    """The ion that has a mass.

    Args:
        mass (float): The mass of a peak, in u.

    Returns:
        str | None: Such as ``"H₃O⁺"``, None when none is as close as
        :data:`CLOSE`.
    """
    name, exact = min(_ions().items(), key=lambda ion: abs(ion[1] - mass))
    return name if abs(exact - mass) <= CLOSE else None
