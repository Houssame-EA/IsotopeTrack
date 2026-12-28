"""The one place where figures read particles.

The app keeps particles in a :class:`~core.model.ParticleTable`. Every
function here also takes a list of particle dictionaries, which is turned into
a table first.
"""
from __future__ import annotations

import numpy as np

from core.model import ParticleTable
from results.isotope_values import IsotopeValues

_ABSENT = object()

QUANTITIES = ('elements', 'element_mass_fg', 'particle_mass_fg',
              'element_moles_fmol', 'particle_moles_fmol',
              'element_diameter_nm', 'particle_diameter_nm')
"""Particle keys with a value per isotope that follow a choice of isotopes."""


def table_of(particles, raw=False):
    """The particles as a table.

    Args:
        particles (ParticleTable): The particles.
        raw (bool): Give the real isotopes behind a Particle Classifier's groups.

    Returns:
        ParticleTable: A table with the same particles in the same order.
    """
    table = ParticleTable.of(particles)
    return table.raw if raw and table.raw is not None else table


def as_dicts(particles, *keys):
    """The particles as dictionaries, for code that looks at them one by one.

    Args:
        particles (ParticleTable): The particles.
        *keys (str): The only particle keys needed; all of them when left out.

    Returns:
        list[dict]: The particles.
    """
    return table_of(particles).to_dicts(keys or None)


def isotope_values(particles, field, labels, raw=False):
    """Values of one quantity for some isotopes.

    Args:
        particles (ParticleTable): The particles.
        field (str): Quantity, such as ``'elements'`` or ``'element_mass_fg'``.
        labels (Iterable[str] | None): Isotopes to read, in the order wanted;
            every isotope found, in no particular order, when None.
        raw (bool): Read the real isotopes behind a Particle Classifier's groups.

    Returns:
        IsotopeValues: The values.
    """
    table = table_of(particles, raw)
    return IsotopeValues(table, field, table.labels_with(field) if labels is None else labels)


def isotope_labels(particles, field='elements', raw=False):
    """Every isotope that at least one particle has a value for.

    Args:
        particles (ParticleTable): The particles.
        field (str): Quantity to look at.
        raw (bool): Look at the real isotopes behind a classifier's groups.

    Returns:
        set[str]: Isotope labels.
    """
    return table_of(particles, raw).labels_with(field)


def labels_in_order(particles, field='elements', raw=False):
    """Every isotope that at least one particle has a value for, in the order first met.

    Args:
        particles (ParticleTable): The particles.
        field (str): Quantity to look at.
        raw (bool): Look at the real isotopes behind a classifier's groups.

    Returns:
        list[str]: Isotope labels.
    """
    table = table_of(particles, raw)
    isotope, first = np.unique(table.values_in_order(field)[1], return_index=True)
    return [table.labels[i] for i in isotope[np.argsort(first)].tolist()]


def isotope_sets(particles, field='elements'):
    """Every different set of isotopes, and which one each particle has.

    An isotope counts as soon as the particle has a value for it, whatever
    that value is.

    Args:
        particles (ParticleTable): The particles.
        field (str): Quantity to look at.

    Returns:
        tuple[list[tuple[str]], np.ndarray]: The sets, each in the order of
        its first particle, and the position in that list for each particle.
    """
    table = table_of(particles)
    if not len(table):
        return [], np.zeros(0, dtype=np.int64)
    particle, isotope, _ = table.values_in_order(field)
    present = np.zeros((len(table), max(len(table.labels), 1)), dtype=bool)
    present[particle, isotope] = True
    packed = np.ascontiguousarray(np.packbits(present, axis=1))
    _, first, which = np.unique(packed.view(f'V{packed.shape[1]}').ravel(),
                                return_index=True, return_inverse=True)
    begin = np.searchsorted(particle, first)
    end = np.searchsorted(particle, first, side='right')
    return ([tuple(table.labels[i] for i in isotope[a:b].tolist())
             for a, b in zip(begin.tolist(), end.tolist())], which)


