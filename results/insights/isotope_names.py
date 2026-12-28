"""What the name of an isotope says: its mass, its element, and which isotopes belong together."""

from __future__ import annotations

import re


def symbol_of(label: str) -> str:
    """Element symbol of an isotope label such as ``"56Fe"`` or ``"Fe56"``."""
    m = re.match(r"^\d*\s*([A-Z][a-z]?)", str(label or "").strip())
    return m.group(1) if m else str(label)


def mass_symbol(label: str) -> tuple[int | None, str | None]:
    """Split an isotope label into mass number and symbol.

    Accepts ``"56Fe"`` and ``"Fe56"``.

    Args:
        label: Isotope label.

    Returns:
        ``(mass, symbol)``, or ``(None, None)`` for a label without a mass.
    """
    text = str(label).strip()
    m = re.match(r"^(\d+)([A-Za-z]{1,3})$", text) or re.match(r"^([A-Za-z]{1,3})(\d+)$", text)
    if not m:
        return None, None
    a, b = m.groups()
    if a.isdigit():
        return int(a), b
    return int(b), a


def same_element(a: str, b: str) -> bool:
    """Return whether two labels are isotopes of one element.

    Isotopes of one element always rise and fall together, so a pair like
    ²⁰⁶Pb and ²⁰⁸Pb is never reported as a correlation, a co-occurrence or a
    fixed ratio. It is an isotope ratio, handled by
    :func:`~results.insights.searches.isotope_ratios.analyse_isotope_ratios`.
    """
    sa, sb = mass_symbol(a)[1], mass_symbol(b)[1]
    return sa is not None and sa == sb


def mass_related(a: str, b: str) -> bool:
    """Return whether two masses could be an oxide, hydroxide or M²⁺ of each other.

    Pairs related this way are left to the interference detector, so they are
    not reported a second time as a fixed ratio or a co-occurrence.
    """
    ma, mb = mass_symbol(a)[0], mass_symbol(b)[0]
    if not ma or not mb:
        return False
    return abs(ma - mb) in (16, 17) or ma == 2 * mb or mb == 2 * ma
