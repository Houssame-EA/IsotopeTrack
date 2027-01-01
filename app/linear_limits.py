"""The highest counts that the detector still counts well, for the isotopes of a project.

Each element finds its limit in each sample by itself, from its isotopes, see
:mod:`core.checks.linear_range`. The rarer isotopes do not have to be selected:
they are taken from this session or from the project file. That can take a
moment, so it is done in threads that use nothing of the window.
"""
from __future__ import annotations

import logging
import time
import weakref
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache, partial

import numpy as np

from app.sample_info import blanking
from app.signals import used_signal
from core.checks.linear_range import (
    find_linear_range,
    isotopes_to_compare,
    usable_isotopes,
)
from core.detection.exclusions import regions_of
from core.model import Isotope, isotope_at, kept
from loading.tofwerk_tuning import near_notch
from save_export.isotope_reserve import read_reserve_channels
from utils.interference_detection import default_elements, isotope_table

_itk_log = logging.getLogger("IsotopeTrack.app.linear_limits")

SAME_CHANNEL = 0.3
"""Largest difference between the mass of an isotope and that of its signal, in u."""

LEAST_HEIGHT = 100.0
"""Counts that the particles of an isotope have to reach before its limit is looked for."""

LEAST_PARTICLES = 3
"""Particles that have to do so."""

UNKNOWN_LIMIT = 500.0
"""Counts that are high while no limit of a project is known."""

WAITING = object()
"""What a search gives while its threads still work."""

SAME_POINTS = 300


@lru_cache(maxsize=1)
def _usable():
    """dict[str, list[tuple[float, float, float]]]: The isotopes that can be compared, by element symbol."""
    return usable_isotopes(isotope_table(default_elements()))


def _measure(signals, project, sample, stored, masses, natural, dwell):
    """Read what is stored in the project file, and look for the limit. Runs in a thread."""
    if stored:
        signals = {**signals, **{mass: np.asarray(signal) for mass, signal in zip(
            stored, _read(project, sample, list(stored.values())))}}
    own, *others = (signals[mass] for mass in masses)
    if any(len(other) != len(own) for other in others):
        return None
    return find_linear_range(own, others, masses[0], masses[1:], natural, dwell)


def _read(project, sample, channels):
    found = read_reserve_channels(project, sample, channels)
    return [found[float(channel)] for channel in channels]


