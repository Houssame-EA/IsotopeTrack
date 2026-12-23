"""Mass, moles and diameter of the isotopes in each particle.

Everything that depends on the calibration is the same for all the signals of
an isotope in a sample. It is given once, as :class:`IsotopeFactors`, and used
on all the counts together.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from core.model import ParticleTable
from core.model.columns import Choices
from core.model.particles import TOTALS

AMOUNT_FIELDS = (
    "element_mass_fg", "element_moles_fmol", "particle_mass_fg", "particle_moles_fmol",
    "element_diameter_nm", "particle_diameter_nm", "mass_fg",
)
"""Particle keys worked out from the counts, one number per isotope."""

FACTOR_FIELDS = ("mass_fractions_used", "densities_used", "molar_masses")
"""Particle keys that say which calibration values were used."""

SHARE_FIELDS = {"mass_percentages": "element_mass_fg", "mole_percentages": "element_moles_fmol"}
"""Particle keys with the share of each isotope, and what they are a share of."""

_SUMS = {
    "total_element_mass_fg": "element_mass_fg",
    "total_element_moles_fmol": "element_moles_fmol",
    "total_particle_mass_fg": "particle_mass_fg",
    "total_particle_moles_fmol": "particle_moles_fmol",
}


@dataclass(frozen=True)
class IsotopeFactors:
    """What turns the counts of one isotope into mass, moles and diameter.

    Attributes:
        counts_per_fg (float | None): Counts given by 1 fg; every amount is 0
            when it is None or not above 0.
        atomic_mass (float): Atomic mass of the element, g/mol.
        mass_fraction (float): Share of the element in its compound.
        molecular_weight (float | None): Of the compound, g/mol.
        element_density (float | None): Of the pure element, g/cm³.
        compound_density (float | None): Of the compound, g/cm³.
    """

    counts_per_fg: float | None
    atomic_mass: float
    mass_fraction: float = 1.0
    molecular_weight: float | None = None
    element_density: float | None = None
    compound_density: float | None = None

    @property
    def calibrated(self):
        """Whether counts can be turned into a mass."""
        return bool(self.counts_per_fg and self.counts_per_fg > 0 and self.atomic_mass > 0)

    @property
    def densities(self):
        """The densities, as kept with each particle."""
        return {"element_density": self.element_density,
                "compound_density": self.compound_density}


def _above_zero(value):
    """The number when there is one above 0, else NaN."""
    return float(value) if value and value > 0 else math.nan


def _diameter(mass, density):
    """Diameter in nm of spheres of some masses (fg), 0 where it is not known."""
    size = ((6 * (mass * 1e-15)) / (np.pi * density)) ** (1 / 3) * 1e7
    return np.where(np.isfinite(size), size, 0.0)


def _amounts(counts, which, factors):
    """Every amount of some signals.

    Args:
        counts (np.ndarray): Counts of each signal, above 0.
        which (np.ndarray): Position in *factors* of each signal's isotope.
        factors (list[IsotopeFactors]): Factors of each isotope.

    Returns:
        dict[str, np.ndarray]: One value per signal for each of
        :data:`AMOUNT_FIELDS`.
    """
    def each(value):
        return np.array([value(f) for f in factors], dtype=float)[which]

    known = np.array([f.calibrated for f in factors], dtype=bool)[which]
    with np.errstate(invalid="ignore", divide="ignore"):
        element_mass = counts / each(lambda f: f.counts_per_fg if f.calibrated else math.nan)
        element_moles = element_mass / each(lambda f: f.atomic_mass)
        particle_mass = element_mass / each(lambda f: f.mass_fraction)
        weight = each(lambda f: _above_zero(f.molecular_weight))
        particle_moles = np.where(weight > 0, particle_mass / weight, element_moles)
        size = _diameter(element_mass, each(lambda f: _above_zero(f.element_density)))
        density = each(lambda f: _above_zero(f.compound_density))
        particle_size = np.where(density > 0, _diameter(particle_mass, density), size)
    found = (element_mass, element_moles, particle_mass, particle_moles, size, particle_size,
             particle_mass)
    return {name: np.where(known, values, 0.0) for name, values in zip(AMOUNT_FIELDS, found)}


def with_amounts(particles, factors):
    """The particles with mass, moles, diameter, sums and shares worked out again.

    Isotopes without factors, and counts of 0 or less, keep the values they
    had and do not count in the sums.

    Args:
        particles (list[dict] | ParticleTable): The particles of one sample.
        factors (dict[str, IsotopeFactors]): Factors by isotope label.

    Returns:
        list[dict] | ParticleTable: The same list with its particles changed,
        or a new table.
    """
    if not isinstance(particles, ParticleTable):
        _write(particles, factors)
        return particles
    if "elements" in particles.irregular or TOTALS in particles.irregular:
        held = particles.to_dicts()
        _write(held, factors)
        return ParticleTable.from_dicts(held)
    return _table_with_amounts(particles, factors)


def _table_with_amounts(table, factors):
    """:func:`with_amounts` for a table."""
    count = len(table)
    labels = [label for label in table.labels if label in factors]
    used = [factors[label] for label in labels]
    particle, isotope, counts, held = table.signals("elements")
    position = np.full(len(table.labels), -1, dtype=np.int64)
    position[[table.labels.index(label) for label in labels]] = np.arange(len(labels))
    signal = np.flatnonzero(held & (counts > 0) & (position[isotope] >= 0))
    which = position[isotope[signal]]
    found = _amounts(counts[signal].astype(float), which, used)

    every = np.ones(count, dtype=bool)
    columns = {name: table.updated(name, signal, values, every)
               for name, values in found.items()}
    for name, values in (
            ("mass_fractions_used", [f.mass_fraction for f in used]),
            ("molar_masses", [f.atomic_mass for f in used]),
            ("densities_used", [f.densities for f in used])):
        columns[name] = table.updated(name, signal, Choices(values, which), every)

    of = particle[signal]
    totals = {name: np.bincount(of, weights=found[field], minlength=count)
              for name, field in _SUMS.items()}
    weighed = totals["total_element_mass_fg"] > 0
    for name, field in SHARE_FIELDS.items():
        column, _ = columns[field]
        shown = np.flatnonzero(held & column.held() & weighed[particle])
        total = totals["total_" + field][particle[shown]]
        share = np.divide(column.values[shown], total, out=np.zeros(len(shown)),
                          where=total > 0) * 100
        columns[name] = table.updated(name, shown, share, weighed, replaced=weighed)
    return table.with_fields(columns, totals)


def _put(particle, name, new):
    """Add values to one isotope field of a particle dictionary."""
    held = particle.get(name)
    if held:
        held.update(new)
    else:
        particle[name] = dict(new)


def _write(particles, factors):
    """:func:`with_amounts` for particle dictionaries, changed in place."""
    used = list(factors.values())
    position = {label: i for i, label in enumerate(factors)}
    names, which, counts, ends = [], [], [], []
    for particle in particles:
        for label, value in particle["elements"].items():
            if value > 0 and label in position:
                names.append(label)
                which.append(position[label])
                counts.append(value)
        ends.append(len(names))
    at = np.array(which, dtype=np.int64)
    found = _amounts(np.array(counts, dtype=float), at, used)
    count = len(particles)
    of = np.repeat(np.arange(count), np.diff([0, *ends]))
    totals = {name: np.bincount(of, weights=found[field], minlength=count)
              for name, field in _SUMS.items()}
    shares = {}
    for name, field in SHARE_FIELDS.items():
        total = totals["total_" + field][of]
        shares[name] = np.divide(found[field], total, out=np.zeros(len(of)),
                                 where=total > 0) * 100
    columns = [(name, values.tolist()) for name, values in found.items()]
    for name, values in (("mass_fractions_used", [f.mass_fraction for f in used]),
                         ("densities_used", [f.densities for f in used]),
                         ("molar_masses", [f.atomic_mass for f in used])):
        columns.append((name, [values[i] for i in which]))
    shares = [(name, values.tolist()) for name, values in shares.items()]
    sums = [values.tolist() for values in totals.values()]
    start = 0
    for particle, end, *mine in zip(particles, ends, *sums):
        labels = names[start:end]
        for name, values in columns:
            _put(particle, name, zip(labels, values[start:end]))
        particle[TOTALS] = dict(zip(_SUMS, mine))
        if mine[0] > 0:
            earlier = [label for label in particle["elements"]
                       if label in particle["element_mass_fg"]] \
                if len(particle["element_mass_fg"]) != end - start else ()
            for name, values in shares:
                field = SHARE_FIELDS[name]
                total = particle[TOTALS]["total_" + field]
                new = {label: particle[field][label] / total * 100 if total > 0 else 0
                       for label in earlier}
                new.update(zip(labels, values[start:end]))
                particle[name] = new
        start = end
