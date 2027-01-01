"""Slow drift of the background in the samples of a project, and letting the detection follow it.

What drift is and how it is found is in :mod:`core.checks.drift`. The detection
follows a drift when the window of its background is short enough; then nothing
has to be said about it any more.
"""
from __future__ import annotations

import numpy as np

from app import detection
from app.signals import used_signal
from core.checks.drift import WINDOW_S, Levels, background_levels, find_drift, points_in_piece
from core.model import kept, start_of

LEAST_WINDOW = 50
"""Points of the shortest window that is set."""

SAME_POINTS = 300
"""Points at the start of a signal that tell whether it is still the same one."""


def points_in(seconds, step):
    """The points of a moving window, as a number that can be read, such as 50,000 instead of 49,999.

    Args:
        seconds (float): Its length.
        step (float): Time from one point to the next, in seconds.
    """
    return int(float(f"{seconds / step:.2g}"))


def _step(window, sample):
    """Seconds from one point of a sample to the next, None when it has no time axis."""
    time = window.time_array_by_sample.get(sample)
    if time is None or len(time) < 2:
        return None
    return float(time[-1] - time[0]) / (len(time) - 1) or None


class SampleSignals:
    """The signals of a project that :class:`DriftSearch` looks at.

    The runs of a calibration are looked at with a class of the same methods,
    see :class:`calibration_methods.run_warnings.RunSignals`.

    Args:
        window (MainWindow): Window holding the project; it should not be kept.
    """

    def __init__(self, window):
        self._window = window

    def runs(self):
        """list[str]: Every sample."""
        return list(self._window.data_by_sample)

    def first(self):
        """str | None: The one to look at next, when it is still waiting."""
        return self._window.current_sample

    def isotopes(self, sample):
        """list[str]: The isotopes to look at in a sample."""
        return [isotope.name for isotope in detection.included(self._window, sample)]

    def clock(self, sample):
        """tuple[float, float] | None: Time of the first point, and from one point to the next, in seconds."""
        step = _step(self._window, sample)
        return None if step is None else (float(self._window.time_array_by_sample[sample][0]), step)

    def regions(self, sample):
        """list[dict]: The time ranges that are left out."""
        return self._window._exclusion_regions_by_sample.get(sample) or ()

    def signal(self, sample, name, used=True):
        """The counts of an isotope.

        Args:
            sample (str): Name of the sample.
            name (str): Name of the isotope.
            used (bool): With NaN at the times that are left out.

        Returns:
            np.ndarray | None: None when the sample or the isotope is gone.
        """
        signal = (self._window.data_by_sample.get(sample) or {}).get(name)
        return signal if signal is None or not used else used_signal(self._window, sample, name, signal)

    def beginning(self, sample, name, points):
        """What tells quickly whether a signal is still the same.

        Args:
            sample (str): Name of the sample.
            name (str): Name of the isotope.
            points (int): How many points to look at.

        Returns:
            tuple[int, np.ndarray] | None: Its length and its first points,
            None when the sample or the isotope is gone.
        """
        signals = self._window.data_by_sample.get(sample) or {}
        return (len(kept(signals, name)), start_of(signals, name, points)) if name in signals else None


