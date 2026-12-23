"""One table for all particles of a sample, instead of one dictionary each.

A particle usually holds a few isotopes out of the many that were measured, so
the table keeps one *entry* per isotope found in a particle::

    particle   isotope   elements   element_mass_fg
        0       56Fe        120          0.8
        0       48Ti         35          0.2
        1       56Fe         90          0.6

Values that belong to the whole particle (start time, end time, ...) are kept
once per particle.

A :class:`ParticleTable` never changes after it is built: its arrays are
read-only, so several figures can share one table safely. Picking particles
with :meth:`ParticleTable.take` gives a new, smaller table.

Code that still expects dictionaries can ask for them with
:meth:`ParticleTable.to_dicts`, which gives back the particles the table was
built from.
"""
from __future__ import annotations

import numbers

import numpy as np

ISOTOPE_FIELDS = (
    "elements", "element_mass_fg", "element_moles_fmol",
    "particle_mass_fg", "particle_moles_fmol",
    "element_diameter_nm", "particle_diameter_nm",
    "mass_fractions_used", "densities_used", "molar_masses",
    "mass_fg", "mass_percentages", "mole_percentages",
)
"""Particle keys that hold one number per isotope."""

TOTALS = "totals"
"""Particle key that holds the particle's sums, one number per name."""

RAW_KEY = "_classifier_raw"
"""Particle key a Particle Classifier uses to keep the isotopes behind a group."""

GROUPED_FIELDS = (
    "elements", "element_mass_fg", "element_moles_fmol",
    "mass_percentages", "mole_percentages",
    "particle_mass_fg", "particle_moles_fmol", "mass_fg",
    "mass_fractions_used", "densities_used", "molar_masses",
)
"""Isotope fields a Particle Classifier replaces by one value for the group."""


_revision = 0


def particles_revision():
    """How many times particle values were changed in place, in any window.

    Detection replaces a sample's particle list, which is easy to notice.
    Mass, mole and diameter values are written into the existing particles
    instead, so whoever keeps something worked out from particles compares
    this number to know whether it is still up to date.

    Returns:
        int: A number that grows with every change.
    """
    return _revision


def note_particles_changed():
    """Record that values of existing particles were changed in place."""
    global _revision
    _revision += 1


class _Missing:
    """Marker for a value the particle does not have."""

    def __repr__(self):
        return "MISSING"

    def __reduce__(self):
        return "_MISSING"


_MISSING = _Missing()
MISSING = _MISSING
"""Stands for "this particle does not have the key" in values given to a table."""


def _is_number(value):
    """Whether *value* is a plain number; True and False are not."""
    return isinstance(value, numbers.Real) and not isinstance(value, (bool, np.bool_))


def _read_only(array):
    """Lock an array against changes and return it."""
    array.setflags(write=False)
    return array


