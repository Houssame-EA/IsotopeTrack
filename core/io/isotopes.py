"""How the isotopes are written in a project file.

A project keeps the names that version 1.15 of the app gave to the isotopes,
so that an older version can still open it.
"""
from __future__ import annotations

from core.model.isotope import isotopes_of


def lookup_for_older_versions(selection):
    """The selected isotopes by name, as version 1.15 and older keep them.

    They need it to show the open isotope while a project opens. Newer
    versions do not read it.

    Args:
        selection (dict[str, list[float]] | None): Masses by element symbol.

    Returns:
        dict[str, tuple[str, float, str]]: Such as
        ``{"56Fe": ("Fe", 55.934942, "Fe-55.9349")}``.
    """
    return {isotope.name: (*isotope.pair, isotope.key) for isotope in isotopes_of(selection)}
