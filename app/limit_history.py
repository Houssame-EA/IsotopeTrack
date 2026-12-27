"""The limits of the detector on earlier days, kept in a small file for all projects.

Each entry is a day, an instrument and a dwell time. Nu and TOFWERK runs are
never put together, and neither are dwell times that are far apart.
"""
from __future__ import annotations

import json
import logging
import math
import os
from dataclasses import dataclass, field

import numpy as np
from platformdirs import user_data_dir

_itk_log = logging.getLogger("IsotopeTrack.app.limit_history")

NU, TOFWERK = "Nu", "TOFWERK"

FILE = "detector_limits.json"

SAME_DWELL = 2.0
"""Dwell times are compared when one is at most this many times the other."""


@dataclass
class Day:
    """What the samples of a day showed.

    Attributes:
        instrument (str): :data:`NU` or :data:`TOFWERK`.
        day (str): Date of the measurement, ``"2026-12-11"``.
        dwell (float): Dwell time in ms.
        accumulations (int | None): Extractions in a point.
        samples (dict[str, dict[str, float]]): The limits of each sample, in
            counts above the background, by isotope.
    """

    instrument: str
    day: str
    dwell: float
    accumulations: int | None = None
    samples: dict = field(default_factory=dict)

    @property
    def key(self):
        """tuple: What makes it another entry."""
        return self.instrument, self.day, round(self.dwell, 4)

    @property
    def limits(self):
        """dict[str, float]: The middle limit of each isotope."""
        found = {}
        for limits in self.samples.values():
            for name, limit in limits.items():
                found.setdefault(name, []).append(limit)
        return {name: float(np.median(values)) for name, values in found.items()}


class LimitHistory:
    """The entries of the file.

    Args:
        path (str | None): The file; None for the one of the user.
    """

    def __init__(self, path=None):
        self.path = path or os.path.join(user_data_dir("IsotopeTrack", appauthor=False), FILE)
        self.days = self._load()

    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as file:
                return [Day(**entry) for entry in json.load(file)]
        except FileNotFoundError:
            return []
        except (OSError, ValueError, TypeError):
            _itk_log.exception("Could not read the history of the detector in %s", self.path)
            return []

    def _save(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as file:
                json.dump([vars(day) for day in self.days], file, indent=1)
        except OSError:
            _itk_log.exception("Could not save the history of the detector in %s", self.path)

    def remember(self, days):
        """Keep what samples showed. A sample that is there already is replaced.

        Args:
            days (Iterable[Day]): From :func:`app.three_isotopes.days_of`.
        """
        there = {day.key: day for day in self.days}
        for day in days:
            if day.samples:
                there.setdefault(day.key, Day(day.instrument, day.day, day.dwell, day.accumulations)).samples.update(day.samples)
        self.days = sorted(there.values(), key=lambda day: day.day, reverse=True)
        self._save()

    def forget(self, key):
        """Take an entry out.

        Args:
            key (tuple): Its :attr:`Day.key`.
        """
        self.days = [day for day in self.days if day.key != key]
        self._save()

    def like(self, instrument, dwell):
        """The entries that can be compared with a run.

        Args:
            instrument (str): Its instrument.
            dwell (float): Its dwell time in ms.

        Returns:
            list[Day]: The latest first.
        """
        return [day for day in self.days if day.instrument == instrument
                and abs(math.log(day.dwell / dwell)) <= math.log(SAME_DWELL) + 1e-9]
