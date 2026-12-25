"""The isotopes of a project, and where their signals come from.

The signals of an isotope that is taken out stay in memory, and are saved in
the reserve of the project. So an isotope that is chosen again is looked for in
memory first, then in the reserve, and only then in the runs.
"""
from __future__ import annotations

import logging

from app import detection
from app.samples import SAME_MASS
from core.model import isotopes_of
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

    Isotopes of the same mass, such as 58Fe and 58Ni, have the same signal.

    Args:
        window (MainWindow): Window holding the project, with the new isotopes.
        added (list[Isotope]): Those that were not chosen before.

    Returns:
        dict[str, list[float]]: The masses that are still missing, by sample.
        Those are all chosen isotopes that a sample was measured with and has
        no signal of, or only the new ones when it is not known what was
        measured.
    """
    missing = {}
    for sample in window.samples.values():
        measured, channels = sample.info.masses, sample.signals.channels
        if channels is UNSET:
            wanted = [isotope.mass for isotope in window.isotopes]
        else:
            wanted = [isotope.mass for isotope in (window.isotopes if measured else added)
                      if isotope.mass not in channels]
            for mass, held in match_reserve_masses(channels, wanted).items():
                channels[mass] = channels[held]
            kept = sample.signals.session_reserve or {}
            back = match_reserve_masses(kept, [mass for mass in wanted if mass not in channels])
            channels.update({mass: kept[held] for mass, held in back.items()})
            for held in set(back.values()):
                del kept[held]
            wanted = [mass for mass in wanted if mass not in channels and (
                not measured or any(abs(mass - other) <= SAME_MASS for other in measured))]
        if wanted:
            missing[sample.name] = wanted
    return missing


def in_reserve(window, missing):
    """What the open project has of the missing signals.

    Args:
        window (MainWindow): Window holding the project.
        missing (dict[str, list[float]]): The masses that are missing, by sample.

    Returns:
        dict[str, dict[float, float]]: The mass of the channel that is stored
        for each missing mass, by sample.
    """
    if not window._project_filepath:
        return {}
    found = {name: match_reserve_masses(window.sample_reserve_masses.get(name) or (), masses)
             for name, masses in missing.items() if name in window.data_by_sample}
    return {name: channels for name, channels in found.items() if channels}


def read_reserve(project, stored, report):
    """Read signals from the reserve of a project.

    Args:
        project (str | Path): The project file.
        stored (dict[str, dict[float, float]]): What to read, see :func:`in_reserve`.
        report (callable): Called with the index of the sample that is read next.

    Yields:
        tuple[str, dict[float, np.ndarray]]: Name and signals of each sample. A
        sample whose signals cannot be read has none.
    """
    for index, (name, channels) in enumerate(stored.items()):
        report(index)
        try:
            found = read_reserve_channels(project, name, set(channels.values()))
        except Exception:
            _itk_log.exception("Could not read isotopes of %s from the project", name)
            found = {}
        yield name, {mass: found[held] for mass, held in channels.items() if held in found}


def jobs_for(window, missing):
    """What to read from the runs.

    Args:
        window (MainWindow): Window holding the project.
        missing (dict[str, list[float]]): The masses that are missing, by sample.

    Returns:
        list[Job]: One for each sample of which the run folder or file is known.
    """
    return [Job(name, info.source, masses, info.setup or None) for name, masses in missing.items()
            if (info := window.samples[name].info).source]


def take_out(window, isotopes, progress=lambda done: None):
    """Take isotopes out of every sample, with what was detected of them.

    Args:
        window (MainWindow): Window holding the project.
        isotopes (list[Isotope]): The isotopes.
        progress (callable): Called with the number of samples gone through,
            when their particles have to be put together again.
    """
    for name, channels in window.data_by_sample.items():
        taken = [mass for mass in channels
                 if any(abs(mass - isotope.mass) < 0.001 for isotope in isotopes)]
        if taken:
            window.session_reserve.setdefault(name, {}).update(
                {mass: channels.pop(mass) for mass in taken})
    names = {isotope.name for isotope in isotopes}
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
