"""What the lines of a laser look like as an image: the signal of every isotope in every pixel."""
from __future__ import annotations

import logging
import warnings
from dataclasses import dataclass, field
from functools import cached_property

import numpy as np

from core.laser.lines import distance_between, is_even
from core.model.elements import element_data, is_natural

_itk_log = logging.getLogger("IsotopeTrack.core.laser.image")

SAME_PEAK = 0.1
"""How far apart the same peak may be in two runs, in u."""

NOBLE_GASES = frozenset({"He", "Ne", "Ar", "Kr", "Xe"})

ABOVE_BLANK, LEAST_PIXELS = 3.0, 0.1
"""An isotope has a signal when this part of the pixels is so many standard deviations above the gas blank."""

COLUMNS = 32
"""So many masses are worked out at once, which needs little memory for a line with many spectra."""

LEAST_SHARE = 0.5
"""A pixel needs this much of its time in the spectra of its line, or it stays empty."""


@dataclass
class LineSignal:
    """A line as it was measured.

    Attributes:
        counts (np.ndarray): Counts of each spectrum, with a column for each mass.
        dwell (float): Time of a spectrum, in s.
        shots (np.ndarray): When the laser shot, in s from the start of the run.
    """

    counts: np.ndarray
    dwell: float
    shots: np.ndarray


@dataclass
class LaserImage:
    """The signal of every mass in every pixel of an image.

    Attributes:
        name (str): Name of the image.
        rows (list[LaserLine]): Its lines.
        masses (np.ndarray): The measured masses.
        net (np.ndarray): Counts per s without the gas blank: row, pixel, mass.
            Not a number where there is no signal.
        blank (np.ndarray): Mean gas blank of each row and mass, in counts per s.
        blank_sd (np.ndarray): Its standard deviation from spectrum to spectrum.
        pixel (float): Width of a pixel, in µm.
        dwell (float): Time of a spectrum, in s.
        spectra (float): Spectra in a pixel.
        together (int): Shots in a pixel.
        delays (list[float]): Time from a shot to its signal for each line, in s.
        shots (list[int]): How many shots were found for each line, also when more were planned or fewer.
        lost (list[str]): Names of the lines that could not be read.
    """

    name: str
    rows: list
    masses: np.ndarray
    net: np.ndarray
    blank: np.ndarray
    blank_sd: np.ndarray
    pixel: float
    dwell: float
    spectra: float
    together: int = 1
    delays: list = field(default_factory=list)
    shots: list = field(default_factory=list)
    lost: list = field(default_factory=list)

    @property
    def spacing(self):
        """float: Distance between the lines, in µm."""
        return distance_between(self.rows)

    @cached_property
    def isotopes(self):
        """dict[str, int]: The place of the mass of each isotope, see :func:`isotopes_at`."""
        return isotopes_at(self.masses)

    @cached_property
    def least(self):
        """np.ndarray: What a pixel needs to be above the gas blank, for each row and mass, in counts per s.

        The noise of a pixel is that of the gas blank for the spectra in it, and
        at least that of a single count.
        """
        spectra = max(1.0, self.spectra) if np.isfinite(self.spectra) else 1.0
        return ABOVE_BLANK * np.maximum(np.nan_to_num(self.blank_sd) / np.sqrt(spectra), 1 / (spectra * self.dwell))

    @cached_property
    def with_signal(self):
        """dict[str, int]: The isotopes with a signal above the gas blank."""
        above = (self.net > self.least[:, None]).sum(axis=(0, 1))
        measured = np.isfinite(self.net).sum(axis=(0, 1))
        return {name: place for name, place in self.isotopes.items()
                if above[place] >= max(1, LEAST_PIXELS * measured[place])}

    @cached_property
    def _total(self):
        return np.nansum(np.clip(self.net[..., list(self.with_signal.values())], 0, None), axis=-1)

    def rate(self, name):
        """The signal of an isotope in counts per s, with a row for each line and a column for each pixel."""
        return self.net[..., self.isotopes[name]].astype(float)

    def share(self, name):
        """The part of an isotope in the signal of all isotopes that have one, in %."""
        part = np.clip(self.rate(name), 0, None)
        total = self._total if name in self.with_signal else self._total + np.nan_to_num(part)
        with np.errstate(invalid="ignore", divide="ignore"):
            return np.where(total > 0, 100 * part / total, np.nan)

    def clearest(self, count):
        """The isotopes that stand out most from the gas blank.

        Args:
            count (int): At most so many.

        Returns:
            list[int]: The places of their masses.
        """
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            mean, blank = np.nanmean(self.net, axis=(0, 1)), np.nanmean(self.blank, axis=0)
        places = sorted(self.with_signal.values(), key=lambda place: -mean[place] / np.sqrt(mean[place] + 2 * blank[place] + 1))
        return places[:count]

    def ratio(self, name, other):
        """The signal of an isotope over that of another one, where the other one is above the gas blank."""
        below = self.rate(other)
        enough = below > self.least[:, None, self.isotopes[other]]
        return np.divide(self.rate(name), below, out=np.full(below.shape, np.nan), where=enough)


