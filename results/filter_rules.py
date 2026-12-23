"""Which particles pass a Particle Filter, worked out for all of them at once.

The rules are written once, on columns, so dictionaries and a
:class:`~core.model.ParticleTable` give the same answer.
"""
from __future__ import annotations

import numpy as np

from results.detected import Detected, detected
from results.particle_reader import isotope_values, particle_totals

NOT_MODES = {'NOT(AND)': 'AND', 'NOT(OR)': 'OR', 'NOT(EXACT)': 'EXACT'}
"""Composition modes that keep what the other mode would leave out."""


def detected_above(particles, unit, limits):
    """The signals of each particle that count as detected.

    A signal counts when it is above 0 and, for an isotope with a limit, when
    its value in the chosen unit reaches that limit.

    Args:
        particles (list[dict] | ParticleTable): The particles.
        unit (str): Quantity the limits are in, ``'elements'`` or
            ``'element_mass_fg'``.
        limits (dict[str, float]): Isotope to its lowest accepted value.

    Returns:
        Detected: The signals.
    """
    found = detected(particles, 'elements')
    limits = {label: v for label, v in limits.items() if v and label in found.labels}
    if not limits:
        return found
    amounts = None if unit == 'elements' else isotope_values(particles, unit, limits)
    keep = np.ones(len(found.value), dtype=bool)
    for label, limit in limits.items():
        mine = np.flatnonzero(found.isotope == found.labels.index(label))
        amount = found.value[mine] if amounts is None \
            else amounts.column(label)[found.particle[mine]]
        keep[mine] = amount >= limit
    return Detected(found.count, found.labels, found.particle[keep],
                    found.isotope[keep], found.value[keep])


def _composition(found, isotopes, labels, mode):
    """Which particles hold the chosen isotopes, in the way *mode* asks."""
    wanted = np.array([label in labels for label in found.labels], dtype=bool)
    hits = np.bincount(found.particle[wanted[found.isotope]], minlength=found.count) \
        if len(found.value) else np.zeros(found.count, dtype=np.int64)
    base = NOT_MODES.get(mode, mode)
    if base == 'AND':
        passes = hits == len(labels)
    elif base == 'OR':
        passes = hits > 0
    elif base == 'EXACT':
        passes = (hits == len(labels)) & (isotopes == len(labels))
    else:
        passes = np.ones(found.count, dtype=bool)
    return ~passes if mode in NOT_MODES else passes


def _in_range(values, field):
    """Which values are inside a range; both ends belong to it, NaN never does."""
    expr = field.get('expr', 'at_least')
    if expr == 'at_least':
        return values >= field.get('min')
    if expr == 'at_most':
        return values <= field.get('max')
    if expr == 'between':
        return (values >= field.get('min')) & (values <= field.get('max'))
    return ~np.isnan(values)


def passing(particles, labels, mode, count=None, unit='elements', limits=None,
            ranges=None):
    """Which particles pass every active rule.

    Args:
        particles (list[dict] | ParticleTable): The particles.
        labels (set[str]): Isotopes of the composition rule, empty when it is off.
        mode (str): ``'AND'``, ``'OR'``, ``'EXACT'``, or one of :data:`NOT_MODES`.
        count (dict | None): ``{'op': 'exact' | 'min' | 'max', 'value': int}``,
            the number of detected isotopes.
        unit (str): Quantity the limits are in.
        limits (dict[str, float] | None): Isotope to its lowest accepted value.
        ranges (dict | None): ``{'mass': field, 'counts': field}``, ranges for
            the total mass (fg) and the total counts of a particle. A particle
            whose mass is not known never passes a mass range.

    Returns:
        np.ndarray: One True or False per particle.
    """
    found = detected_above(particles, unit, limits or {})
    isotopes = np.bincount(found.particle, minlength=found.count)
    keep = np.ones(found.count, dtype=bool)
    if labels:
        keep &= _composition(found, isotopes, labels, mode)
    if count:
        value = count.get('value', 1)
        op = count.get('op', 'min')
        if op == 'exact':
            keep &= isotopes == value
        elif op == 'min':
            keep &= isotopes >= value
        elif op == 'max':
            keep &= isotopes <= value
    mass, counts = ((ranges or {}).get(key) or {} for key in ('mass', 'counts'))
    if mass.get('enabled'):
        keep &= _in_range(
            particle_totals(particles, 'total_particle_mass_fg', np.nan), mass)
    if counts.get('enabled'):
        keep &= _in_range(detected(particles, 'elements').per_particle(), counts)
    return keep
