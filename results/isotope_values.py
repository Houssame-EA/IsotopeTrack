"""Read the isotope values of many particles at once, as arrays.

A particle holds a few of the many isotopes measured, so only the values that
exist are read and kept.
"""
from __future__ import annotations

import numpy as np


class IsotopeValues:
    """One quantity of many particles, kept only where it exists.

    Attributes:
        count (int): Number of particles.
        labels (tuple[str]): Isotopes that were read, in the order asked.
    """

    def __init__(self, table, field, labels):
        """Read the values.

        Args:
            table (ParticleTable): The particles.
            field (str): Quantity, such as ``'elements'``.
            labels (Iterable[str]): Isotopes to keep; others are ignored.
        """
        self.labels = tuple(labels)
        self.count = len(table)
        self._entries = table.entries(field, self.labels)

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
