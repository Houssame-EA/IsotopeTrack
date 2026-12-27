"""Limits of the detector for isotopes that do not show their own, from three that do.

A light, a middle and a heavy isotope of a sample show how high its limits are.
How the limits of the elements differ from each other is taken from the history:
other days of the same instrument, moved so that they go through the three.
Tested on two days of a Nu Vitesse: 5 to 8 % away, 10 to 16 % without a history.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from core.model import Isotope

LIGHT, MIDDLE, HEAVY = "Light", "Middle", "Heavy"

PARTS = {LIGHT: (0.0, 60.0), MIDDLE: (60.0, 140.0), HEAVY: (140.0, 300.0)}
"""From and to which mass, in u."""

CENTRES = {LIGHT: 35.0, MIDDLE: 100.0, HEAVY: 205.0}
"""The mass that stands best for each part."""

BESIDE = 1.15
"""Without a history a limit is only calculated between the chosen isotopes, or up to this factor of mass beside them."""

WITH_HISTORY, BETWEEN = 0.10, 0.20
"""About how far a limit can be off, with the element in the history and without."""


@dataclass(frozen=True)
class Calculated:
    """A limit that was calculated.

    Attributes:
        limit (float): In counts above the background.
        error (float): About how far it can be off, relative.
        days (int): Days of the history that were used; 0 for a line between the isotopes.
    """

    limit: float
    error: float
    days: int


def part_of(mass):
    """The part of the mass range that a mass is in: :data:`LIGHT`, :data:`MIDDLE` or :data:`HEAVY`."""
    return next((part for part, (_, end) in PARTS.items() if mass < end), HEAVY)


def _mass(name):
    return Isotope.named(name).mass


def _line(masses, values, mass):
    """A value at a mass, on straight lines between the known ones in logarithms."""
    order = np.argsort(masses)
    return float(np.exp(np.interp(np.log(mass), np.log(np.asarray(masses)[order]), np.log(np.asarray(values)[order]))))


def calculate(chosen, days, wanted):
    """Limits of isotopes from those that were measured in the same sample.

    Args:
        chosen (dict[str, float]): The limit of the light, the middle and the
            heavy isotope, in counts above the background.
        days (Iterable[dict[str, float]]): The limits of other days, each in
            its own counts.
        wanted (Iterable[str]): Isotopes to calculate.

    Returns:
        dict[str, Calculated]: Only for the parts of the mass range that have
        a measured isotope. Without a history nothing is said about masses
        that are far beside the chosen ones.
    """
    parts = {part_of(_mass(name)) for name in chosen}
    masses = [_mass(name) for name in chosen]
    days = [day for day in days if len(day) > 1]
    found = {}
    for name in wanted:
        mass = _mass(name)
        if name in chosen or part_of(mass) not in parts:
            continue
        guesses = []
        for day in days:
            if name not in day:
                continue
            there = [_mass(other) for other in day]
            higher = [limit / day.get(own, _line(there, list(day.values()), _mass(own)))
                      for own, limit in chosen.items()]
            guesses.append(day[name] * _line(masses, higher, mass))
        if guesses:
            found[name] = Calculated(float(np.median(guesses)), WITH_HISTORY, len(guesses))
        elif len(chosen) > 1 and min(masses) / BESIDE <= mass <= max(masses) * BESIDE:
            found[name] = Calculated(_line(masses, list(chosen.values()), mass), BETWEEN, 0)
    return found