class Choices:
    """Values taken from a short list, such as the densities of each isotope.

    Each different value is kept once, and each row only says which one it has.

    Attributes:
        values (list): The different values.
        which (np.ndarray): Position in *values* of each row's value.
    """

    def __init__(self, values, which):
        self.values = values
        self.which = which

    @staticmethod
    def _key(value):
        """Something that is equal only for values that are the same."""
        if isinstance(value, dict):
            return tuple((k, type(v), v) for k, v in value.items())
        return type(value), value

    @classmethod
    def of(cls, items):
        """The items as choices, with ``_MISSING`` where there is none.

        Returns:
            Choices | None: None when the items cannot be compared, or when
            nearly all of them differ.
        """
        position, values = {}, []
        which = np.zeros(len(items), dtype=np.int32)
        last, at = _MISSING, 0
        try:
            for i, item in enumerate(items):
                if item is _MISSING:
                    continue
                if item is not last:
                    last, key = item, cls._key(item)
                    at = position.setdefault(key, len(values))
                    if at == len(values):
                        values.append(item)
                which[i] = at
        except TypeError:
            return None
        return cls(values, which) if len(values) <= max(256, len(items) // 4) else None


class _Column:
    """Values that some rows may not have.

    Attributes:
        values (np.ndarray): One value per row; rows without one hold 0.
        present (np.ndarray | None): Which rows have a value, or None when
            all of them do.
        choices (tuple | None): When set, *values* are positions in it.
    """

    __slots__ = ("values", "present", "choices")

    def __init__(self, values, present, choices=None):
        self.values = _read_only(values)
        self.present = None if present is None or present.all() else _read_only(present)
        self.choices = choices

    def held(self):
        """Which rows have a value, one True or False each."""
        return np.ones(len(self.values), dtype=bool) if self.present is None else self.present

    def numbers(self):
        """The values, for a column that holds numbers."""
        if self.choices is not None:
            raise TypeError("this field does not hold numbers")
        return self.values

    @classmethod
    def from_list(cls, items):
        """Build a column from numbers, with ``_MISSING`` where there is none.

        Whole numbers stay whole numbers when every value is one.
        """
        present = np.fromiter((v is not _MISSING for v in items), bool, len(items))
        whole = all(v is _MISSING or isinstance(v, numbers.Integral) for v in items)
        values = np.array([0 if v is _MISSING else v for v in items],
                          dtype=np.int64 if whole else np.float64)
        return cls(values, present)

    @classmethod
    def of_choices(cls, items):
        """Build a column from objects that repeat, or None when they do not."""
        found = Choices.of(items)
        if found is None:
            return None
        present = np.fromiter((v is not _MISSING for v in items), bool, len(items))
        return cls(found.which, present, tuple(found.values))

    @classmethod
    def joined(cls, parts):
        """One column from several, each given with its length and None where it is missing."""
        if any(c is not None and c.choices is not None for c, _ in parts):
            return cls._joined_choices(parts)
        present = np.concatenate([
            np.zeros(n, dtype=bool) if c is None else
            np.ones(n, dtype=bool) if c.present is None else c.present for c, n in parts])
        values = np.concatenate([np.zeros(n, dtype=np.int64) if c is None else c.values
                                 for c, n in parts])
        return cls(values, present)

    @classmethod
    def _joined_choices(cls, parts):
        """:meth:`joined` when a part has choices; each value stays there once."""
        position, choices, which, present = {}, [], [], []
        for column, n in parts:
            present.append(np.zeros(n, dtype=bool) if column is None else column.held())
            if column is None or not n:
                which.append(np.zeros(n, dtype=np.int32))
                continue
            if column.choices is None:
                own, at = np.unique(column.values, return_inverse=True)
                own = own.tolist()
            else:
                own, at = column.choices, column.values
            new = []
            for value in own:
                at_new = position.setdefault(Choices._key(value), len(choices))
                if at_new == len(choices):
                    choices.append(value)
                new.append(at_new)
            which.append(np.array(new or [0], dtype=np.int32)[at])
        return cls(np.concatenate(which), np.concatenate(present), tuple(choices))

    def like(self, values, present):
        """A column of the same kind with other values."""
        return _Column(values, present, self.choices)

    def take(self, rows):
        """The column with only *rows*, in that order."""
        present = None if self.present is None else self.present[rows]
        return self.like(self.values[rows], present)

    def items(self):
        """The values as Python numbers, ``_MISSING`` where there is none."""
        values = self.values.tolist()
        if self.choices is not None:
            values = [self.choices[v] if self.choices else None for v in values]
            values = [dict(v) if isinstance(v, dict) else v for v in values]
        if self.present is None:
            return values
        return [v if p else _MISSING for v, p in zip(values, self.present.tolist())]

    def nbytes(self):
        """Memory used by the column, in bytes."""
        return self.values.nbytes + (0 if self.present is None else self.present.nbytes)


class ParticleTable:
    """All particles of a sample, stored by column.

    Build one with :meth:`from_dicts`.

    Attributes:
        labels (tuple[str]): Isotope labels, in the order they were first seen.
        raw (ParticleTable | None): The isotope fields of the same particles
            before a Particle Classifier grouped them.
    """

    def __init__(self, count, labels, start, isotope, fields, field_rows,
                 scalars, totals, total_rows, other, raw=None, raw_rows=None):
        """Store the columns; use :meth:`from_dicts` instead of calling this.

        Args:
            count (int): Number of particles.
            labels (tuple[str]): Isotope labels.
            start (np.ndarray): ``start[i]:start[i + 1]`` are the entries of
                particle ``i``.
            isotope (np.ndarray): Position in ``labels`` of each entry.
            fields (dict[str, _Column]): Value of each entry, per isotope field.
            field_rows (dict[str, np.ndarray]): Which particles have the field.
            scalars (dict[str, _Column]): Values kept once per particle.
            totals (dict[str, _Column]): The particle's sums, by name.
            total_rows (np.ndarray | None): Which particles have sums.
            other (dict[str, np.ndarray]): Anything else, as Python objects.
            raw (ParticleTable | None): See :attr:`raw`.
            raw_rows (np.ndarray | None): Which particles went through a
                classifier. The others have the same values in *raw*.
        """
        self._count = count
        self.labels = tuple(labels)
        self._position = {label: i for i, label in enumerate(self.labels)}
        self._start = _read_only(start)
        self._isotope = _read_only(isotope)
        self._particle = _read_only(
            np.repeat(np.arange(count, dtype=np.int32), np.diff(start)))
        self._fields = fields
        self._field_rows = {k: _read_only(v) for k, v in field_rows.items()}
        self._scalars = scalars
        self._totals = totals
        self._total_rows = None if total_rows is None else _read_only(total_rows)
        self._other = {k: _read_only(v) for k, v in other.items()}
        self.raw = raw
        self._raw_rows = None if raw_rows is None else _read_only(raw_rows)

    def _changed(self, **parts):
        """The same table with some of its parts replaced."""
        mine = {"count": self._count, "labels": self.labels, "start": self._start,
                "isotope": self._isotope, "fields": self._fields,
                "field_rows": self._field_rows, "scalars": self._scalars,
                "totals": self._totals, "total_rows": self._total_rows,
                "other": self._other, "raw": self.raw, "raw_rows": self._raw_rows}
        return ParticleTable(**{**mine, **parts})

    def isotopes_only(self):
        """The isotope fields of the particles, without their other values.

        Returns:
            ParticleTable: A table sharing the arrays of this one.
        """
        return self._changed(
            scalars={}, totals={}, total_rows=None, raw=None, raw_rows=None,
            other={k: v for k, v in self._other.items() if k in ISOTOPE_FIELDS})

    @staticmethod
    def _isotopes_behind(particles):
        """The table of the isotopes behind the groups of classified particles.

        Returns:
            tuple: The table and which particles are classified, or None twice
            when no particle is, or when what they keep is not complete.
        """
        rows = np.fromiter((RAW_KEY in p for p in particles), bool, len(particles))
        if not rows.any():
            return None, None
        held = []
        for p in particles:
            kept = p.get(RAW_KEY, {})
            if not isinstance(kept, dict) or not kept.keys() <= set(GROUPED_FIELDS):
                return None, None
            if RAW_KEY in p and any(k in p and k not in kept for k in GROUPED_FIELDS):
                return None, None
            held.append({**{k: p[k] for k in ISOTOPE_FIELDS if k in p}, **kept})
        return ParticleTable.from_dicts(held), rows

    @classmethod
    def from_dicts(cls, particles):
        """Build a table from particle dictionaries.

        The isotopes of a particle stay in the order of its ``elements``.

        Args:
            particles (Iterable[dict]): The particles, as detection makes them.

        Returns:
            ParticleTable: The table, in the same order.
        """
        particles = list(particles)
        count = len(particles)
        keys = dict.fromkeys(k for p in particles for k in p)
        raw, raw_rows = cls._isotopes_behind(particles) if RAW_KEY in keys else (None, None)
        if raw is not None:
            del keys[RAW_KEY]

        def by_label(key):
            return all(isinstance(p[key], dict) for p in particles if key in p)

        def by_number(key):
            return by_label(key) and all(all(map(_is_number, p[key].values()))
                                         for p in particles if key in p)

        numeric = {k for k in keys if k in ISOTOPE_FIELDS and by_number(k)}
        repeated = {k for k in keys if k in ISOTOPE_FIELDS and k not in numeric and by_label(k)
                    and Choices.of([v for p in particles for v in p.get(k, {}).values()])}
        field_names = sorted((k for k in keys if k in numeric or k in repeated),
                             key=lambda k: k != "elements")
        has_totals = TOTALS in keys and by_number(TOTALS)
        rest = [k for k in keys if k not in field_names and not (k == TOTALS and has_totals)]
        scalar_names = [k for k in rest
                        if all(_is_number(p[k]) for p in particles if k in p)]

        position = {}
        start = np.zeros(count + 1, dtype=np.int64)
        isotope = []
        values = {name: [] for name in field_names}
        for i, p in enumerate(particles):
            dicts = [p.get(name) or {} for name in field_names]
            found = dict.fromkeys(label for d in dicts for label in d)
            for label in found:
                isotope.append(position.setdefault(label, len(position)))
            for name, d in zip(field_names, dicts):
                values[name].extend(d.get(label, _MISSING) for label in found)
            start[i + 1] = len(isotope)

        def objects(key):
            column = np.empty(count, dtype=object)
            for i, p in enumerate(particles):
                column[i] = p.get(key, _MISSING)
            return column

        def has(key):
            return np.fromiter((key in p for p in particles), bool, count)

        total_names = dict.fromkeys(
            n for p in particles for n in p.get(TOTALS, ())) if has_totals else ()
        return cls(
            count, tuple(position), start, np.array(isotope, dtype=np.int32),
            {name: _Column.of_choices(v) if name in repeated else _Column.from_list(v)
             for name, v in values.items()},
            {name: has(name) for name in field_names},
            {k: _Column.from_list([p.get(k, _MISSING) for p in particles])
             for k in scalar_names},
            {n: _Column.from_list([p.get(TOTALS, {}).get(n, _MISSING) for p in particles])
             for n in total_names},
            has(TOTALS) if has_totals else None,
            {k: objects(k) for k in rest if k not in scalar_names}, raw, raw_rows)

    def __len__(self):
        return self._count

    def __repr__(self):
        return (f"ParticleTable({self._count} particles, {len(self.labels)} isotopes, "
                f"{len(self._isotope)} entries)")

    @property
    def fields(self):
        """Names of the isotope fields the particles have.

        Returns:
            tuple[str]: Such as ``("elements", "element_mass_fg")``.
        """
        return tuple(self._fields)

    @property
    def irregular(self):
        """Particle keys kept as Python objects, because they are not plain numbers."""
        return frozenset(self._other) | (frozenset() if self.raw is None else self.raw.irregular)

    def has(self, name):
        """Whether any particle has a key, whatever it holds.

        Args:
            name (str): Particle key.

        Returns:
            bool: True when at least one particle has it.
        """
        return (name in self._fields or name in self._scalars or name in self._other
                or (name == TOTALS and self._total_rows is not None)
                or (name == RAW_KEY and self.raw is not None))

    def values(self, name, default=None):
        """What each particle holds under a key that is not an isotope field.

        Args:
            name (str): Particle key, such as ``"source_sample"``.
            default: Value of the particles that do not have it.

        Returns:
            list: One value per particle.
        """
        if name in self._scalars:
            items = self._scalars[name].items()
        elif name in self._other:
            items = self._other[name].tolist()
        else:
            return [default] * self._count
        return [default if v is _MISSING else v for v in items]

    def scalar(self, name, default=0.0):
        """One value per particle, such as its start time.

        Args:
            name (str): Particle key.
            default (float): Value of the particles that do not have it.

        Returns:
            np.ndarray: One number per particle.
        """
        column = self._scalars.get(name)
        if column is None:
            return np.full(self._count, default, dtype=float)
        if column.present is None:
            return column.values
        return np.where(column.present, column.values, default)

    def total(self, name, default=0.0):
        """One of the sums kept with each particle.

        Args:
            name (str): Name of the sum, such as ``"total_element_mass_fg"``.
            default (float): Value of the particles where it is not known.

        Returns:
            np.ndarray: One number per particle.
        """
        if TOTALS in self._other:
            held = [t.get(name) if isinstance(t, dict) else None
                    for t in self._other[TOTALS]]
            return np.array([default if v is None else v for v in held], dtype=float)
        column = self._totals.get(name)
        if column is None:
            return np.full(self._count, default, dtype=float)
        if column.present is None:
            return column.values.astype(float)
        return np.where(column.present, column.values, default).astype(float)

    def matrix(self, field, labels=None):
        """Values of one field as a particles × isotopes array.

        Args:
            field (str): Isotope field, such as ``"elements"``.
            labels (Iterable[str] | None): Isotopes to return, in this order;
                all of them when None.

        Returns:
            np.ndarray: One row per particle, 0 where the isotope is absent.
        """
        labels = self.labels if labels is None else list(labels)
        out = np.zeros((self._count, len(labels)))
        column = self._fields.get(field)
        if column is None:
            return out
        for j, label in enumerate(labels):
            position = self._position.get(label)
            if position is not None:
                mine = self._isotope == position
                out[self._particle[mine], j] = column.numbers()[mine]
        return out

    def entries(self, field, labels):
        """Values of one field, only from the particles that have them.

        Args:
            field (str): One of :attr:`fields`.
            labels (Iterable[str]): Isotope labels.

        Returns:
            dict[str, tuple]: Label -> positions of the particles, in order,
            and their values.
        """
        column = self._fields[field]
        held = np.arange(len(self._isotope)) if column.present is None \
            else np.flatnonzero(column.present)
        held = held[np.argsort(self._isotope[held], kind="stable")]
        bounds = np.searchsorted(self._isotope[held], np.arange(len(self.labels) + 1))
        found = {}
        for label in labels:
            position = self._position.get(label)
            mine = held[:0] if position is None else \
                held[bounds[position]:bounds[position + 1]]
            found[label] = (self._particle[mine].astype(np.int64),
                            column.numbers()[mine].astype(float))
        return found

    def values_in_order(self, field):
        """Every value of one field, particle after particle.

        Args:
            field (str): One of :attr:`fields`.

        Returns:
            tuple: Position of the particle, position in :attr:`labels` and
            value of each entry, as arrays.
        """
        column = self._fields[field]
        held = slice(None) if column.present is None else column.present
        return (self._particle[held].astype(np.int64), self._isotope[held].astype(np.int64),
                column.numbers()[held].astype(float))

    def signals(self, field):
        """Every entry of the table, with its value of one field.

        Args:
            field (str): One of :attr:`fields`.

        Returns:
            tuple: Position of the particle, position in :attr:`labels`, the
            value (0 where there is none) and whether there is one, as arrays.
        """
        column = self._fields.get(field)
        if column is None:
            size = len(self._isotope)
            return self._particle, self._isotope, np.zeros(size), np.zeros(size, dtype=bool)
        return self._particle, self._isotope, column.numbers(), column.held()

    def updated(self, field, entries, values, rows, replaced=None):
        """One field with new values for some entries, for :meth:`with_fields`.

        Args:
            field (str): One of :data:`ISOTOPE_FIELDS`.
            entries (np.ndarray): Positions of the entries, as :meth:`signals`
                lists them.
            values (np.ndarray | Choices): Value of each of them.
            rows (np.ndarray): Which particles have the field, even empty; those
                that had it already keep it.
            replaced (np.ndarray | None): Particles that lose the values they
                had. The others keep the values of their other entries.

        Returns:
            tuple[_Column, np.ndarray]: The field and which particles have it.
        """
        size = len(self._isotope)
        old = self._fields.get(field)
        present = np.zeros(size, dtype=bool) if old is None else old.held().copy()
        if replaced is not None:
            present &= ~replaced[self._particle]
        present[entries] = False
        if not present.any():
            old = None
        if isinstance(values, Choices):
            if all(map(_is_number, values.values)):
                values = np.array(values.values or [0.0], dtype=float)[values.which]
            else:
                values = _Column(values.which, None, tuple(values.values))
        if not isinstance(values, _Column):
            values = _Column(np.array(values, dtype=float), None)
        both = _Column.joined([(old, size), (values, len(entries))])
        merged = both.values[:size].copy()
        merged[entries] = both.values[size:]
        present[entries] = True
        kept = self._field_rows.get(field)
        return both.like(merged, present), rows if kept is None else kept | rows

    def with_fields(self, fields, totals):
        """The same particles with some isotope fields and all their sums replaced.

        Args:
            fields (dict[str, tuple]): Field to what :meth:`updated` gave.
            totals (dict[str, np.ndarray]): Name of a sum to one value per particle.

        Returns:
            ParticleTable: A new table; this one does not change.
        """
        return self._changed(
            fields={**self._fields, **{k: column for k, (column, _) in fields.items()}},
            field_rows={**self._field_rows, **{k: rows for k, (_, rows) in fields.items()}},
            totals={k: _Column(v, None) for k, v in totals.items()},
            total_rows=np.ones(self._count, dtype=bool),
            other={k: v for k, v in self._other.items() if k not in fields})

    def rows_having(self, field):
        """Which particles have a field, even an empty one.

        Args:
            field (str): One of :attr:`fields`.

        Returns:
            np.ndarray: One True or False per particle.
        """
        return self._field_rows[field]

    def labels_with(self, field):
        """Isotopes that at least one particle has a value for.

        Args:
            field (str): One of :attr:`fields`.

        Returns:
            set[str]: Isotope labels.
        """
        column = self._fields[field]
        isotope = self._isotope if column.present is None else self._isotope[column.present]
        return {self.labels[i] for i in np.unique(isotope).tolist()}

    def column(self, field, label):
        """Values of one field for one isotope.

        Args:
            field (str): Isotope field, such as ``"elements"``.
            label (str): Isotope label, such as ``"56Fe"``.

        Returns:
            np.ndarray: One value per particle, 0 where the isotope is absent.
        """
        return self.matrix(field, [label])[:, 0]

    def rows_with(self, labels, field="elements"):
        """Particles that hold at least one of some isotopes.

        Args:
            labels (Iterable[str]): Isotope labels.
            field (str): Field that must be above 0.

        Returns:
            np.ndarray: Positions of the particles, in order.
        """
        wanted = [self._position[label] for label in labels if label in self._position]
        column = self._fields.get(field)
        if column is None or not wanted:
            return np.empty(0, dtype=np.int64)
        hit = np.isin(self._isotope, wanted) & (column.numbers() > 0)
        mask = np.zeros(self._count, dtype=bool)
        mask[self._particle[hit]] = True
        return np.flatnonzero(mask)

    def take(self, rows):
        """A table with only some particles.

        Args:
            rows (array-like): Positions of the particles, or one True/False
                per particle.

        Returns:
            ParticleTable: The chosen particles, in the order asked.
        """
        rows = np.asarray(rows)
        if rows.dtype == bool:
            if len(rows) != self._count:
                raise IndexError(f"{len(rows)} flags for {self._count} particles")
            rows = np.flatnonzero(rows)
        rows = np.arange(self._count)[rows.astype(np.int64)]
        sizes = np.diff(self._start)[rows]
        start = np.concatenate(([0], np.cumsum(sizes))).astype(np.int64)
        entries = (np.arange(start[-1])
                   + np.repeat(self._start[rows] - start[:-1], sizes))
        if len(rows) == self._count and np.array_equal(rows, np.arange(self._count)):
            return self
        return ParticleTable(
            len(rows), self.labels, start, self._isotope[entries],
            {k: c.take(entries) for k, c in self._fields.items()},
            {k: v[rows] for k, v in self._field_rows.items()},
            {k: c.take(rows) for k, c in self._scalars.items()},
            {k: c.take(rows) for k, c in self._totals.items()},
            None if self._total_rows is None else self._total_rows[rows],
            {k: v[rows] for k, v in self._other.items()},
            None if self.raw is None else self.raw.take(rows),
            None if self._raw_rows is None else self._raw_rows[rows])

    @classmethod
    def joined(cls, tables):
        """One table with the particles of several, one table after the other.

        Args:
            tables (Sequence[ParticleTable]): The tables.

        Returns:
            ParticleTable: All their particles, in order.
        """
        tables = list(tables)
        if len(tables) == 1:
            return tables[0]
        count = sum(map(len, tables))
        labels = tuple(dict.fromkeys(label for t in tables for label in t.labels))
        position = {label: i for i, label in enumerate(labels)}
        irregular = frozenset().union(*(t._other for t in tables))

        def names(attribute):
            return [n for n in dict.fromkeys(n for t in tables for n in getattr(t, attribute))
                    if n not in irregular]

        def columns(attribute, length):
            return {name: _Column.joined([(getattr(t, attribute).get(name), length(t))
                                          for t in tables]) for name in names(attribute)}

        def flags(rows):
            return np.concatenate([np.zeros(len(t), dtype=bool) if r is None else r
                                   for t, r in zip(tables, rows)] or [np.zeros(0, dtype=bool)])

        def objects(table, name):
            if name in table._other or not table.has(name):
                return table._other.get(name, np.full(len(table), _MISSING, dtype=object))
            column = np.empty(len(table), dtype=object)
            column[:] = [p.get(name, _MISSING) for p in table.to_dicts()]
            return column

        other = {name: np.concatenate([objects(t, name) for t in tables]) for name in irregular}
        raw, raw_rows = None, None
        if RAW_KEY not in irregular and any(t.raw is not None for t in tables):
            raw = cls.joined([t.isotopes_only() if t.raw is None else t.raw for t in tables])
            raw_rows = flags([t._raw_rows for t in tables])
        entries = np.cumsum([0] + [len(t._isotope) for t in tables])
        isotope = [np.array([position[label] for label in t.labels], dtype=np.int32)[t._isotope]
                   for t in tables if len(t._isotope)]
        return cls(
            count, labels,
            np.concatenate([[0]] + [t._start[1:] + at for t, at in zip(tables, entries)]
                           ).astype(np.int64),
            np.concatenate(isotope) if isotope else np.zeros(0, dtype=np.int32),
            columns("_fields", lambda t: len(t._isotope)),
            {name: flags([t._field_rows.get(name) for t in tables]) for name in names("_fields")},
            columns("_scalars", len),
            {} if TOTALS in irregular else columns("_totals", len),
            flags([t._total_rows for t in tables])
            if TOTALS not in irregular and any(t._total_rows is not None for t in tables)
            else None,
            other, raw, raw_rows)

    def only_isotopes(self, labels, fields, above_zero=False):
        """The particles holding some isotopes, without their other isotopes.

        Args:
            labels (Iterable[str]): Isotopes to keep.
            fields (Iterable[str]): Isotope fields to reduce; others stay whole.
            above_zero (bool): Also leave out values of 0 or less and NaN.

        Returns:
            ParticleTable: The particles with at least one of the isotopes
            among their elements.
        """
        labels = list(labels)
        keep = np.isin(self._isotope,
                       [self._position[label] for label in labels if label in self._position])

        def reduced(column, keep, whole=False):
            present = keep if column.present is None else keep & column.present
            if above_zero:
                present = present & ((column.values > 0) | whole)
            return column.like(np.where(present, column.values, 0), present)

        fields = set(fields)
        kept = {k: reduced(c, keep) if k in fields else c for k, c in self._fields.items()}
        raw = self.raw
        if raw is not None:
            mine = np.isin(raw._isotope, [raw._position[label] for label in labels
                                          if label in raw._position])
            whole = self._raw_rows[raw._particle]
            raw = raw._changed(fields={
                k: c if k not in fields else
                reduced(c, mine | whole, whole) if k in GROUPED_FIELDS else reduced(c, mine)
                for k, c in raw._fields.items()})
        rows = np.zeros(self._count, dtype=bool)
        if "elements" in kept:
            present = kept["elements"].present
            rows[self._particle if present is None else self._particle[present]] = True
        return self._changed(fields=kept, raw=raw).take(rows)

    def with_values(self, columns):
        """The same particles with some keys added or replaced.

        Args:
            columns (dict[str, Sequence]): Particle key, such as
                ``"source_sample"``, to one value per particle; an array of
                numbers is kept as numbers. Isotope fields and the sums
                cannot be replaced this way.

        Returns:
            ParticleTable: A new table; this one does not change.
        """
        other = {k: v for k, v in self._other.items() if k not in columns}
        scalars = {k: c for k, c in self._scalars.items() if k not in columns}
        for name, values in columns.items():
            if len(values) != self._count:
                raise ValueError(f"{len(values)} values for {self._count} particles")
            if name in self._fields or name in (TOTALS, RAW_KEY):
                raise ValueError(f"{name} is not a value kept once per particle")
            if isinstance(values, np.ndarray) and values.dtype.kind in "iuf":
                scalars[name] = _Column(values, None)
                continue
            other[name] = np.empty(self._count, dtype=object)
            other[name][:] = values
        return self._changed(scalars=scalars, other=other)

    def regrouped(self, names):
        """The same particles, shown under other sample names.

        The name a particle had before is kept in ``original_sample``, unless
        an earlier one is already there.

        Args:
            names (Sequence[str]): New sample name of each particle.

        Returns:
            ParticleTable: A new table, or this one when no name changes.
        """
        before = self.values("source_sample", _MISSING)
        first = self.values("original_sample", _MISSING)
        source, original, changed = [], [], False
        for name, old, kept in zip(names, before, first, strict=True):
            if name == (None if old is _MISSING else old):
                source.append(old)
            else:
                changed = True
                source.append(name)
                if kept is _MISSING and old:
                    kept = old
            original.append(kept)
        if not changed:
            return self
        columns = {"source_sample": source}
        if any(v is not _MISSING for v in original):
            columns["original_sample"] = original
        return self.with_values(columns)

    def multiplied(self, fields, totals):
        """The same particles with some quantities multiplied, to change their unit.

        Args:
            fields (dict[str, float]): Isotope field to its factor.
            totals (dict[str, float]): Name of a sum to its factor.

        Returns:
            ParticleTable: A new table; this one does not change.
        """
        def times(columns, factors):
            return {k: _Column(c.numbers() * factors[k], c.present) if k in factors else c
                    for k, c in columns.items()}

        return self._changed(
            fields=times(self._fields, fields), totals=times(self._totals, totals),
            raw=None if self.raw is None else self.raw.multiplied(fields, {}))

    def before_grouping(self):
        """The same particles with their real isotopes instead of the groups.

        Returns:
            ParticleTable: This table when no classifier grouped the particles.
        """
        raw = self.raw
        if raw is None:
            return self
        other = {k: v for k, v in self._other.items() if k not in GROUPED_FIELDS}
        return self._changed(
            labels=raw.labels, start=raw._start, isotope=raw._isotope, fields=raw._fields,
            field_rows=raw._field_rows,
            other={**other, **{k: v for k, v in raw._other.items() if k in GROUPED_FIELDS}})

    def to_dicts(self, keys=None):
        """The particles as dictionaries, for code not yet using the table.

        Every call makes new dictionaries, so changing one never changes the
        table.

        Args:
            keys (Iterable[str] | None): Particle keys to give; all when None.

        Returns:
            list[dict]: One dictionary per particle, equal to the originals.
        """
        if keys is not None:
            keys = set(keys)

            def chosen(columns):
                return {k: c for k, c in columns.items() if k in keys}

            raw = self.raw if RAW_KEY in keys else None
            if raw is not None:
                raw = raw._changed(fields=chosen(raw._fields), other=chosen(raw._other))
            return self._changed(
                fields=chosen(self._fields), scalars=chosen(self._scalars),
                other=chosen(self._other), raw=raw,
                total_rows=self._total_rows if TOTALS in keys else None).to_dicts()
        out = [{} for _ in range(self._count)]
        for name, column in self._scalars.items():
            for p, value in zip(out, column.items()):
                if value is not _MISSING:
                    p[name] = value
        labels = [self.labels[i] for i in self._isotope.tolist()]
        start = self._start.tolist()
        for name, column in self._fields.items():
            items = column.items()
            for i in np.flatnonzero(self._field_rows[name]).tolist():
                a, b = start[i], start[i + 1]
                out[i][name] = {label: v for label, v in zip(labels[a:b], items[a:b])
                                if v is not _MISSING}
        if self._total_rows is not None:
            for i in np.flatnonzero(self._total_rows).tolist():
                out[i][TOTALS] = {}
            for name, column in self._totals.items():
                for p, value in zip(out, column.items()):
                    if value is not _MISSING:
                        p[TOTALS][name] = value
        for name, column in self._other.items():
            for p, value in zip(out, column):
                if value is not _MISSING:
                    p[name] = value
        if self.raw is not None:
            behind = self.raw.to_dicts(GROUPED_FIELDS)
            for i in np.flatnonzero(self._raw_rows).tolist():
                out[i][RAW_KEY] = behind[i]
        return out

    def nbytes(self):
        """Memory used by the table's arrays, in bytes.

        Returns:
            int: Bytes, without what the Python objects in ``other`` hold.
        """
        columns = [*self._fields.values(), *self._scalars.values(), *self._totals.values()]
        arrays = [self._start, self._isotope, self._particle,
                  *self._field_rows.values(), *self._other.values()]
        if self._total_rows is not None:
            arrays.append(self._total_rows)
        behind = 0 if self.raw is None else self.raw.nbytes() + self._raw_rows.nbytes
        return behind + sum(c.nbytes() for c in columns) + sum(a.nbytes for a in arrays)
