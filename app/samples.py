"""The samples of a project: adding them, giving them their signals, comparing them.

An imported sample is known by its name, its run folder or file, and every mass
that was measured. Its signals follow once the isotopes are chosen, see
:mod:`app.isotopes`.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np

from app import sample_info
from core.model import SAME_MASS, Signals
from core.model.sample import UNSET
from loading.csv.reader import masses_of, setups
from loading.sample_reader import source_is_readable, source_kind

_itk_log = logging.getLogger("IsotopeTrack.app.samples")


@dataclass(frozen=True)
class OtherMasses:
    """How the masses of new samples differ from those of the samples that are open.

    Attributes:
        loaded (tuple[float, float, int]): Lowest, highest and number of masses
            of the samples that are open.
        new (tuple[float, float, int]): The same of the new samples.
        common (int): New masses that the open samples have too.
    """

    loaded: tuple
    new: tuple
    common: int


def kind_of(window):
    """What kind of samples are open: they are all of the same kind.

    Args:
        window (MainWindow): Window holding the project.

    Returns:
        str | None: ``"nu"``, ``"tofwerk"`` or ``"data"``, None without samples.
    """
    for source in window.sample_to_folder_map.values():
        if source:
            return source_kind(source)
    return None


def other_masses(loaded, new):
    """Whether new samples were measured in another mass range than the open ones.

    Args:
        loaded (Iterable[float]): Masses of the samples that are open.
        new (Iterable[float]): Masses of the new samples.

    Returns:
        OtherMasses | None: None when they fit, or when one is not known.
    """
    loaded, new = (np.sort(np.asarray([] if masses is None else [*masses], dtype=float))
                   for masses in (loaded, new))
    if not len(loaded) or not len(new):
        return None
    common = int(np.sum(np.min(np.abs(new[:, None] - loaded[None, :]), axis=1) <= SAME_MASS))
    farthest = max(abs(loaded[0] - new[0]), abs(loaded[-1] - new[-1]))
    if farthest <= 1.0 and common / len(new) >= 0.5:
        return None
    return OtherMasses(*((float(masses[0]), float(masses[-1]), len(masses))
                         for masses in (loaded, new)), common)


def free_name(name, taken):
    """A name that no other sample has.

    Args:
        name (str): Name of a new sample, such as ``"A"``.
        taken (Container[str]): Names of the samples that are there.

    Returns:
        str: The name itself, or with a number such as ``"A (1)"``.
    """
    number, free = 0, name
    while free in taken:
        number += 1
        free = f"{name} ({number})"
    return free


def _add(window, name, path):
    """Add a sample to the project.

    Args:
        window (MainWindow): Window holding the project.
        name (str): Its name; it gets a number when another sample has it.
        path (str): Its run folder or file.

    Returns:
        Sample: The new sample.
    """
    name = free_name(name, window.samples)
    window.sample_to_folder_map[name] = path
    return window.samples[name]


def _measured(window, masses):
    """Add the masses of a sample to those that the isotopes are chosen from."""
    window.all_masses = sorted({*(window.all_masses or ()), *masses})


def add_run(window, found):
    """Add a Nu run or a TOFWERK file to the project.

    Args:
        window (MainWindow): Window holding the project.
        found (dict): What was read, see :func:`loading.sample_reader.scan_samples`.

    Returns:
        str: The name of the sample.
    """
    sample = _add(window, found["name"], found["path"])
    sample_info.keep(sample, found["details"])
    _measured(window, found["details"]["masses"])
    if found["spectrum"]:
        sample.signals.raw_spectrum = found["spectrum"]
    elif found["spectrum_read"]:
        sample.signals.raw_spectrum_missing = True
    return sample.name


def add_data_files(window, config):
    """Add data files to the project.

    A file without a column for an isotope is no sample. One that is in the
    project already is left alone, or only gets its setup when an older version
    did not keep it.

    Args:
        window (MainWindow): Window holding the project.
        config (dict): What the import window gives.

    Returns:
        tuple[list[str], list[str]]: The names of the samples that can be read
        now, and of those that were left alone.
    """
    there = {Path(path): name for name, path in window.sample_to_folder_map.items() if path}
    ready, known = [], []
    for path, setup in setups(config).items():
        masses = masses_of(setup)
        name = there.get(Path(path))
        if name is not None and window.samples[name].info.setup:
            known.append(name)
        elif masses:
            sample = _add(window, Path(path).stem, path) if name is None else window.samples[name]
            sample.info.setup, sample.info.masses = setup, masses
            _measured(window, masses)
            ready.append(sample.name)
    return ready, known


def take_waiting_files(window, project):
    """Take over the data files that wait for their isotopes in an older project.

    Up to version 1.15 the setup of data files was only kept until all of them
    were read. Text and Excel files never got that far, so that their setup is
    still there, and their isotopes can be read again.

    Args:
        window (MainWindow): Window that was just given a project.
        project (dict): What the project holds.
    """
    config = project.get("csv_config")
    if project.get("pending_csv_processing") and config:
        try:
            add_data_files(window, config)
        except (KeyError, TypeError, ValueError):
            _itk_log.exception("Could not take over the data files of the project")


def fill(window, name, signals, run_info=None, time=None, analysed=None):
    """Give a sample signals that were read.

    What is known about the run is only kept when nothing was known before.

    Args:
        window (MainWindow): Window holding the project.
        name (str): Name of the sample.
        signals (dict[str, np.ndarray]): The signal of each isotope.
        run_info (dict | None): What is known about the run.
        time (np.ndarray | None): Time of each point, for the first signals.
        analysed (str | None): Date and time of the analysis.
    """
    sample = window.samples[name]
    if sample.signals.channels is UNSET:
        sample.signals.channels = Signals(signals)
        sample.signals.time = time.copy()
    else:
        sample.signals.channels.update(signals)
    info = sample.info
    if run_info and info.run_info is UNSET:
        info.run_info = run_info.copy()
    if run_info and info.dwell_time_ms is UNSET and (dwell := _dwell_time(run_info)) is not None:
        info.dwell_time_ms = dwell
    if analysed and info.analysis_date is UNSET:
        info.analysis_date = _date(analysed)


def _dwell_time(run_info):
    """The time of one point in milliseconds, None when the run does not tell it."""
    if "DwellTimeMs" in run_info:
        return run_info["DwellTimeMs"]
    if "SegmentInfo" not in run_info:
        return None
    accumulations = run_info["NumAccumulations1"] * run_info["NumAccumulations2"]
    return run_info["SegmentInfo"][0]["AcquisitionPeriodNs"] * 1e-9 * accumulations * 1000


def complete_dwell_times(window):
    """Work out the dwell time of samples that do not tell it, from the time of their points.

    Projects of TOFWERK runs did not save it at first. Without it the limit of
    the detector was looked for as in very short points, and came out too high.

    Args:
        window (MainWindow): Window holding the project.
    """
    for sample in window.samples.values():
        time = sample.signals.time
        if not sample.info.dwell_time_ms and time is not UNSET and time is not None and len(time) > 1:
            sample.info.dwell_time_ms = 1000 * float(time[-1] - time[0]) / (len(time) - 1)


def _date(analysed):
    """A date the way it is shown.

    Args:
        analysed (str): Such as ``"2026-12-01T10:00:00Z"``.

    Returns:
        dict[str, str]: Its ``date`` and ``time``, and the text itself as ``raw``.
    """
    try:
        moment = datetime.fromisoformat(analysed.replace("Z", "+00:00"))
    except ValueError:
        _itk_log.warning("The date of the analysis is not readable: %s", analysed)
        return {"date": analysed, "time": "", "raw": analysed}
    return {"date": moment.strftime("%Y-%m-%d"), "time": moment.strftime("%H:%M:%S"), "raw": analysed}


def out_of_reach(sources):
    """The samples whose run folder or file cannot be read now.

    A drive that is gone can take seconds to answer.

    Args:
        sources (dict[str, str]): Path of each sample.

    Returns:
        dict[str, str]: Those that cannot be read.
    """
    return {name: path for name, path in sources.items() if not source_is_readable(path)}
