"""Read the isotope values of many particles at once, as arrays.

A particle holds a few of the many isotopes measured. Asking every particle
for every isotope spends nearly all the time collecting zeros, so the readers
here go through only what each particle holds.
"""
from __future__ import annotations

import numpy as np


class IsotopeValues:
    """One quantity of many particles, kept only where it exists.

    Attributes:
        count (int): Number of particles.
        labels (tuple[str]): Isotopes that were read, in the order asked.
    """

    def __init__(self, compositions, labels):
        """Read the values.

        Args:
            compositions (Iterable[dict]): ``{isotope: value}`` of each particle.
            labels (Iterable[str]): Isotopes to keep; others are ignored.
        """
        self.labels = tuple(labels)
        found = {label: ([], []) for label in self.labels}
        count = 0
        for composition in compositions:
            for label, value in composition.items():
                entry = found.get(label)
                if entry is not None:
                    entry[0].append(count)
                    entry[1].append(value)
            count += 1
        self.count = count
        self._entries = {
            label: (np.array(rows, dtype=np.int64), np.array(values, dtype=float))
            for label, (rows, values) in found.items()}

    @classmethod
    def from_table(cls, table, field, labels):
        """Read the values from a table instead of from dictionaries.

        Args:
            table (ParticleTable): The particles.
            field (str): One of the table's isotope fields.
            labels (Iterable[str]): Isotopes to keep; others are ignored.

        Returns:
            IsotopeValues: The same values the dictionaries would give.
        """
        values = cls((), labels)
        values.count = len(table)
        values._entries = table.entries(field, values.labels)
        return values

    def column(self, label):
        """Values of one isotope, 0 for the particles without it.

        Args:
            label (str): One of :attr:`labels`.

        Returns:
            np.ndarray: A new array with one value per particle.
        """
        rows, values = self._entries[label]
        out = np.zeros(self.count)
        out[rows] = values
        return out

    def held(self, label):
        """Values of one isotope, only from the particles that have it.

        Args:
            label (str): One of :attr:`labels`.

        Returns:
            np.ndarray: The values, in particle order.
        """
        return self._entries[label][1]

    def matrix(self, labels=None):
        """Values of several isotopes, 0 where a particle does not have them.

        Args:
            labels (Sequence[str] | None): Some of :attr:`labels`, in the order
                wanted; all of them when None.

        Returns:
            np.ndarray: One row per particle, one column per label.
        """
        labels = self.labels if labels is None else labels
        out = np.zeros((self.count, len(labels)))
        for j, label in enumerate(labels):
            rows, values = self._entries[label]
            out[rows, j] = values
        return out
