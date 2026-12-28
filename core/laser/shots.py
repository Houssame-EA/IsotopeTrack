"""Single shots of a laser: what the signal does after a shot, and how long it needs to the detector."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

LEAST_SPECTRA = 4
"""So many spectra from one shot to the next are needed to see single shots."""

BEGINS, GONE = 0.2, 0.1
"""The signal of a shot begins, and is gone, at these parts of its height."""

SEEN = 0.2
"""The first shot is seen where the signal reaches this part of the usual height, and is above the noise."""


@dataclass
class MeanShot:
    """The signal after a shot, as the mean of all shots of a line.

    Attributes:
        times (np.ndarray): Time after a shot in s, from 0 to the next shot.
        values (np.ndarray): Mean signal at these times, in the unit of what was given.
        period (float): Time from shot to shot in s.
    """

    times: np.ndarray
    values: np.ndarray
    period: float

    def _from_the_lowest(self):
        """The curve with its lowest point at both ends; it goes on from the end to the beginning."""
        lowest = int(np.argmin(self.values))
        values = np.append(np.roll(self.values, -lowest), self.values[lowest])
        times = np.append(np.roll(self.times, -lowest), self.times[lowest])
        times[len(times) - 1 - lowest:] += self.period
        return times, values - values[0]

    @property
    def rest(self):
        """float: What is left of the signal when the next one comes, as a part of its height above 0."""
        top = float(self.values.max())
        return max(0.0, float(self.values.min())) / top if top > 0 else 1.0

    @property
    def begins(self):
        """float | None: When the signal begins after a shot, in s; the last shot before it is meant."""
        edges = self._edges(BEGINS)
        return None if edges is None else edges[0] % self.period

    @property
    def width(self):
        """float | None: How long the signal is above half of its height, in s."""
        edges = self._edges(0.5)
        return None if edges is None else edges[1] - edges[0]

    @property
    def washout(self):
        """float | None: From the highest point until the signal is nearly gone, in s."""
        edges = self._edges(GONE)
        return None if edges is None else edges[1] - edges[2]

    def _edges(self, part):
        """Where the peak rises above a part of its height, where it falls below it, and where it is highest."""
        times, values = self._from_the_lowest()
        top = int(np.argmax(values))
        level = part * values[top]
        if values[top] <= 0 or top in (0, len(values) - 1):
            return None
        below = values < level
        left = np.flatnonzero(below[:top])
        right = np.flatnonzero(below[top:])
        if not len(left) or not len(right):
            return None
        rise, fall = left[-1], top + right[0]
        return (_crossing(times, values, rise, level), _crossing(times, values, fall - 1, level), times[top])


def _crossing(times, values, place, level):
    """When the curve goes through a level between a place and the next one."""
    step = values[place + 1] - values[place]
    part = (level - values[place]) / step if step else 0.0
    return float(times[place] + part * (times[place + 1] - times[place]))


def mean_shot(values, dwell, shots):
    """Lay the signal after every shot over each other.

    Args:
        values (np.ndarray): The signal of each spectrum.
        dwell (float): Time of a spectrum, in s.
        shots (np.ndarray): When the laser shot, in s from the start of the run.

    Returns:
        MeanShot | None: None when a spectrum is too long to see single shots.
    """
    if len(shots) < 3:
        return None
    period = float(np.median(np.diff(shots)))
    if dwell * LEAST_SPECTRA > period:
        return None
    middle = (np.arange(len(values)) + 0.5) * dwell
    after = (middle > shots[1]) & (middle < shots[-1])
    since = middle[after] - shots[np.searchsorted(shots, middle[after], side="right") - 1]
    count = max(LEAST_SPECTRA, int(2 * period / dwell))
    place = np.floor(since / period * count).astype(int)
    usual = place < count
    amount = np.bincount(place[usual], minlength=count)
    total = np.bincount(place[usual], np.nan_to_num(values[after][usual]), minlength=count)
    seen = amount > 0
    times = (np.arange(count) + 0.5) * period / count
    if seen.sum() < LEAST_SPECTRA:
        return None
    return MeanShot(times, np.interp(times, times[seen], total[seen] / amount[seen], period=period), period)


def delay_from(counts, dwell, shots):
    """The time from a shot to its signal, from the signals of several isotopes.

    Args:
        counts (np.ndarray): Counts of each spectrum, with a column for each isotope.
        dwell (float): Time of a spectrum, in s.
        shots (np.ndarray): When the laser shot, in s from the start of the run.

    Returns:
        float | None: The median of the isotopes that show it, in s.
    """
    found = [delay_of(counts[:, place], dwell, shots) for place in range(counts.shape[1])]
    found = [one for one in found if one is not None]
    return float(np.median(found)) if found else None


def delay_of(values, dwell, shots):
    """The time from a shot to the beginning of its signal, from the signal itself.

    Args:
        values (np.ndarray): The signal of each spectrum.
        dwell (float): Time of a spectrum, in s.
        shots (np.ndarray): When the laser shot, in s from the start of the run.

    Returns:
        float | None: In s; None when single shots cannot be seen.
    """
    mean = mean_shot(values, dwell, shots)
    begins = None if mean is None else mean.begins
    if begins is None:
        return None
    middle = (np.arange(len(values)) + 0.5) * dwell
    blank = values[middle < shots[0]]
    level = max(SEEN * float(mean.values.max()), float(np.nanmean(blank) + 5 * np.nanstd(blank)) if len(blank) else 0.0)
    seen = np.flatnonzero((middle > shots[0]) & (np.nan_to_num(values) > level))
    if not len(seen):
        return None
    whole = round((middle[seen[0]] - shots[0] - begins) / mean.period)
    return begins + max(0, whole) * mean.period
