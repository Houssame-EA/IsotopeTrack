"""The values of every isotope as columns, kept only for the particles that hold it.

A particle holds a few of the isotopes, so that full columns are nearly empty.
For 700,000 particles and 80 isotopes they took 450 MB for each quantity. Here
a column is made in full when a search reads it, and the last ones are kept.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Mapping

import numpy as np

MOST_IN_FULL = 64_000_000
"""How many bytes of full columns are kept for the next search."""


class Columns(Mapping):
    """Isotope to an array with a value for every particle, 0 where the isotope was not detected.

    Attributes:
        count (int): Number of particles.
        entries (dict): Isotope to the positions of its particles, its values
            there, and where each value stood among all values, which gives
            the order in which isotopes are met.
    """

    def __init__(self, count, entries):
        self.count, self.entries = count, entries
        self._full = OrderedDict()
        self._lock = threading.Lock()

    def __getitem__(self, isotope):
        with self._lock:
            found = self._full.get(isotope)
            if found is not None:
                self._full.move_to_end(isotope)
                return found
        rows, values, _ = self.entries[isotope]
        found = self._make(rows, values)
        with self._lock:
            self._full[isotope] = found
            while len(self._full) * found.nbytes > MOST_IN_FULL and len(self._full) > 1:
                self._full.popitem(last=False)
        return found

    def _make(self, rows, values):
        """A full column."""
        column = np.zeros(self.count)
        column[rows] = values
        return column

    def __iter__(self):
        return iter(self.entries)

    def __len__(self):
        return len(self.entries)

    def __contains__(self, isotope):
        return isotope in self.entries

    def held(self, isotope):
        """How many particles hold an isotope."""
        return len(self.entries[isotope][0])

    def detections(self):
        """The same columns as truth values: whether the isotope was detected in each particle."""
        return Detections(self.count, self.entries)

    def part(self, places, as_met=False):
        """The columns of some particles.

        Args:
            places (numpy.ndarray): For each particle its new position, or -1 for those that are left out.
            as_met (bool): Put the isotopes in the order in which these particles hold them.

        Returns:
            Columns: Only the isotopes that these particles hold.
        """
        entries = {}
        for isotope, (rows, values, order) in self.entries.items():
            new = places[rows]
            kept = new >= 0
            if kept.any():
                entries[isotope] = new[kept], values[kept], order[kept]
        if as_met:
            entries = dict(sorted(entries.items(), key=lambda item: item[1][2][0]))
        return Columns(int(places.max(initial=-1)) + 1, entries)

    def forget(self):
        """Let go of the full columns; they are made again when they are read."""
        with self._lock:
            self._full.clear()


class Detections(Columns):
    """Isotope to an array that tells for every particle whether the isotope was detected."""

    def _make(self, rows, values):
        column = np.zeros(self.count, dtype=bool)
        column[rows] = True
        return column
