"""Replaces the isotopes of the particles in a table by the group they belong to.

This is what a Particle Classifier does to a table: every isotope field gets
one value under the name of the group, and the real isotopes stay available in
:attr:`ParticleTable.raw <core.model.ParticleTable.raw>`.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from core.model.columns import MISSING
from core.model.particles import GROUPED_FIELDS

REPRESENTATIVE_FIELDS = ("mass_fractions_used", "densities_used", "molar_masses")
"""Fields that cannot be added up: the value of the first isotope is kept."""

CALCULATED_FIELDS = (
    "particle_mass_fg", "particle_moles_fmol", "mass_fg", *REPRESENTATIVE_FIELDS)
"""Fields that depend on the compound chosen for each element."""


@dataclass(frozen=True)
class Group:
    """What happens to the particles of one group.

    Attributes:
        label (str | None): Name of the group; the particles keep their
            isotopes when None.
        isotopes (frozenset[str]): Isotopes that count toward the group.
        keep_calculated (bool): Whether :data:`CALCULATED_FIELDS` are kept.
    """

    label: str | None
    isotopes: frozenset = frozenset()
    keep_calculated: bool = True


def _group_value(name, value, group):
    """One particle's values of a field kept as Python objects, for its group."""
    if value is MISSING or group.label is None:
        return value
    if name in CALCULATED_FIELDS and not group.keep_calculated:
        return MISSING
    if not isinstance(value, dict):
        return value
    mine = [v for label, v in value.items() if label in group.isotopes]
    if not mine:
        return value
    return {group.label: mine[0] if name in REPRESENTATIVE_FIELDS else sum(mine)}


def grouped(table, groups, group_of):
    """The particles with their isotopes replaced by their group.

    A field without any of the group's isotopes stays as it is.

    Args:
        table (ParticleTable): The particles.
        groups (Sequence[Group]): The groups.
        group_of (np.ndarray): Position in *groups* of each particle's group.

    Returns:
        ParticleTable: A new table, with the real isotopes in its ``raw``.
    """
    count = len(table)
    raw = table.isotopes_only()
    labels = tuple(dict.fromkeys([*table.labels, *(g.label for g in groups if g.label)]))
    position = {label: i for i, label in enumerate(labels)}
    label_of = np.array([-1 if g.label is None else position[g.label] for g in groups],
                        dtype=np.int64)[group_of]
    dropped = np.array([g.label is not None and not g.keep_calculated for g in groups],
                       dtype=bool)[group_of]
    counts = np.array([[label in g.isotopes for label in table.labels] for g in groups],
                      dtype=bool).reshape(len(groups), len(table.labels))

    particle, isotope = table._particle, table._isotope
    mine = counts[group_of[particle], isotope] & (label_of[particle] >= 0)

    entry_of = np.full(count, -1, dtype=np.int64)
    same = np.flatnonzero(isotope == label_of[particle])
    entry_of[particle[same]] = same
    added = (label_of >= 0) & (entry_of < 0)
    before = np.concatenate(([0], np.cumsum(added)))
    old = np.arange(len(isotope)) + before[:-1][particle]
    start = table._start + before
    entry_of = np.where(entry_of >= 0, entry_of + before[:-1], start[1:] - 1)
    new_isotope = np.empty(start[-1], dtype=np.int32)
    new_isotope[old] = isotope
    new_isotope[entry_of[added]] = label_of[added]

    fields, field_rows = {}, {}
    used = np.zeros(start[-1], dtype=bool)
    for name, column in table._fields.items():
        present = np.ones(len(isotope), dtype=bool) if column.present is None \
            else column.present
        rows = table._field_rows[name]
        values = np.zeros(start[-1], dtype=column.values.dtype)
        shown = np.zeros(start[-1], dtype=bool)
        if name in GROUPED_FIELDS:
            hit = np.flatnonzero(mine & present)
            replaced = np.zeros(count, dtype=bool)
            replaced[particle[hit]] = True
            if name in CALCULATED_FIELDS:
                replaced &= ~dropped
                present = present & ~dropped[particle]
                rows = rows & ~dropped
            present = present & ~replaced[particle]
            at = entry_of[replaced]
            if name in REPRESENTATIVE_FIELDS:
                who, first = np.unique(particle[hit], return_index=True)
                total = np.zeros(count, dtype=column.values.dtype)
                total[who] = column.values[hit[first]]
            else:
                total = np.bincount(particle[hit], weights=column.values[hit],
                                    minlength=count).astype(column.values.dtype)
            values[old[present]] = column.values[present]
            shown[old[present]] = True
            values[at] = total[replaced]
            shown[at] = True
        else:
            values[old] = np.where(present, column.values, 0)
            shown[old] = present
        used |= shown
        fields[name], field_rows[name] = (values, shown), rows

    if not used.all():
        start = np.concatenate(([0], np.cumsum(used)))[start]
        new_isotope = new_isotope[used]
        fields = {name: (v[used], s[used]) for name, (v, s) in fields.items()}

    other = dict(table._other)
    for name in other.keys() & {*GROUPED_FIELDS}:
        column = np.empty(count, dtype=object)
        column[:] = [_group_value(name, value, groups[g])
                     for value, g in zip(other[name], group_of.tolist())]
        other[name] = column
    return table._changed(
        labels=labels, start=start, isotope=new_isotope,
        fields={name: table._fields[name].like(v, s) for name, (v, s) in fields.items()},
        field_rows=field_rows, other=other, raw=raw,
        raw_rows=np.ones(count, dtype=bool))
