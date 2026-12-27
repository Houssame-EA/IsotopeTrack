"""How the measured quantities are named in the text of a finding, and their units."""

from __future__ import annotations

from utils.unit import kind_of, units

DATA_KEY_LABELS: dict[str, str] = {
    "elements": "Counts",
    "element_mass_fg": "Element Mass (fg)",
    "particle_mass_fg": "Particle Mass (fg)",
    "element_moles_fmol": "Element Moles (fmol)",
    "particle_moles_fmol": "Particle Moles (fmol)",
    "element_diameter_nm": "Element Diameter (nm)",
    "particle_diameter_nm": "Particle Diameter (nm)",
}
"""Measurement keys mapped to the display names the plot nodes expect."""

_DATA_KEY_UNITS: dict[str, str] = {
    "elements": "counts",
    "element_mass_fg": "fg",
    "particle_mass_fg": "fg",
    "element_moles_fmol": "fmol",
    "particle_moles_fmol": "fmol",
    "element_diameter_nm": "nm",
    "particle_diameter_nm": "nm",
}
"""Short unit suffixes for writing measured values into card text."""


def shown_unit(data_key: str) -> str:
    """Unit to write after a value of *data_key* in card text: the app's chosen one.

    Values are measured in the base units; convert them with
    ``units.convert_for(value, data_key)`` before writing them next to this.
    """
    return units.relabel(_DATA_KEY_UNITS.get(data_key, ""))


def shown_text(value: float, data_key: str) -> str:
    """A value of *data_key* with its unit, such as ``"1.23 fg"``.

    Args:
        value: The value, already in the unit that the user chose.
        data_key: What was measured, one of :data:`DATA_KEY_LABELS`.
    """
    return f"{units.text(value, kind_of(data_key) or 'counts', '.3g')} {shown_unit(data_key)}"


DATA_KEY_NOUNS: dict[str, str] = {
    "elements": "intensity",
    "element_mass_fg": "mass",
    "particle_mass_fg": "particle mass",
    "element_moles_fmol": "molar",
    "particle_moles_fmol": "particle molar",
    "element_diameter_nm": "size",
    "particle_diameter_nm": "particle size",
}
"""How to name each measurement in a sentence."""