def shots_in_pixel(line, dwell, single=False):
    """How many shots make a pixel: as wide as the spot, but not shorter than a spectrum.

    Args:
        line (LaserLine): A line of the image.
        dwell (float): Time of a spectrum, in s.
        single (bool): One shot for each pixel, when a spectrum is short enough.

    Returns:
        int: Number of shots, at least 1.
    """
    wide = 1 if single or line.is_spot else round(line.spot / line.step)
    return max(1, wide, int(np.ceil(dwell * line.rate - 1e-6)))


def row_of_pixels(signal, together, count, delay=0.0):
    """The signal of a line in its pixels.

    A pixel gets what was measured from its first shot to the first shot of the
    next pixel, both moved by the delay. A spectrum over the edge counts for
    both by its time in each. The mean of the spectra before the first shot is
    taken away.

    Args:
        signal (LineSignal): The line.
        together (int): Shots in a pixel.
        count (int): Pixels in the row.
        delay (float): Time from a shot to its signal, in s.

    Returns:
        tuple[np.ndarray, np.ndarray, np.ndarray]: Net counts per s with a row
        for each pixel and a column for each mass, and mean and standard
        deviation of the gas blank.
    """
    counts, dwell, shots = signal.counts, signal.dwell, signal.shots
    spectra, masses = counts.shape
    net = np.full((count, masses), np.nan, dtype=np.float32)
    if not len(shots):
        return net, np.full(masses, np.nan), np.full(masses, np.nan)
    before = counts[:max(0, int(shots[0] / dwell + 1e-9))].astype(float) / dwell
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        blank = np.nan_to_num(np.nanmean(before, axis=0)) if len(before) else np.zeros(masses)
        spread = np.nanstd(before, axis=0, ddof=1) if len(before) > 1 else np.full(masses, np.nan)
    begin, end, whole = _edges_of(shots, together, count, dwell)
    begin, end = begin + delay, end + delay
    longest = spectra * dwell
    first, last = np.clip(begin, 0, longest) / dwell, np.clip(end, 0, longest) / dwell
    full = np.flatnonzero((last - first) * dwell >= LEAST_SHARE * whole)
    for start in range(0, masses, COLUMNS):
        part = np.nan_to_num(counts[:, start:start + COLUMNS].astype(float))
        total = np.vstack([np.zeros(part.shape[1]), np.cumsum(part, axis=0)])
        inside = _until(total, last[full]) - _until(total, first[full])
        net[full, start:start + COLUMNS] = (inside / ((last - first)[full, None] * dwell)
                                            - blank[start:start + COLUMNS])
    net[:, np.isnan(counts).all(axis=0)] = np.nan
    return net, blank, spread


def _edges_of(shots, together, count, dwell):
    """When each pixel begins and ends without the delay, and how long a whole pixel is, all in s."""
    period = float(np.median(np.diff(shots))) if len(shots) > 1 else dwell
    firsts = np.arange(0, min(len(shots), count * together), together)
    begin = shots[firsts]
    end = shots[np.minimum(firsts + together, len(shots)) - 1] + period
    if len(begin) > 1:
        near = np.abs(begin[1:] - end[:-1]) < period / 2
        end[:-1][near] = begin[1:][near]
    return begin, end, together * period


def _until(total, places):
    """The sum of all spectra until a place, which can be inside of a spectrum."""
    whole = np.minimum(places.astype(int), len(total) - 2)
    return total[whole] + (places - whole)[:, None] * (total[whole + 1] - total[whole])


