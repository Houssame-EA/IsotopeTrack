"""The runs of a Transport Rate window: its particle samples and its ionic standards.

They are chosen, found and read here, in the same way as the samples of the
main window. Of each run only the signal of the chosen isotope is kept.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QProgressDialog

from app.samples import free_name
from core.detection.exclusions import excluded_time
from core.model import MassRules
from loading.csv import show_csv_structure_dialog
from loading.csv.reader import masses_of, setups
from loading.sample_reader import Job, read_samples, scan_samples, source_kind
from save_export.te_store import read_te_channel
from ui.busy_lock import busy_while
from ui.dialogs import open_data
from ui.native_picker import run_native_import
from ui.progress import run_in_background

_itk_log = logging.getLogger("IsotopeTrack.calibration_methods.te_runs")


@dataclass(eq=False)
class Run:
    """A particle sample or an ionic standard.

    Attributes:
        path (str): Its run folder or file.
        name (str): Name of the sample; each run of a list has another one.
        kind (str): ``"nu"``, ``"tofwerk"`` or ``"data"``.
        masses (list[float]): Every mass that was measured.
        setup (dict | None): How a data file is read, see :mod:`loading.csv.reader`.
        info (dict): What is known about the run once it was read.
        stored (dict | None): Where its signal is in the open project.
        rules (MassRules): Which measured mass each isotope takes.
        error (str): Why there is no signal; empty when there is one, or when
            no isotope was chosen yet.
        signal (np.ndarray | None): Counts of the chosen isotope.
        time (np.ndarray | None): Time of each point since the start, in seconds.
        dwell (float): Time of one point, in seconds.
        regions (list[dict]): The time ranges that are left out, see
            :mod:`core.detection.exclusions`.
        diameter (float | None): Diameter of its particles in nm, None until
            the user types one.
        density (float | None): Their density in g/cm³, None for that of the
            element.
        found (dict | None): What was detected, see
            :func:`calibration_methods.te_detection.detect_sample`.
    """

    path: str
    name: str
    kind: str
    masses: list = field(default_factory=list)
    setup: dict | None = None
    info: dict = field(default_factory=dict)
    stored: dict | None = None
    rules: MassRules = MassRules()
    error: str = ""
    signal: np.ndarray | None = None
    time: np.ndarray | None = None
    dwell: float = 0.0
    regions: list = field(default_factory=list)
    diameter: float | None = None
    density: float | None = None
    found: dict | None = None

    @property
    def duration(self):
        """float: How long it was measured, in seconds."""
        return 0.0 if self.time is None else float(self.time[-1]) + self.dwell

    @property
    def left_out(self):
        """float: How much of that time is left out, in seconds."""
        return excluded_time(self.regions, 0.0, self.duration)

    @property
    def particles(self):
        """list[dict]: The particles that were detected."""
        return self.found["particles"] if self.found else []


def choose_runs(window, title, add):
    """Let the user choose run folders, data files or TOFWERK files.

    Args:
        window (QWidget): The window that asks.
        title (str): Title of the panel of macOS.
        add (callable): Called with the paths, which are all of the same kind.
    """
    if run_native_import(window, dict.fromkeys(("nu", "csv", "tofwerk"), add), title=title):
        return
    paths = open_data.choose_paths(window)
    if paths:
        add(paths)


def add_runs(window, runs, paths, isotope=None, project=None):
    """Add runs to a list, with their signals when the isotope is chosen already.

    Args:
        window (QWidget): The window that shows the progress and the problems.
        runs (dict[str, Run]): The list, by path. The new ones are added to it.
        paths (list[str]): Run folders or files, all of the same kind. Those
            that are in the list already are left alone.
        isotope (Isotope | None): The chosen isotope.
        project (str | None): The open project.

    Returns:
        list[Run]: The new runs, none when the user changed their mind.
    """
    paths = [path for path in dict.fromkeys(paths) if path not in runs]
    if not paths:
        return []
    kind = source_kind(paths[0])
    if kind == "data":
        config = show_csv_structure_dialog(paths, window)
        new, problems = _data_files(config) if config else ([], [])
    else:
        new, problems = _find(window, paths, kind)
    for run in new:
        run.name = free_name(run.name, {other.name for other in runs.values()})
        runs[run.path] = run
    if problems:
        open_data.show_not_read(window, problems)
    if new and isotope is not None:
        read_signals(window, new, isotope, project)
    return new


def _data_files(config):
    """The data files of an import, and those without a column for an isotope."""
    new, problems = [], []
    for path, setup in setups(config).items():
        masses = masses_of(setup)
        if masses:
            new.append(Run(path, Path(path).stem, "data", masses, setup))
        else:
            problems.append((path, "None of its columns is an isotope."))
    return new, problems


@busy_while("Reading calibration files", own_progress=True, delay=0.4)
def _find(window, paths, kind):
    """The runs at some paths with their names and masses, and those that cannot be read."""
    new, problems = [], []
    for path in each_with_progress(window, paths, "Checking", lambda path: Path(path).name):
        try:
            found = run_in_background(next, scan_samples([path], kind, lambda index: None, True))
            if found["details"] is None:
                raise found["error"] or ValueError("It has no run.info file.")
        except Exception as error:
            _itk_log.warning("Could not read %s: %s", path, error)
            problems.append((path, error))
        else:
            new.append(Run(path, found["name"], kind, found["details"]["masses"]))
    return (new, problems) if len(new) + len(problems) == len(paths) else ([], [])


def mass_rules_of(window):
    """Which measured mass each isotope takes, as the main window above a calibration window says."""
    while window is not None and not hasattr(window, "mass_rules"):
        window = window.parentWidget()
    return MassRules() if window is None else window.mass_rules


@busy_while("Reading calibration files", own_progress=True, delay=0.4)
def read_signals(window, runs, isotope, project=None):
    """Read the signal of an isotope from runs. What they had before is dropped.

    Args:
        window (QWidget): The window that shows the progress and the problems.
        runs (list[Run]): The runs.
        isotope (Isotope): The isotope.
        project (str | None): The open project, which may have the signals.
    """
    rules = mass_rules_of(window)
    for run in runs:
        run.rules = rules
        run.signal = run.time = run.found = None
        run.error = "Reading it was cancelled."
    problems = []
    for run in each_with_progress(window, runs, "Reading"):
        try:
            run.signal, run.time, run.info = run_in_background(_signal_of, run, isotope, project)
        except Exception as error:
            _itk_log.warning("Could not read %s from %s: %s", isotope.name, run.path, error)
            run.error = str(error)
            problems.append((run.name, error))
        else:
            run.error = ""
            run.dwell = _dwell_time(run)
    if problems:
        open_data.show_not_read(window, problems)


def _signal_of(run, isotope, project):
    """The signal of an isotope in a run, its times, and what is known about the run."""
    if project and run.stored:
        try:
            signal, *_ = read_te_channel(project, run.stored, isotope.mass)
            return signal, np.arange(len(signal)) * float(run.stored.get("dwell") or 0.0), run.info
        except (ValueError, KeyError, OSError) as error:
            _itk_log.info("The project has no %s of %s: %s", isotope.name, run.name, error)
    job = Job(run.name, run.path, {isotope.name: isotope.mass}, run.setup, run.rules)
    _, result, error = next(read_samples([job], lambda step: None))
    if error is not None:
        raise error
    signals, info, time, _ = result
    if isotope.name not in signals:
        raise ValueError(f"{isotope.name} was not measured in it.")
    return signals[isotope.name], time - time[0], info


def _dwell_time(run):
    """The time of one point in seconds, as a data file tells it or else from the times."""
    if "DwellTimeMs" in run.info:
        return run.info["DwellTimeMs"] / 1000
    return float(run.time[1] - run.time[0]) if len(run.time) > 1 else 0.0


def each_with_progress(window, items, text, name=lambda run: run.name):
    """Go through runs with a progress window, until the user cancels.

    The progress window stays hidden while the window is filled from a project,
    which has its own progress bar.

    Args:
        window (QWidget): The window that works.
        items (list): What to go through.
        text (str): What is done with each of them, such as ``"Reading"``.
        name (callable): Gives the name of an item.

    Yields:
        One item after the other.
    """
    progress = QProgressDialog(text, "Cancel", 0, len(items), window)
    progress.setWindowModality(Qt.WindowModality.WindowModal)
    progress.setMinimumDuration(2 ** 31 - 1 if getattr(window, "restoring", False) else 500)
    try:
        for number, item in enumerate(items):
            progress.setLabelText(f"{text} {name(item)} ({number + 1} of {len(items)})")
            progress.setValue(number)
            QApplication.processEvents()
            if progress.wasCanceled():
                return
            yield item
    finally:
        progress.close()
        progress.deleteLater()


def arrays_of(runs, isotope):
    """The signals of runs, to store them in a project.

    Args:
        runs (Iterable[Run]): The runs.
        isotope (Isotope | None): The chosen isotope.

    Returns:
        dict: Path -> ``{'channels': {mass: array}, 'time_array': array}``, of
        the runs that have a signal.
    """
    return {run.path: {"channels": {isotope.mass: run.signal}, "time_array": run.time}
            for run in runs if run.signal is not None}


def notes_of(run):
    """What a project keeps of a run besides its signal.

    Version 1.15 reads the same notes, and only uses a run whose ``status`` is
    ``"Loaded"``.

    Args:
        run (Run): The run.

    Returns:
        dict: The notes.
    """
    return {"sample_name": run.name, "status": f"Error: {run.error}" if run.error else "Loaded",
            "is_tofwerk": run.kind == "tofwerk", "masses": [float(mass) for mass in run.masses],
            "setup": run.setup}


def run_from(path, notes, stored, masses=()):
    """A run of a project.

    Args:
        path (str): Its run folder or file.
        notes (dict): What the project keeps of it, see :func:`notes_of`.
        stored (dict | None): Where its signal is in the project.
        masses (Iterable[float]): What was measured, for a project that does
            not tell it for each run.

    Returns:
        Run: The run, without its signal.
    """
    kind = "tofwerk" if notes.get("is_tofwerk") else (
        "data" if notes.get("source_type") == "csv" else source_kind(path))
    return Run(path, notes.get("sample_name") or Path(path).name, kind,
               list(notes.get("masses") or masses), notes.get("setup"),
               notes.get("run_info") or {}, stored)