def particle_values(particles, name, default=None):
    """One value of every particle, such as its sample name or start time.

    Args:
        particles (ParticleTable): The particles.
        name (str): Particle key.
        default: Value for the particles without it.

    Returns:
        list: One value per particle.
    """
    return table_of(particles).values(name, default)


def take_particles(particles, rows):
    """Some of the particles.

    Args:
        particles (ParticleTable): The particles.
        rows (np.ndarray): Positions of the particles wanted, in order.

    Returns:
        ParticleTable: Those particles.
    """
    return table_of(particles).take(rows)


def keep_isotopes(particles, labels, above_zero=False):
    """The particles holding some isotopes, without the values of their other isotopes.

    Args:
        particles (ParticleTable): The particles.
        labels (Iterable[str]): Isotopes to keep.
        above_zero (bool): Also leave out values of 0 or less and NaN.

    Returns:
        ParticleTable: The particles; those left without elements are dropped.
    """
    return table_of(particles).only_isotopes(labels, QUANTITIES, above_zero)


def join_particles(parts):
    """The particles of several groups as one table, in order.

    Args:
        parts (Iterable[ParticleTable]): The groups.

    Returns:
        ParticleTable: All their particles.
    """
    return ParticleTable.joined([table_of(p) for p in parts if len(p)])


def with_values(particles, columns):
    """The same particles with some keys added or replaced.

    Args:
        particles (ParticleTable): The particles.
        columns (dict[str, list]): Particle key to one value per particle.

    Returns:
        ParticleTable: The new particles.
    """
    return table_of(particles).with_values(columns)


def regrouped(particles, names):
    """The same particles shown under other sample names.

    The name a particle had before is kept in ``original_sample``, unless an
    earlier one is already there.

    Args:
        particles (ParticleTable): The particles.
        names (Sequence[str]): New sample name of each particle.

    Returns:
        ParticleTable: The particles.
    """
    return table_of(particles).regrouped(names)


def particle_totals(particles, name, default=0.0):
    """One of the sums kept with each particle, such as its total mass.

    Args:
        particles (ParticleTable): The particles.
        name (str): Name of the sum, such as ``'total_element_mass_fg'``.
        default (float): Value of the particles where it is not known.

    Returns:
        np.ndarray: One number per particle.
    """
    return table_of(particles).total(name, default)


def sum_per_particle(particles, field):
    """The sum of all isotopes of each particle, whatever their sign.

    Args:
        particles (ParticleTable): The particles.
        field (str): Quantity, such as ``'elements'``.

    Returns:
        np.ndarray: One sum per particle.
    """
    particle, _, value = table_of(particles).values_in_order(field)
    return np.bincount(particle, weights=value, minlength=len(particles))


def sample_names(particles, default=''):
    """The sample each particle is plotted under, and the one it was measured in.

    The two differ when replicates are summed or samples were renamed.

    Args:
        particles (ParticleTable): The particles.
        default (str): Name for the particles that do not say.

    Returns:
        tuple[list, list]: Plotted names and measured names, one per particle.
    """
    plotted = particle_values(particles, 'source_sample', default)
    measured = particle_values(particles, 'original_sample', _ABSENT)
    return plotted, [p if m is _ABSENT else m for p, m in zip(plotted, measured)]


def split_by_sample(particles):
    """The particles of each plotted sample.

    Args:
        particles (ParticleTable): The particles.

    Returns:
        dict[str, ParticleTable]: Sample name -> its particles, in order.
    """
    return split_particles(particles, particle_values(particles, 'source_sample'))


def split_particles(particles, names):
    """The particles of each group.

    Args:
        particles (ParticleTable): The particles.
        names (list): Name of each particle's group.

    Returns:
        dict[str, ParticleTable]: Group name -> its particles, in order.
    """
    table = table_of(particles)
    groups = {}
    for row, name in enumerate(names):
        groups.setdefault(name, []).append(row)
    return {name: table.take(mine) for name, mine in groups.items()}