def build(name, rows, read, delay=None, single=False):
    """Make an image from its lines, one line after the other, so that only one is in memory.

    Args:
        name (str): Name of the image.
        rows (list[LaserLine]): Its lines.
        read (callable): Gives the masses and the :class:`LineSignal` of a line.
        delay (float | None): Time from a shot to its signal in s, None for that in the file of each line.
        single (bool): One shot for each pixel.

    Yields:
        LaserImage | int: How many lines are read, and at the end the image.

    Raises:
        ValueError: None of the lines could be read.
    """
    made, lost, found_shots, masses, dwell, together = [], [], [], None, None, 1
    delays = [(row.transit or 0.0) if delay is None else delay for row in rows]
    for number, (row, late) in enumerate(zip(rows, delays)):
        try:
            found, signal = read(row)
            if masses is None:
                masses, dwell = np.asarray(found), signal.dwell
                together = max(shots_in_pixel(line, dwell, single) for line in rows)
            signal.counts = same_masses(signal.counts, np.asarray(found), masses)
            found_shots.append(len(signal.shots))
            signal.shots = signal.shots[:row.shots]
            made.append(row_of_pixels(signal, together, int(np.ceil(row.shots / together)), late))
        except (OSError, ValueError, KeyError, IndexError) as error:
            _itk_log.warning("Could not read the laser line %s: %s", row.name, error)
            lost.append(row.name)
            found_shots.append(0)
            made.append(None)
        yield number + 1
    if masses is None:
        raise ValueError("None of the lines could be read.")
    nothing = np.full(len(masses), np.nan)
    line = rows[0]
    yield LaserImage(
        name=name, rows=list(rows), masses=masses, net=_side_by_side(rows, made, len(masses), together),
        blank=np.stack([nothing if row is None else row[1] for row in made]),
        blank_sd=np.stack([nothing if row is None else row[2] for row in made]),
        pixel=together * line.step, dwell=dwell, spectra=together / line.rate / dwell if line.rate else np.nan,
        together=together, delays=delays, shots=found_shots, lost=lost)


def _side_by_side(rows, made, masses, together):
    """The pixels of all lines in one table, each line at its place when the image is even."""
    even, pixel = is_even(rows), together * rows[0].step
    near = min(row.along for row in rows)
    places = [round((row.along - near) / pixel) if even else 0 for row in rows]
    count = max(place + int(np.ceil(row.shots / together)) for row, place in zip(rows, places))
    net = np.full((len(rows), count, masses), np.nan, dtype=np.float32)
    for number, (row, place, line) in enumerate(zip(rows, places, made)):
        if line is not None:
            pixels = line[0][::-1] if row.is_backwards else line[0]
            net[number, place:place + len(pixels)] = pixels
    seen = np.flatnonzero(~np.isnan(net).all(axis=(0, 2)))
    return net[:, :seen[-1] + 1] if len(seen) else net


def same_masses(counts, found, masses):
    """The counts at the masses of the first line; not a number for a mass that a line does not have."""
    if len(found) == len(masses) and np.allclose(found, masses, atol=SAME_PEAK):
        return counts
    places = np.array([np.argmin(np.abs(found - mass)) for mass in masses])
    taken = counts[:, places].astype(float)
    taken[:, np.abs(found[places] - masses) > SAME_PEAK] = np.nan
    return taken


def isotopes_at(masses):
    """The isotope of each measured mass: the one with the highest abundance.

    A noble gas is only taken when no other element has the mass, because it
    comes with the plasma gas.

    Args:
        masses (Iterable[float]): The measured masses.

    Returns:
        dict[str, int]: The place of the mass by isotope, such as ``"56Fe"``.
    """
    whole = {}
    for element in element_data():
        if not is_natural(element["symbol"]):
            continue
        for isotope in element.get("isotopes") or ():
            if isinstance(isotope, dict) and isotope.get("abundance"):
                whole.setdefault(round(isotope["mass"]), []).append(
                    (element["symbol"] not in NOBLE_GASES, isotope["abundance"], isotope["mass"], element["symbol"]))
    found = {}
    for place, mass in enumerate(masses):
        near = [one for one in whole.get(round(float(mass)), ()) if abs(one[2] - mass) < 0.5]
        if near:
            _, _, exact, symbol = max(near)
            found[f"{round(exact)}{symbol}"] = place
    return found


def one_each(isotopes, preferred):
    """One isotope for each element, chosen as in the periodic table.

    Args:
        isotopes (dict[str, int]): From :func:`isotopes_at`.
        preferred (dict[str, str]): For each element its isotope with little interference and much abundance.

    Returns:
        dict[str, int]: That isotope of each element, or the most abundant one that was measured.
    """
    best = {}
    for element in element_data():
        symbol = element["symbol"]
        names = {f"{round(one['mass'])}{symbol}": one.get("abundance") or 0
                 for one in element.get("isotopes") or () if isinstance(one, dict)}
        measured = [name for name in names if name in isotopes]
        if measured:
            best[max(measured, key=lambda name: (name == preferred.get(symbol), names[name]))] = symbol
    return {name: place for name, place in isotopes.items() if name in best}


def spread_of(values):
    """How much the pixels differ, as relative standard deviation in %; None without a mean above 0."""
    values = np.asarray(values)[np.isfinite(values)]
    mean = values.mean() if values.size else 0
    return float(100 * values.std(ddof=1) / mean) if values.size > 1 and mean > 0 else None