class DriftSearch:
    """Finds the drift in runs, and remembers it while the data stay the same."""

    def __init__(self):
        self._known = {}

    @staticmethod
    def _state(source, run, names, clock):
        """What the result for a run depends on, None when a signal is gone."""
        found = [source.beginning(run, name, SAME_POINTS) for name in names]
        if None in found:
            return None
        starts = tuple(float(np.nansum(first)) for _, first in found)
        return tuple(names), found[0][0], clock, starts, str(sorted(map(str, source.regions(run))))

    def run(self, source):
        """Look at every run, in small steps so that the window can be kept alive.

        The one that is open always comes next.

        Args:
            source (SampleSignals): Where the signals are.

        Yields:
            tuple[object, list[core.checks.drift.Drift]] | None: A run with its
            drifts when it is done; None after each isotope.
        """
        waiting = source.runs()
        for gone in set(self._known) - set(waiting):
            del self._known[gone]
        while waiting:
            run = source.first()
            run = run if run in waiting else waiting[0]
            waiting.remove(run)
            names, clock = source.isotopes(run), source.clock(run)
            state = self._state(source, run, names, clock) if names and clock else None
            if state is None:
                continue
            if self._known.get(run, (None,))[0] != state:
                found = yield from self._look(source, run, names, clock)
                if found is None:
                    continue
                self._known[run] = state, found
            yield run, self._known[run][1]

    @staticmethod
    def _look(source, run, names, clock):
        """The drifts of a run, one isotope after the other; None when a signal is gone."""
        (begin, step), rows = clock, []
        points = points_in_piece(step)
        for name in names:
            signal = source.signal(run, name)
            if signal is None:
                return None
            rows.append(background_levels(signal, points))
            yield None
        if len(set(map(len, rows))) > 1:
            return None
        return find_drift(Levels(tuple(names), np.stack(rows), points * step, begin))

    def forget(self):
        """Forget every run, such as when the project is closed."""
        self._known.clear()


def measured(window, sample, drift):
    """The isotopes of a drift that the user still measures.

    Args:
        window (MainWindow): Window holding the project.
        sample (str): Name of the sample.
        drift (core.checks.drift.Drift): The drift.

    Returns:
        list[tuple[str, float]]: Name and change of each, the clearest first.
    """
    names = {isotope.name for isotope in detection.included(window, sample)}
    return [(name, change) for name, change in drift.changes if name in names]


def not_followed(window, sample, drift):
    """The isotopes whose detection does not follow a drift yet.

    Args:
        window (MainWindow): Window holding the project.
        sample (str): Name of the sample.
        drift (core.checks.drift.Drift): The drift.

    Returns:
        list[str]: Their names.
    """
    step = _step(window, sample)
    settings = window.sample_parameters.get(sample) or {}

    def follows(name):
        own = settings.get(name) or {}
        return own.get("use_window_size") and own.get("window_size", 5000) * step <= 1.5 * WINDOW_S

    return [name for name, _ in measured(window, sample, drift) if not follows(name)] if step else []


def window_points(window, sample):
    """Points of the moving window that follows a drift.

    Args:
        window (MainWindow): Window holding the project.
        sample (str): Name of the sample.

    Returns:
        int: The Window Size to set.
    """
    return max(points_in(WINDOW_S, _step(window, sample)), LEAST_WINDOW)


def follow(window, sample, drift):
    """Let the detection of a sample follow a drift, by a moving window for the background.

    The isotopes wait for a new detection after that.

    Args:
        window (MainWindow): Window holding the project.
        sample (str): Name of the sample.
        drift (core.checks.drift.Drift): The drift.

    Returns:
        dict[str, dict]: What the settings of the changed isotopes were, for
        :func:`stop_following`.
    """
    points, before = window_points(window, sample), {}
    for name in not_followed(window, sample, drift):
        own = window.sample_parameters[sample].get(name) or {}
        before[name] = {"use_window_size": bool(own.get("use_window_size")),
                        "window_size": own.get("window_size", 5000)}
        detection.change_settings(window, sample, name, {"use_window_size": True, "window_size": points})
    return before


def stop_following(window, sample, drift, before):
    """Take the moving window of a drift away again.

    Args:
        window (MainWindow): Window holding the project.
        sample (str): Name of the sample.
        drift (core.checks.drift.Drift): The drift.
        before (dict[str, dict]): What :func:`follow` returned. The window of
            an isotope that is not in it is switched off.
    """
    for name, _ in measured(window, sample, drift):
        detection.change_settings(window, sample, name, before.get(name) or {"use_window_size": False})
