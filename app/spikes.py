"""Spikes of the background in the samples of a project, and letting the detection follow them.

What a spike is and how it is found is in :mod:`core.checks.spikes`.
"""
from __future__ import annotations

from app import detection
from app.drift import DriftSearch, SampleSignals
from core.checks.spikes import find_spikes, moments_of, points_in_piece

SHORT_S = 1.5
"""A moving window for the whole run that is not longer than this follows most spikes too."""


class SpikeSearch(DriftSearch):
    """Finds the spikes in runs, and remembers them while the data stay the same."""

    @staticmethod
    def _look(source, run, names, clock):
        """The moments with spikes of a run; None when a signal is gone."""
        points, spikes = points_in_piece(clock[1]), {}
        for name in names:
            signal = source.signal(run, name)
            if signal is None:
                return None
            spikes[name] = find_spikes(signal, points)
            yield None
        return moments_of(spikes, lambda name: source.signal(run, name), clock, points)


def measured(window, sample, moments):
    """The moments with the isotopes that the user still measures.

    Args:
        window (MainWindow): Window holding the project.
        sample (str): Name of the sample.
        moments (Iterable[core.checks.spikes.Moment]): What was found in it.

    Returns:
        list[tuple[Moment, list[tuple[str, float]]]]: Each moment with its
        isotopes and how far they go, the clearest first.
    """
    names = {isotope.name for isotope in detection.included(window, sample)}
    kept = ((moment, [(name, change) for name, change in moment.changes if name in names]) for moment in moments)
    return [(moment, isotopes) for moment, isotopes in kept if isotopes]


def window_seconds(window, sample):
    """The short moving window that follows a spike.

    Args:
        window (MainWindow): Window holding the project.
        sample (str): Name of the sample.

    Returns:
        tuple[int, float]: Its points and its seconds.
    """
    step = SampleSignals(window).clock(sample)[1]
    points = points_in_piece(step)
    return points, points * step


def _is_short(own, step):
    return bool(own.get("use_window_size")) and own.get("window_size", 5000) * step <= SHORT_S


def not_followed(window, sample, names):
    """The isotopes whose detection does not follow their spikes yet.

    Args:
        window (MainWindow): Window holding the project.
        sample (str): Name of the sample.
        names (Iterable[str]): Those with spikes.

    Returns:
        list[str]: Some of them.
    """
    settings, step = window.sample_parameters.get(sample) or {}, SampleSignals(window).clock(sample)[1]
    return [name for name in names if not (own := settings.get(name) or {}).get("spike_window") and not _is_short(own, step)]


def follow(window, sample, names, on=True):
    """Let the detection follow the spikes of a sample, or stop it.

    The isotopes wait for a new detection after that.

    Args:
        window (MainWindow): Window holding the project.
        sample (str): Name of the sample.
        names (Iterable[str]): Those with spikes.
        on (bool): False to use the background of the run in spikes too.

    Returns:
        list[str]: The isotopes that changed.
    """
    settings, step = window.sample_parameters.get(sample) or {}, SampleSignals(window).clock(sample)[1]
    changed = []
    for name in not_followed(window, sample, names) if on else names:
        values = {"spike_window": points_in_piece(step) if on else 0}
        if not on and _is_short(settings.get(name) or {}, step):
            values["use_window_size"] = False
        if detection.change_settings(window, sample, name, values):
            changed.append(name)
    return changed
