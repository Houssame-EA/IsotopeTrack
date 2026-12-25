"""Columns of values that some rows may not have, for :mod:`core.model.particles`."""
from __future__ import annotations

import numbers

import numpy as np


class Missing:
    """Marker for a value the particle does not have."""

    def __repr__(self):
        return "MISSING"

    def __reduce__(self):
        return "MISSING"


MISSING = Missing()
"""Stands for "this particle does not have the key" in values given to a table."""


def is_number(value):
    """Whether *value* is a plain number; True and False are not."""
    return isinstance(value, numbers.Real) and not isinstance(value, (bool, np.bool_))


def all_numbers(kinds):
    """Whether every type is a plain number; True and False are not."""
    return bool(kinds) and all(issubclass(kind, numbers.Real) and not issubclass(kind, bool)
                               for kind in kinds)


def unwrapped(value):
    """The number inside an array of one element; other values as they are.

    Some values of older projects were kept that way.
    """
    return value.item() if isinstance(value, np.ndarray) and value.size == 1 else value


def read_only(array):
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
        """The items as choices, with ``MISSING`` where there is none.

        Returns:
            Choices | None: None when the items cannot be compared, or when
            nearly all of them differ.
        """
        position, values = {}, []
        which = np.zeros(len(items), dtype=np.int32)
        last, at = MISSING, 0
        try:
            for i, item in enumerate(items):
                if item is MISSING:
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


class Column:
    """Values that some rows may not have.

    Attributes:
        values (np.ndarray): One value per row; rows without one hold 0.
        present (np.ndarray | None): Which rows have a value, or None when
            all of them do.
        choices (tuple | None): When set, *values* are positions in it.
    """

    __slots__ = ("choices", "present", "values")

    def __init__(self, values, present, choices=None):
        self.values = read_only(values)
        self.present = None if present is None or present.all() else read_only(present)
        self.choices = choices

    def __reduce__(self):
        return Column, (self.values, self.present, self.choices)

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
        """Build a column from numbers, with ``MISSING`` where there is none.

        Whole numbers stay whole numbers when every value is one.
        """
        kinds = set(map(type, items))
        present = None
        if Missing in kinds:
            kinds.discard(Missing)
            present = np.fromiter((v is not MISSING for v in items), bool, len(items))
            items = [0 if v is MISSING else v for v in items]
        whole = all(issubclass(kind, numbers.Integral) for kind in kinds)
        return cls(np.array(items, dtype=np.int64 if whole else np.float64), present)

    @classmethod
    def of_choices(cls, items):
        """Build a column from objects that repeat, or None when they do not."""
        found = Choices.of(items)
        if found is None:
            return None
        present = np.fromiter((v is not MISSING for v in items), bool, len(items))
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
        return Column(values, present, self.choices)

    def take(self, rows):
        """The column with only *rows*, in that order."""
        present = None if self.present is None else self.present[rows]
        return self.like(self.values[rows], present)

    def items(self, share=False):
        """The values as Python numbers, ``MISSING`` where there is none.

        With *share*, values that are dictionaries are given as they are and
        must not be changed; otherwise each one is a copy.
        """
        values = self.values.tolist()
        if self.choices is not None:
            values = [self.choices[v] if self.choices else None for v in values]
            if not share:
                values = [dict(v) if isinstance(v, dict) else v for v in values]
        if self.present is None:
            return values
        return [v if p else MISSING for v, p in zip(values, self.present.tolist())]

    def nbytes(self):
        """Memory used by the column, in bytes."""
        return self.values.nbytes + (0 if self.present is None else self.present.nbytes)
