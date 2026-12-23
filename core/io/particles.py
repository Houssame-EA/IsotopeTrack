"""How particles are written in a project file.

The form is the one of the first version-2 projects, made of plain values and
arrays only. Every version of the app that opens these projects can read it,
and a file never depends on how the classes of the app are written. In it, a
value of 0 and a missing value are the same.
"""
from __future__ import annotations

import io
import pickle

import numpy as np

from core.model.particles import ISOTOPE_FIELDS, TOTALS, ParticleTable

WHOLE_FIELDS = ('left_idx', 'right_idx', 'element_count')
"""Keys of :data:`SCALAR_FIELDS` that are whole numbers."""

SCALAR_FIELDS = (
    'start_time', 'end_time', 'left_idx', 'right_idx',
    'max_height', 'total_counts', 'SNR', 'threshold',
    'background', 'element_count',
)
"""Particle keys with one number, kept as one array each."""


def to_project(particles):
    """The particles of one sample, as a project keeps them.

    Args:
        particles (list[dict] | ParticleTable): The particles.

    Returns:
        dict: ``n``, ``element_labels``, ``scalars``, ``element_arrays`` and
        ``totals``, plus ``extras`` when some keys fit in none of these: one
        dictionary per particle. Keys starting with ``_`` are left out.
    """
    if not len(particles):
        return {'n': 0, 'element_labels': [], 'scalars': {}, 'element_arrays': {}}
    table = ParticleTable.of(particles)
    count = len(table)
    labels = sorted(table.labels_with('elements') if 'elements' in table.fields
                    else table.labels)
    column_of = {label: j for j, label in enumerate(labels)}
    column_of = np.array([column_of.get(label, -1) for label in table.labels] or [-1])

    scalars = {name: np.array(table.values(name, 0.0), dtype=float) for name in SCALAR_FIELDS}
    arrays = {}
    for name in ISOTOPE_FIELDS:
        if table.holds_numbers(name):
            particle, isotope, values = table.values_in_order(name)
            column = column_of[isotope]
            known = column >= 0
            if known.any():
                arrays[name] = np.zeros((count, len(labels)))
                arrays[name][particle[known], column[known]] = values[known]
    result = {
        'n': count,
        'element_labels': labels,
        'scalars': {name: values for name, values in scalars.items() if values.any()},
        'element_arrays': arrays,
        'totals': {name: table.total(name) for name in table.total_names},
    }
    rest = [name for name in table.keys
            if name not in SCALAR_FIELDS and name != TOTALS and not name.startswith('_')
            and not (name in ISOTOPE_FIELDS and table.holds_numbers(name))]
    if rest:
        result['extras'] = table.to_dicts(rest, share=True)
    return result


def from_project(saved):
    """Read what :func:`to_project` gives, from any version of the app.

    Args:
        saved (dict): The particles of one sample, as a project keeps them.

    Returns:
        ParticleTable: The particles.
    """
    count = saved.get('n', 0)
    if not count:
        return ParticleTable.from_dicts([])
    labels = saved.get('element_labels', [])
    arrays = {name: np.asarray(values, dtype=float)
              for name, values in saved.get('element_arrays', {}).items()}
    table = ParticleTable.from_arrays(
        labels, {'elements': np.zeros((count, len(labels))), **arrays},
        {name: np.array(values, dtype=np.int64 if name in WHOLE_FIELDS else float)
         for name, values in saved.get('scalars', {}).items()},
        {name: np.array(values, dtype=float) for name, values in saved.get('totals', {}).items()})
    extras = saved.get('extras')
    if not extras or not any(extras):
        return table
    added = ParticleTable.from_dicts(extras)
    if set(added.keys).isdisjoint(table.keys):
        return table.with_keys_of(added)
    return ParticleTable.from_dicts(
        {**particle, **extra} for particle, extra in zip(table.to_dicts(), extras))


class _ProjectPickler(pickle.Pickler):
    """Writes every table as a list of particle dictionaries."""

    def reducer_override(self, obj):
        """How to write an object that is not a plain value; see :mod:`pickle`."""
        if isinstance(obj, ParticleTable):
            return list, (), None, iter(obj.to_dicts(share=True))
        return NotImplemented


def pickled(value):
    """A value of a project as bytes that every version of the app can read.

    Args:
        value: What to write. The tables of particles inside it are written as
            lists of dictionaries.

    Returns:
        bytes: The value, for :func:`pickle.loads`.
    """
    out = io.BytesIO()
    _ProjectPickler(out, protocol=pickle.HIGHEST_PROTOCOL).dump(value)
    return out.getvalue()
