"""The one place where figures read particles, however these are stored.

Particles come as a list of dictionaries or as a
:class:`~core.model.ParticleTable`. A figure that asks the functions here gets
the same answer for both, so the way particles are stored can change without
touching the figure.
"""
from __future__ import annotations

import numpy as np

from core.model import RAW_KEY, ParticleTable
from core.model.particles import TOTALS
from results.isotope_values import IsotopeValues

_ABSENT = object()

QUANTITIES = ('elements', 'element_mass_fg', 'particle_mass_fg',
              'element_moles_fmol', 'particle_moles_fmol',
              'element_diameter_nm', 'particle_diameter_nm')
"""Particle keys with a value per isotope that follow a choice of isotopes."""


def iter_compositions(particles, field, raw):
    """``{isotope: value}`` of each particle, one after the other.

    Args:
        particles (list[dict] | ParticleTable): The particles.
        field (str): Quantity.
        raw (bool): Read the real isotopes behind a classifier's groups.

    Returns:
        Iterator[dict]: One dictionary per particle.
    """
    particles = as_dicts(particles, *((field, RAW_KEY) if raw else (field,)))
    if raw:
        from results.classifier_view import composition
        return (composition(p, field) for p in particles)
    return (p.get(field) or {} for p in particles)


def table_with(particles, field, raw=False):
    """The table that holds *field* in a column, when there is one.

    Args:
        particles (list[dict] | ParticleTable): The particles.
        field (str): Quantity.
        raw (bool): Read the real isotopes behind a classifier's groups.

    Returns:
        ParticleTable | None: A table with the same particles in the same
        order, or None when they have to be read one by one.
    """
    if not isinstance(particles, ParticleTable):
        return None
    if raw and particles.has(RAW_KEY):
        particles = particles.raw
    return particles if particles is not None and field in particles.fields else None


def as_dicts(particles, *keys):
    """The particles as dictionaries, for code that looks at them one by one.

    Args:
        particles (list[dict] | ParticleTable): The particles.
        *keys (str): The only particle keys needed, so a table does not have
            to give the others; all of them when left out.

    Returns:
        list[dict]: The particles; a list comes back as it is.
    """
    if isinstance(particles, ParticleTable):
        return particles.to_dicts(keys or None)
    return particles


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
    table = table_with(particles, field, raw)
    if table is not None:
        return IsotopeValues.from_table(
            table, field, table.labels_with(field) if labels is None else labels)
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
    table = table_with(particles, field, raw)
    if table is not None:
        return table.labels_with(field)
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
    table = table_with(particles, field, raw)
    if table is not None:
        isotope, first = np.unique(table.values_in_order(field)[1], return_index=True)
        return [table.labels[i] for i in isotope[np.argsort(first)].tolist()]
    return list(dict.fromkeys(
        label for d in iter_compositions(particles, field, raw) for label in d))


def isotope_sets(particles, field='elements'):
    """Every different set of isotopes, and which one each particle has.

    An isotope counts as soon as the particle has a value for it, whatever
    that value is.

    Args:
        particles (list[dict] | ParticleTable): The particles.
        field (str): Quantity to look at.

    Returns:
        tuple[list[tuple[str]], np.ndarray]: The sets, each in the order of
        its first particle, and the position in that list for each particle.
    """
    table = table_with(particles, field)
    if table is None:
        position = {}
        first = []
        which = np.empty(len(particles), dtype=np.int64)
        for i, values in enumerate(iter_compositions(particles, field, False)):
            key = frozenset(values)
            if key not in position:
                position[key] = len(first)
                first.append(tuple(values))
            which[i] = position[key]
        return first, which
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


def _chosen(values, labels, above_zero):
    """One particle's values of some isotopes, optionally only those above 0."""
    if above_zero:
        return {k: v for k, v in values.items() if v > 0 and k in labels}
    return {k: v for k, v in values.items() if k in labels}


def keep_isotopes(particles, labels, above_zero=False):
    """The particles holding some isotopes, without the values of their other isotopes.

    Args:
        particles (list[dict] | ParticleTable): The particles.
        labels (Iterable[str]): Isotopes to keep.
        above_zero (bool): Also leave out values of 0 or less and NaN.

    Returns:
        list[dict] | ParticleTable: New particles, stored as they came. Those
        left without elements are dropped; the originals do not change.
    """
    table = isinstance(particles, ParticleTable)
    if table and not particles.irregular.intersection(QUANTITIES):
        return particles.only_isotopes(labels, QUANTITIES, above_zero)
    labels = set(labels)
    out = []
    for p in particles.to_dicts() if table else particles:
        elements = _chosen(p.get('elements') or {}, labels, above_zero)
        if not elements:
            continue
        kept = dict(p)
        kept['elements'] = elements
        for name in QUANTITIES[1:]:
            values = p.get(name)
            if isinstance(values, dict):
                kept[name] = _chosen(values, labels, above_zero)
        out.append(kept)
    return ParticleTable.from_dicts(out) if table else out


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


def regrouped(particles, names):
    """The same particles shown under other sample names; the originals do not change.

    The name a particle had before is kept in ``original_sample``, unless an
    earlier one is already there.

    Args:
        particles (list[dict] | ParticleTable): The particles.
        names (Sequence[str]): New sample name of each particle.

    Returns:
        list[dict] | ParticleTable: The particles, stored as they came. In a
        list, only the particles that get another name are copied.
    """
    if isinstance(particles, ParticleTable):
        return particles.regrouped(names)
    out = []
    for p, name in zip(particles, names, strict=True):
        old = p.get('source_sample')
        if old != name:
            p = p.copy()
            if old:
                p.setdefault('original_sample', old)
            p['source_sample'] = name
        out.append(p)
    return out


def particle_totals(particles, name, default=0.0):
    """One of the sums kept with each particle, such as its total mass.

    Args:
        particles (list[dict] | ParticleTable): The particles.
        name (str): Name of the sum, such as ``'total_element_mass_fg'``.
        default (float): Value of the particles where it is not known.

    Returns:
        np.ndarray: One number per particle.
    """
    if isinstance(particles, ParticleTable):
        return particles.total(name, default)
    held = [(p.get(TOTALS) or {}).get(name) for p in particles]
    return np.array([default if v is None else v for v in held], dtype=float)


def sum_per_particle(particles, field):
    """The sum of all isotopes of each particle, whatever their sign.

    Args:
        particles (list[dict] | ParticleTable): The particles.
        field (str): Quantity, such as ``'elements'``.

    Returns:
        np.ndarray: One sum per particle.
    """
    table = table_with(particles, field)
    if table is not None:
        particle, _, value = table.values_in_order(field)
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
