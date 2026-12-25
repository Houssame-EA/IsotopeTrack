"""The isotopes of a project, and where their signals come from.

The signals of an isotope that is taken out stay in memory, and are saved in
the reserve of the project. So an isotope that is chosen again is looked for in
memory first, then in the reserve, and only then in the runs.
"""
from __future__ import annotations

import logging

from app import detection
from core.model import SAME_MASS, isotope_at, isotopes_of
from core.model.sample import UNSET
from loading.sample_reader import Job
from save_export.isotope_reserve import match_reserve_masses, read_reserve_channels

_itk_log = logging.getLogger("IsotopeTrack.app.isotopes")


def difference(before, chosen):
    """What changes when other isotopes are chosen.

    Args:
        before (dict[str, list[float]]): Masses of the isotopes until now, by element.
        chosen (dict[str, list[float]]): Those from now on.

    Returns:
        tuple[list[Isotope], list[Isotope]]: The added and the removed ones.
    """
    before, chosen = isotopes_of(before), isotopes_of(chosen)
    return ([isotope for isotope in chosen if isotope not in before],
            [isotope for isotope in before if isotope not in chosen])


def add_from_memory(window, added):
    """Give every sample the signals of new isotopes that are in memory.

    Args:
        window (MainWindow): Window holding the project, with the new isotopes.
        added (list[Isotope]): Those that were not chosen before.

    Returns:
        dict[str, list[Isotope]]: The isotopes that are still missing, by
        sample. Those are all chosen isotopes that a sample was measured with
        and has no signal of, or only the new ones when it is not known what
        was measured.
    """
    missing = {}
    for sample in window.samples.values():
        measured, channels = sample.info.masses, sample.signals.channels
        new = channels is UNSET
        for isotope in window.isotopes if new or measured else added:
            if not new and (isotope.name in channels or _take_from_memory(sample.signals, isotope)):
                continue
            if new or not measured or any(abs(isotope.mass - mass) <= SAME_MASS for mass in measured):
                missing.setdefault(sample.name, []).append(isotope)
    return missing


def _take_from_memory(signals, isotope):
    """Give a sample the signal of an isotope that is in memory.

    Isotopes of the same mass, such as 58Fe and 58Ni, were measured as one
    signal. An isobaric correction is only for one of them.

    Args:
        signals (SampleSignals): The signals of the sample.
        isotope (Isotope): The isotope.

    Returns:
        bool: Whether it was there.
    """
    kept, measured = signals.session_reserve or {}, signals.isobaric_backup or {}
    if isotope.name in kept:
        signals.channels[isotope.name] = kept.pop(isotope.name)
        return True
    for held in (signals.channels, kept):
        same = isotope_at(isotope.mass, held)
        if same is not None:
            signals.channels[isotope.name] = measured.get(same, held[same])
            return True
    return False


def in_reserve(window, missing):
    """What the open project has of the missing signals.

    Args:
        window (MainWindow): Window holding the project.
        missing (dict[str, list[Isotope]]): The isotopes that are missing, by
            sample.

    Returns:
        dict[str, dict[str, float]]: The mass that is stored for each missing
        isotope, by sample.
    """
    found = {}
    for name, isotopes in missing.items():
        if window._project_filepath and name in window.data_by_sample:
            stored = match_reserve_masses(window.sample_reserve_masses.get(name) or (),
                                          [isotope.mass for isotope in isotopes])
            if stored:
                found[name] = {isotope.name: stored[isotope.mass] for isotope in isotopes
                               if isotope.mass in stored}
    return found


def read_reserve(project, stored, report):
    """Read signals from the reserve of a project.

    Args:
        project (str | Path): The project file.
        stored (dict[str, dict[str, float]]): What to read, see :func:`in_reserve`.
        report (callable): Called with the index of the sample that is read next.

    Yields:
        tuple[str, dict[str, np.ndarray]]: Name and signals of each sample. A
        sample whose signals cannot be read has none.
    """
    for index, (name, channels) in enumerate(stored.items()):
        report(index)
        try:
            found = read_reserve_channels(project, name, set(channels.values()))
        except Exception:
            _itk_log.exception("Could not read isotopes of %s from the project", name)
            found = {}
        yield name, {isotope: found[mass] for isotope, mass in channels.items() if mass in found}


def jobs_for(window, missing):
    """What to read from the runs.

    Args:
        window (MainWindow): Window holding the project.
        missing (dict[str, list[Isotope]]): The isotopes that are missing, by
            sample.

    Returns:
        list[Job]: One for each sample of which the run folder or file is known.
    """
    return [Job(name, info.source, {isotope.name: isotope.mass for isotope in isotopes},
                info.setup or None)
            for name, isotopes in missing.items()
            if (info := window.samples[name].info).source]


def take_out(window, isotopes, progress=lambda done: None):
    """Take isotopes out of every sample, with what was detected of them.

    Args:
        window (MainWindow): Window holding the project.
        isotopes (list[Isotope]): The isotopes.
        progress (callable): Called with the number of samples gone through,
            when their particles have to be put together again.
    """
    names = {isotope.name for isotope in isotopes}
    for sample, signals in window.data_by_sample.items():
        taken = [name for name in signals if name in names]
        if taken:
            window.session_reserve.setdefault(sample, {}).update(
                {name: signals.pop(name) for name in taken})
    if any(names & peaks.keys() for peaks in window.sample_detected_peaks.values()):
        detection.drop_isotopes(window, names, progress)


def follow_selection(window, before):
    """Bring the signals in line with the isotopes after an undo step.

    No file is read for it: what was chosen earlier is still in memory.

    Args:
        window (MainWindow): Window holding the project.
        before (dict[str, list[float]]): The isotopes before the step.
    """
    added, removed = difference(before, window.selected_isotopes)
    if added:
        add_from_memory(window, added)
    take_out(window, removed)
