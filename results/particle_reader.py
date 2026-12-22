"""The one place where figures read particles, however these are stored.

Particles come as a list of dictionaries or as a
:class:`~core.model.ParticleTable`. A figure that asks the functions here gets
the same answer for both, so the way particles are stored can change without
touching the figure.
"""
from __future__ import annotations

import numpy as np

from core.model import ParticleTable
from core.model.particles import TOTALS
from results.isotope_values import IsotopeValues
from tools.particle_classifier_relabel import RAW_KEY

_ABSENT = object()


def iter_compositions(particles, field, raw):
    """``{isotope: value}`` of each particle, one after the other.

    Args:
        particles (list[dict] | ParticleTable): The particles.
        field (str): Quantity.
        raw (bool): Read the real isotopes behind a classifier's groups.

    Returns:
        Iterator[dict]: One dictionary per particle.
    """
    if isinstance(particles, ParticleTable):
        particles = particles.to_dicts()
    if raw:
        from results.classifier_view import composition
        return (composition(p, field) for p in particles)
    return (p.get(field) or {} for p in particles)


def stored_by_column(particles, field, raw):
    """Whether *field* can be read straight from the columns of a table.

    Args:
        particles (list[dict] | ParticleTable): The particles.
        field (str): Quantity.
        raw (bool): Read the real isotopes behind a classifier's groups.

    Returns:
        bool: False when the particles have to be read one by one.
    """
    return (isinstance(particles, ParticleTable) and field in particles.fields
            and not (raw and particles.has(RAW_KEY)))


def isotope_values(particles, field, labels, raw=False):
    """Values of one quantity for some isotopes.

    Args:
        particles (list[dict] | ParticleTable): The particles.
        field (str): Quantity, such as ``'elements'`` or ``'element_mass_fg'``.
        labels (Iterable[str] | None): Isotopes to read, in the order wanted;
            every isotope found, in no particular order, when None.
        raw (bool): Read the real isotopes behind a Particle Classifier's groups.

    Returns:
        IsotopeValues: The values.
    """
    if stored_by_column(particles, field, raw):
        if labels is None:
            labels = particles.labels_with(field)
        return IsotopeValues.from_table(particles, field, labels)
    held = iter_compositions(particles, field, raw)
    if labels is None:
        held = list(held)
        labels = set().union(*held)
    return IsotopeValues(held, labels)


def isotope_labels(particles, field='elements', raw=False):
    """Every isotope that at least one particle has a value for.

    Args:
        particles (list[dict] | ParticleTable): The particles.
        field (str): Quantity to look at.
        raw (bool): Look at the real isotopes behind a classifier's groups.

    Returns:
        set[str]: Isotope labels.
    """
    if stored_by_column(particles, field, raw):
        return particles.labels_with(field)
    return set().union(*iter_compositions(particles, field, raw))


def labels_in_order(particles, field='elements', raw=False):
    """Every isotope that at least one particle has a value for, in the order first met.

    Args:
        particles (list[dict] | ParticleTable): The particles.
        field (str): Quantity to look at.
        raw (bool): Look at the real isotopes behind a classifier's groups.

    Returns:
        list[str]: Isotope labels.
    """
    if stored_by_column(particles, field, raw):
        isotope, first = np.unique(particles.values_in_order(field)[1], return_index=True)
        return [particles.labels[i] for i in isotope[np.argsort(first)].tolist()]
    return list(dict.fromkeys(
        label for d in iter_compositions(particles, field, raw) for label in d))


def particle_values(particles, name, default=None):
    """One value of every particle, such as its sample name or start time.

    Args:
        particles (list[dict] | ParticleTable): The particles.
        name (str): Particle key.
        default: Value for the particles without it.

    Returns:
        list: One value per particle.
    """
    if isinstance(particles, ParticleTable):
        return particles.values(name, default)
    return [p.get(name, default) for p in particles]


def take_particles(particles, rows):
    """Some of the particles, stored as they came.

    Args:
        particles (list[dict] | ParticleTable): The particles.
        rows (np.ndarray): Positions of the particles wanted, in order.

    Returns:
        list[dict] | ParticleTable: Those particles.
    """
    if isinstance(particles, ParticleTable):
        return particles.take(rows)
    return [particles[i] for i in rows.tolist()]


def join_particles(parts):
    """The particles of several groups as one, in order.

    Args:
        parts (Iterable[list[dict] | ParticleTable]): The groups.

    Returns:
        list[dict] | ParticleTable: A table when every group with particles
        is one, else a list.
    """
    parts = [p for p in parts if len(p)]
    if parts and all(isinstance(p, ParticleTable) for p in parts):
        return ParticleTable.joined(parts)
    out = []
    for p in parts:
        out.extend(p.to_dicts() if isinstance(p, ParticleTable) else p)
    return out


def with_values(particles, columns):
    """The same particles with some keys added or replaced; the originals do not change.

    Args:
        particles (list[dict] | ParticleTable): The particles.
        columns (dict[str, list]): Particle key to one value per particle.

    Returns:
        list[dict] | ParticleTable: The new particles, stored as they came.
    """
    if isinstance(particles, ParticleTable):
        return particles.with_values(columns)
    out = [dict(p) for p in particles]
    for name, values in columns.items():
        for p, value in zip(out, values):
            p[name] = value
    return out


def particle_totals(particles, name):
    """One of the sums kept with each particle, such as its total mass.

    Args:
        particles (list[dict] | ParticleTable): The particles.
        name (str): Name of the sum, such as ``'total_element_mass_fg'``.

    Returns:
        np.ndarray: One number per particle, 0 where it is not known.
    """
    if isinstance(particles, ParticleTable):
        return particles.total(name)
    return np.array([(p.get(TOTALS) or {}).get(name) or 0 for p in particles], dtype=float)


def sum_per_particle(particles, field):
    """The sum of all isotopes of each particle, whatever their sign.

    Args:
        particles (list[dict] | ParticleTable): The particles.
        field (str): Quantity, such as ``'elements'``.

    Returns:
        np.ndarray: One sum per particle.
    """
    if stored_by_column(particles, field, False):
        particle, _, value = particles.values_in_order(field)
        return np.bincount(particle, weights=value, minlength=len(particles))
    return np.array([sum(d.values()) for d in iter_compositions(particles, field, False)],
                    dtype=float)


def sample_names(particles, default=''):
    """The sample each particle is plotted under, and the one it was measured in.

    The two differ when replicates are summed or samples were renamed.

    Args:
        particles (list[dict] | ParticleTable): The particles.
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
        particles (list[dict] | ParticleTable): The particles.

    Returns:
        dict: Sample name -> its particles, in order and stored as they came.
    """
    return split_particles(particles, particle_values(particles, 'source_sample'))


def split_particles(particles, names):
    """The particles of each group.

    Args:
        particles (list[dict] | ParticleTable): The particles.
        names (list): Name of each particle's group.

    Returns:
        dict: Group name -> its particles, in order and stored as they came.
    """
    groups = {}
    if isinstance(particles, ParticleTable):
        for row, name in enumerate(names):
            groups.setdefault(name, []).append(row)
        return {name: particles.take(mine) for name, mine in groups.items()}
    for p, name in zip(particles, names):
        groups.setdefault(name, []).append(p)
    return groups
