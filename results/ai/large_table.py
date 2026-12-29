"""A particle table for many particles, which stores only the values that are there.

A particle holds a few of the isotopes, so that nearly all cells of a table
with a column for every quantity of every isotope are empty. For 700,000
particles and 80 isotopes the full table takes 3.6 GB, and this one 0.2 GB.
"""

import numpy as np
import pandas as pd
from pandas._libs.sparse import IntIndex

LARGE = 400_000_000
"""Size in bytes from which on the table stores only the values that are there."""

MOST_AT_ONCE = 60
"""How many columns, taken together, are given in full."""


def sparse_column(count, rows, values):
    """A column with a value in some rows and NaN in the others.

    Args:
        count (int): Number of rows.
        rows (numpy.ndarray): The rows with a value.
        values (numpy.ndarray): Their values.
    """
    order = np.argsort(rows, kind="stable")
    index = IntIndex(count, np.asarray(rows, dtype=np.int32)[order])
    return pd.arrays.SparseArray(np.asarray(values, dtype=float)[order], sparse_index=index, fill_value=np.nan)


def _is_sparse(column):
    return isinstance(column.dtype, pd.SparseDtype)


def in_full(found):
    """What was taken from the table, with its columns as usual ones.

    Args:
        found: A column, a part of the table, or a value.
    """
    if isinstance(found, pd.Series):
        return found.sparse.to_dense() if _is_sparse(found) else found
    if isinstance(found, pd.DataFrame) and found.shape[1] <= MOST_AT_ONCE:
        if any(isinstance(kind, pd.SparseDtype) for kind in found.dtypes):
            plain = pd.DataFrame({place: in_full(found.iloc[:, place]) for place in range(found.shape[1])}, copy=False)
            plain.columns = found.columns
            plain.attrs = dict(found.attrs)
            return plain
    return found


class _InFull:
    """``loc`` or ``iloc`` of the table, whose results are usual columns."""

    def __init__(self, places):
        self._places = places

    def __call__(self, *args, **kwargs):
        return self._places(*args, **kwargs)

    def __getitem__(self, key):
        return in_full(self._places[key])

    def __setitem__(self, key, value):
        self._places[key] = value

    def __getattr__(self, name):
        return getattr(self._places, name)


class LargeTable(pd.DataFrame):
    """A table with columns that store only the values that are there; a column that is taken from it is a usual one."""

    @property
    def _constructor(self):
        return LargeTable

    def __getitem__(self, key):
        return in_full(super().__getitem__(key))

    @property
    def loc(self):
        """Rows and columns by their names."""
        return _InFull(super().loc)

    @property
    def iloc(self):
        """Rows and columns by their places."""
        return _InFull(super().iloc)

    def isna(self):
        """Where nothing was found, as a usual table."""
        return pd.DataFrame({place: in_full(self.iloc[:, place]).isna() for place in range(self.shape[1])},
                            index=self.index).set_axis(self.columns, axis=1)

    isnull = isna

    def notna(self):
        """Where something was found, as a usual table."""
        return ~self.isna()

    notnull = notna

    def count(self, axis=0, numeric_only=False):
        """How many values every column or row has, see :meth:`pandas.DataFrame.count`."""
        there = (self.select_dtypes("number") if numeric_only else self).notna()
        return there.sum(axis=axis)

    def groupby(self, *args, **kwargs):
        """The table in groups, see :meth:`pandas.DataFrame.groupby`."""
        return _Groups(self, args, kwargs)


class _Groups:
    """The groups of a :class:`LargeTable`: only the columns that are asked for are given in full."""

    def __init__(self, table, args, kwargs):
        self._table, self._args, self._kwargs = table, args, kwargs

    def _of(self, columns):
        """Usual groups of some columns, together with those that the groups are made of."""
        by = self._args[0] if self._args else self._kwargs.get("by")
        names = [by] if isinstance(by, str) else [name for name in by if isinstance(name, str)] \
            if isinstance(by, (list, tuple)) else []
        names = [name for name in names if name in self._table.columns]
        part = pd.DataFrame.__getitem__(self._table, list(dict.fromkeys([*names, *columns])))
        full = pd.DataFrame({name: in_full(part[name]) for name in part.columns}, copy=False)
        return full.groupby(*self._args, **self._kwargs)

    def __getitem__(self, key):
        return self._of([key] if isinstance(key, str) else list(key))[key]

    def __iter__(self):
        groups = self._of([])
        for name, rows in groups.indices.items():
            yield name, self._table.iloc[rows]

    def __len__(self):
        return len(self._of([]))

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return getattr(pd.DataFrame.groupby(self._table, *self._args, **self._kwargs), name)

    def size(self):
        """The number of rows of every group."""
        return self._of([]).size()