class LinearLimits:
    """The limits that were found in the samples of a window, kept until its signals change.

    Args:
        window (MainWindow): The window; held weakly.

    Attributes:
        looked (callable | None): Called with the names of the samples whose
            limits were looked for, at the end of a search.
    """

    def __init__(self, window):
        self._window = weakref.ref(window)
        self._known, self._looks = {}, {}
        self.looked = None

    def forget(self):
        """Forget every limit, such as when the project is closed."""
        self._known.clear()
        self._looks.clear()

    def _sources(self, sample, symbol):
        """Where the isotopes to compare are.

        Returns:
            tuple[list[float], float | None, dict[float, tuple], dict[float, float]]:
            Their masses, the most abundant first; the natural ratio of the
            rarer ones over it, None when the notch filter of a TOFWERK
            instrument weakens one of them; the name of those in memory, with
            the signals it is among; the channels of those in the project
            file. No masses when the sample has too few.
        """
        window = self._window()
        held = [signals.get(sample) or {} for signals in (
            window.data_by_sample, getattr(window, "session_reserve", None) or {})]
        stored = (getattr(window, "sample_reserve_masses", None) or {}).get(sample) or []
        if not getattr(window, "_project_filepath", None):
            stored = []
        found, memory, files = [], {}, {}
        for isotope in _usable().get(symbol, ()):
            mass = isotope[0]
            for signals in held:
                name = isotope_at(mass, signals, SAME_CHANNEL)
                if name is not None:
                    memory[mass] = name, signals
                    break
            else:
                channel = min(stored, key=lambda one: abs(float(one) - mass), default=None)
                if channel is None or abs(float(channel) - mass) > SAME_CHANNEL:
                    continue
                files[mass] = channel
            found.append(isotope)
        masses, natural = isotopes_to_compare(found)
        notches = (blanking(window.samples.get(sample)) or {}).get("notches") or ()
        if any(near_notch(mass, notches) for mass in masses):
            natural = None
        return (masses, natural, {mass: memory[mass] for mass in masses if mass in memory},
                {mass: files[mass] for mass in masses if mass in files})

    def _look_of(self, sample, name, signals):
        """What tells whether a signal is another one; it is read once, as long as it stays the same."""
        window, same = self._window(), kept(signals, name)
        regions = repr(regions_of(window._exclusion_regions_by_sample.get(sample), name))
        seen, before, look = self._looks.get((sample, name), (lambda: None, None, None))
        if seen() is not same or before != regions:
            signal = used_signal(window, sample, name, signals[name])
            look = (len(signal), float(np.nansum(signal[:SAME_POINTS])),
                    int(np.isnan(signal[::max(len(signal) // 1000, 1)]).sum()))
            self._looks[sample, name] = weakref.ref(same), regions, look
        return look

    def _state(self, sample, masses, memory, files):
        """What a limit depends on."""
        starts = tuple((mass, *self._look_of(sample, *found)) for mass, found in memory.items())
        window = self._window()
        return (tuple(masses), starts, tuple(files.items()), window._project_filepath if files else None,
                window.sample_dwell_times.get(sample))

    def _job(self, sample, symbol):
        """What to do for a limit that is not known.

        Returns:
            tuple[tuple, callable] | None: The state that the result is kept
            for, and what a thread runs; None when the limit is known, or
            cannot be found.
        """
        masses, natural, memory, files = self._sources(sample, symbol)
        state = self._state(sample, masses, memory, files)
        if self._known.get((sample, symbol), (None,))[0] == state:
            return None
        if not masses:
            self._known[sample, symbol] = state, None
            return None
        signals = {mass: used_signal(self._window(), sample, name, held[name]) for mass, (name, held) in memory.items()}
        return state, partial(_measure, signals, self._window()._project_filepath, sample, files,
                              masses, natural, self._window().sample_dwell_times.get(sample))

    def _keep(self, sample, symbol, state, job):
        try:
            found = job()
        except Exception:
            _itk_log.exception("Could not look for the linear range of %s in %s", symbol, sample)
            found = None
        self._known[sample, symbol] = state, found

    def known(self, sample, symbol):
        """The linear range of an element in a sample, as far as it was looked for.

        Args:
            sample (str): Name of the sample.
            symbol (str): Element symbol.

        Returns:
            LinearRange | None: None when it was not found, or not looked for.
        """
        return self._known.get((sample, symbol), (None, None))[1]

    def found(self, sample):
        """The linear ranges that a sample shows by itself.

        Args:
            sample (str): Name of the sample.

        Returns:
            dict[str, LinearRange]: By element symbol.
        """
        return {symbol: found for (one, symbol), (_, found) in self._known.items() if one == sample and found is not None}

    def elsewhere(self, sample, isotope):
        """The limit of an isotope in the other samples.

        Args:
            sample (str): The sample to leave out.
            isotope (Isotope): The isotope.

        Returns:
            float | None: The middle one, in counts per point; None when no
            other sample shows it.
        """
        limits = [found.limit_at(isotope.mass) for (other, symbol), (_, found) in self._known.items()
                  if found is not None and symbol == isotope.element and other != sample]
        return float(np.median(limits)) if limits else None

    def why_not(self, sample, symbol):
        """Why the limit of an element cannot be found in a sample.

        Args:
            sample (str): Name of the sample.
            symbol (str): Element symbol.

        Returns:
            str: A sentence for the user.
        """
        natural = _usable().get(symbol, ())
        if len(natural) < 2:
            return f"{symbol} has only one isotope to use, so its limit cannot be measured."
        if not isotopes_to_compare(natural)[0]:
            return f"The isotopes of {symbol} are too much alike to compare them."
        if not self._sources(sample, symbol)[0]:
            return f"No rarer isotope of {symbol} was measured to compare with."
        return "Too few large particles show where the limit is."

    def likely(self, sample, isotope):
        """About where the limit of an isotope may be, to decide whether its particles are worth a look.

        It is never used as a limit.

        Args:
            sample (str): Name of the sample.
            isotope (Isotope): The isotope.

        Returns:
            float: Counts per point, from the element with the closest mass
            whose limit is known in the sample, or else in the project.
        """
        known = {key: found for key, (_, found) in self._known.items() if found is not None}
        close = [found for key, found in known.items() if key[0] == sample] or list(known.values())
        if not close:
            return UNKNOWN_LIMIT
        return min(close, key=lambda found: abs(found.mass - isotope.mass)).limit_at(isotope.mass)

    def can_compare(self, isotope):
        """Whether an isotope is hardly shared with another element, so that its particles are its own.

        Args:
            isotope (Isotope): The isotope.
        """
        return any(abs(one[0] - isotope.mass) < SAME_CHANNEL for one in _usable().get(isotope.element, ()))

    def elements(self, sample):
        """The elements with particles that are high enough to look for a limit.

        Args:
            sample (str): Name of the sample.

        Returns:
            list[str]: Their symbols.
        """
        window = self._window()
        kept = window.sample_detected_peaks.get(sample) or {}
        taken = window.saturation_filtered_peaks.get(sample) or {}
        found = {}
        for name in kept:
            symbol = Isotope.named(name).element
            if symbol not in found and is_high(list(kept[name] or ()) + list(taken.get(name) or ())):
                found[symbol] = True
        return list(found)

    def search(self, samples=None, threads=1):
        """Look for the limits of samples, in small steps so that the window can be kept alive.

        The sample that is open always comes next.

        Args:
            samples (Iterable[str] | None): Their names; all that have
                particles when None.
            threads (int): How many limits are looked for at the same time.

        Yields:
            str | object | None: A sample when it is done, :data:`WAITING`
            while the threads work, and None after a step here.
        """
        window = self._window()
        todo = [sample for sample in (window.sample_detected_peaks if samples is None else samples)]
        if samples is None:
            for gone in {sample for sample, _ in self._known}.difference(window.data_by_sample):
                for key in [key for key in self._known if key[0] == gone]:
                    del self._known[key]
        pool = ThreadPoolExecutor(max_workers=threads)
        running, done = deque(), []

        def finish(sample, symbol, state, job):
            while not job.done():
                yield WAITING
            if self._window() is not None and sample in window.data_by_sample:
                self._keep(sample, symbol, state, job.result)

        try:
            while todo:
                sample = window.current_sample if window.current_sample in todo else todo[0]
                todo.remove(sample)
                for symbol in self.elements(sample):
                    work = self._job(sample, symbol) if sample in window.data_by_sample else None
                    if work is not None:
                        running.append((sample, symbol, work[0], pool.submit(work[1])))
                    while len(running) > 2 * threads:
                        yield from finish(*running.popleft())
                    yield None
                while running:
                    yield from finish(*running.popleft())
                done.append(sample)
                yield sample
        finally:
            pool.shutdown(wait=False, cancel_futures=True)
            if self.looked is not None and done and self._window() is not None:
                self.looked(done)

    def look(self, samples, threads=4, alive=None):
        """Look for the limits of samples, and wait for them.

        Args:
            samples (Iterable[str]): Their names.
            threads (int): How many are looked for at the same time.
            alive (callable | None): Called again and again, to keep the
                window drawn.
        """
        for step in self.search(samples, threads):
            if step is WAITING:
                time.sleep(0.002)
            if alive is not None:
                alive()


def is_high(particles):
    """Whether enough particles are high enough to look for a limit.

    Args:
        particles (list[dict]): Those of an isotope.
    """
    count = 0
    for particle in particles:
        if particle and float(particle.get("max_height", 0.0) or 0.0) > LEAST_HEIGHT:
            count += 1
            if count >= LEAST_PARTICLES:
                return True
    return False
