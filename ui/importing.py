"""Importing samples and choosing their isotopes, from the main window.

Here is the order of the steps, with the questions and messages that go with
them. Files are read in the background while the "please wait" card shows. What
is read goes to :mod:`app.samples` and :mod:`app.isotopes`.
"""
from __future__ import annotations

import logging
from pathlib import Path

import shiboken6
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from app import isotope_masses, isotopes, samples
from calibration_methods.te_window import ParticleMethod
from loading.csv import show_csv_structure_dialog
from loading.csv.reader import masses_of
from loading.sample_reader import (
    SampleReader,
    SourceLostError,
    read_samples,
    scan_samples,
    source_kind,
)
from ui.busy_lock import WHILE_LOADING, busy, busy_while, when_free
from ui.dialogs import open_data
from ui.native_picker import run_native_import
from ui.progress import each_in_background, run_in_background

_itk_log = logging.getLogger("IsotopeTrack.ui.importing")

SAMPLES_ARE = {"nu": "folder(s)", "tofwerk": "TOFWERK file(s)", "data": "data file(s)"}
"""How the samples of each kind are called in the status bar."""


class _Closed(Exception):
    """The main window was closed meanwhile."""


def choose_and_import(window):
    """Let the user choose folders or files, and import them.

    On macOS one panel takes folders and files together. Those of another kind
    than the first ones open in a new window.

    Args:
        window (MainWindow): The main window.
    """
    handlers = dict.fromkeys(("nu", "csv", "tofwerk"), window.import_samples)
    if run_native_import(window, handlers, lambda _kind, paths: _open_in_new_window(window, paths)):
        return
    paths = open_data.choose_paths(window)
    if paths:
        window.import_samples(paths)


def import_samples(window, paths):
    """Import samples, then ask for their isotopes.

    Samples that join others get the isotopes that are chosen already.

    Args:
        window (MainWindow): The main window.
        paths (list[str]): Run folders, TOFWERK files or data files, all of the
            same kind.
    """
    try:
        if not paths:
            raise ValueError("No valid data was loaded")
        kind = source_kind(paths[0])
        config = show_csv_structure_dialog(paths, window) if kind == "data" else None
        if kind == "data" and not config:
            return
        with busy(window, "Importing samples", can_close=True):
            new = _add_samples(window, paths, kind, config)
        if not new:
            return
        window.unsaved_changes = True
        window.sample_table.refresh()
        if window.selected_isotopes:
            _read_new_samples(window)
            window.warnings.look()
        window.isotope_chooser.show_after_import()
    except _Closed:
        return
    except Exception as error:
        if not shiboken6.isValid(window):
            return
        window.set_progress(visible=False)
        _itk_log.exception("Could not import the samples")
        QMessageBox.critical(window, "Error", f"Error importing the samples: {error!s}")


def _add_samples(window, paths, kind, config):
    """Add samples to the project, without their signals.

    Args:
        window (MainWindow): The main window.
        paths (list[str]): Run folders or files.
        kind (str): ``"nu"``, ``"tofwerk"`` or ``"data"``.
        config (dict | None): How to read data files.

    Returns:
        list[str]: Names of the new samples, none when the user changed their
        mind.
    """
    text = f"Processing {len(paths)} {SAMPLES_ARE[kind]}"
    window.set_status(text)
    window.logger.info(text)
    if not window.sample_to_folder_map:
        window.all_masses = None
    elif not _may_join(window, paths, kind, config):
        return []
    window.set_progress(0, visible=True)
    if kind == "data":
        new, known = samples.add_data_files(window, config)
        problems = [(name, "It is open already. Remove it first to import it in another way.")
                    for name in known]
    else:
        new, problems = _scan(window, paths, kind)
    window.set_progress(100, visible=False)
    window.set_status(f"Successfully loaded {len(new)} {SAMPLES_ARE[kind]}")
    if problems:
        open_data.show_not_read(window, problems)
    elif not new:
        raise ValueError("No valid data was loaded")
    return new


def _may_join(window, paths, kind, config):
    """Whether new samples can join the open ones, or else ask the user what to do.

    Returns:
        bool: False when they do not join: they open in another window, or the
        user changed their mind.
    """
    loaded = samples.kind_of(window)
    if loaded not in (None, kind):
        if open_data.ask_for_new_window(window, loaded, kind):
            _open_in_new_window(window, paths)
        return False
    if config:
        masses = {mass for file in config["files"] for mass in masses_of(file)}
    else:
        masses = _first_masses(paths)
    _stop_when_closed(window)
    other = samples.other_masses(window.all_masses, masses)
    answer = "add" if other is None else open_data.ask_about_masses(window, other)
    if answer == "window":
        _open_in_new_window(window, paths)
    return answer == "add"


def _first_masses(paths):
    """The masses of the first sample that can be read, None when none can."""
    for path in paths:
        masses = run_in_background(SampleReader.get_masses_only, str(path))
        if masses is not None and len(masses):
            return masses
    return None


def _open_in_new_window(window, paths):
    """Import samples in a window of their own."""
    other = window.open_new_window()
    QTimer.singleShot(150, other, lambda: other.import_samples(paths))
    window.status_label.setText("Opened files in a new window")


def _scan(window, paths, kind):
    """Read name, masses and spectrum of new samples, and add them to the project.

    Args:
        window (MainWindow): The main window.
        paths (list[str]): Run folders or TOFWERK files.
        kind (str): ``"nu"`` or ``"tofwerk"``.

    Returns:
        tuple[list[str], list[tuple]]: The names of the new samples, and path
        and error of those that could not be read.
    """
    new, problems = [], []

    def show(index):
        window.set_progress(int(100 * index / len(paths)))
        window.set_status(f"Reading {Path(paths[index]).name} ({index + 1} of {len(paths)})")

    def add(found):
        if not shiboken6.isValid(window):
            return False
        if found["error"] is not None:
            problems.append((found["path"], found["error"]))
        elif found["details"] is not None:
            new.append(samples.add_run(window, found))
        return True

    each_in_background(lambda report: scan_samples(paths, kind, report), add, show)
    _stop_when_closed(window)
    return new, problems


def _stop_when_closed(window):
    if not shiboken6.isValid(window):
        raise _Closed


@busy_while("Loading elements", beside=WHILE_LOADING)
def _read_new_samples(window):
    """Give the chosen isotopes to the samples that have no signals yet."""
    missing = isotopes.add_from_memory(window, [])
    window.set_progress(0, visible=True)
    _read_runs(window, isotopes.jobs_for(window, missing))
    window.set_progress(100, visible=False)
    window.set_status(f"Loaded data for {len(missing)} new sample(s)")
    if window.current_sample is None:
        window.sample_table.open()


def _read_runs(window, jobs, begin=0, stop_when_lost=False):
    """Read signals from the runs in the background, and add them to the samples.

    Args:
        window (MainWindow): The main window.
        jobs (list[Job]): What to read.
        begin (float): Percent that the progress bar shows when this starts.
        stop_when_lost (bool): Stop at the first sample whose drive is gone,
            instead of going on with the next one.

    Raises:
        SourceLostError: The drive of a sample is gone, see *stop_when_lost*.
    """
    problems = []

    def show(step):
        index, percent = step
        window.set_progress(int(begin + (index + percent / 100) / len(jobs) * (100 - begin)))
        window.set_status(f"Loading {jobs[index].name} ({index + 1} of {len(jobs)})")

    def add(item):
        index, result, error = item
        name = jobs[index].name
        if not shiboken6.isValid(window):
            return False
        if stop_when_lost and isinstance(error, SourceLostError):
            error.sample = name
            raise error
        if error is not None:
            problems.append((name, error))
        else:
            signals, run_info, time, analysed = result
            samples.fill(window, name, signals, run_info, time, analysed)
        return True

    if jobs:
        each_in_background(lambda report: read_samples(jobs, report), add, show)
    _stop_when_closed(window)
    if problems:
        open_data.show_not_read(window, problems)


def _read_reserve(window, stored, missing, end):
    """Read signals from the reserve of the open project, and add them to the samples.

    Args:
        window (MainWindow): The main window.
        stored (dict[str, dict[str, float]]): What the project has.
        missing (dict[str, list[Isotope]]): The isotopes that are missing, by
            sample; those that are found are taken out of it.
        end (float): Percent that the progress bar shows when this is done.
    """
    def show(index):
        window.set_progress(int(end * index / len(stored)))
        window.set_status(f"Loading {list(stored)[index]} ({index + 1} of {len(stored)})")

    def add(item):
        name, signals = item
        if not shiboken6.isValid(window):
            return False
        samples.fill(window, name, signals)
        missing[name] = [isotope for isotope in missing[name] if isotope.name not in signals]
        return True

    project = window._project_filepath
    each_in_background(lambda report: isotopes.read_reserve(project, stored, report), add, show)
    _stop_when_closed(window)


@busy_while("Loading elements", delay=0.25, beside=WHILE_LOADING)
def change_isotopes(window, chosen, from_calibration=False):
    """Load the isotopes that were added and take out the ones that were removed.

    When the new ones cannot be loaded, everything stays as it was.

    Args:
        window (MainWindow): The main window.
        chosen (dict[str, list[float]]): Masses of the isotopes from now on, by
            element.
        from_calibration (bool): They were chosen in the sensitivity window.
    """
    before = window.selected_isotopes
    added, removed = isotopes.difference(before, chosen)
    window.selected_isotopes = {element: sorted(masses) for element, masses in chosen.items()}
    window.set_progress(0, visible=True)
    window.set_status("Processing element changes...")
    try:
        loaded = _load_isotopes(window, added) if added or not removed else True
    except _Closed:
        return
    except Exception as error:
        _itk_log.exception("Could not load the isotopes")
        QMessageBox.critical(window, "Error", f"Error loading the isotopes: {error!s}")
        loaded = False
    if not loaded:
        window.selected_isotopes = before

    def show_progress(done):
        window.set_progress(100 * done // len(window.samples))
        QApplication.processEvents()

    isotopes.take_out(window, removed if loaded else added, show_progress)
    window.set_progress(100, visible=False)
    if not loaded:
        window.set_status("The isotopes were not changed")
    elif added:
        window.set_status(f"Added {len(added)} new elements")
    elif removed:
        window.set_status(f"Removed {len(removed)} elements")
    else:
        window.set_status("Element selection updated")
    if from_calibration or not loaded:
        window.isotope_chooser.mark_selection()
    if from_calibration and not loaded and window.ionic_calibration_window:
        window.ionic_calibration_window.use_isotopes(before)
    if not window.sample_table.open():
        window.detection_panel.refresh()
    if loaded and (added or removed):
        window.results_canvas.mark()
        window.warnings.look()
    window.unsaved_changes = True


@busy_while("Reading the masses", delay=0.25, beside=WHILE_LOADING)
def change_masses(window, rules):
    """Let isotopes take other measured masses, and read their signals again.

    What was detected in all samples is forgotten, as after a new import, when
    the signal of a chosen isotope changes. When a run cannot be read,
    everything stays as it was.

    Args:
        window (MainWindow): The main window.
        rules (MassRules): Which measured mass each isotope takes from now on.

    Returns:
        bool: Whether the rules are used now.
    """
    moved = isotope_masses.changed(window, rules)
    change = isotope_masses.Change(window, rules)
    if moved:
        window.set_progress(0, visible=True)
        try:
            loaded = _load_isotopes(window, moved)
            if loaded and (lost := change.lost()):
                _say_not_here(window, lost)
                loaded = False
        except _Closed:
            return False
        except Exception as error:
            _itk_log.exception("Could not read the masses")
            QMessageBox.critical(window, "Error", f"Error reading the masses: {error!s}")
            loaded = False
        window.set_progress(100, visible=False)
        if not loaded:
            change.take_back()
            window.set_status("The masses were not changed")
            return False
        change.keep()
        window._undo_manager.forget()
        if not window.sample_table.open():
            window.detection_panel.refresh()
        window.results_canvas.mark()
        window.warnings.look()
    window.unsaved_changes = True
    window.isotope_chooser.follow_masses()
    _tell_calibrations(window, moved)
    window.set_status(f"Read {', '.join(isotope.name for isotope in moved)} again. Run Detect Peaks."
                      if moved else "The masses were changed")
    return True


def _say_not_here(window, lost):
    """Say why isotopes cannot take another mass: the runs of some samples are not here.

    Args:
        window (MainWindow): The main window.
        lost (dict[str, list[str]]): The isotopes that would have no signal any more, by sample.
    """
    names = list(dict.fromkeys(name for isotopes_ in lost.values() for name in isotopes_))
    QMessageBox.warning(
        window, "Isotope Masses",
        f"The signal of {', '.join(names[:8])}{'…' if len(names) > 8 else ''} at the new mass is only in the run, "
        f"and the run of {'this sample is' if len(lost) == 1 else f'these {len(lost)} samples is'} not here:\n\n"
        + "\n".join(f"• {sample}" for sample in list(lost)[:8]) + ("\n…" if len(lost) > 8 else "")
        + "\n\nNothing was changed.")


def _tell_calibrations(window, moved):
    """Let the open calibration windows take the same masses."""
    if window.ionic_calibration_window is not None:
        window.ionic_calibration_window.masses_changed()
    if window.transport_rate_window is not None:
        for method in window.transport_rate_window.findChildren(ParticleMethod):
            method.masses_changed(moved)


def _load_isotopes(window, added):
    """Give the samples the signals of new isotopes: from memory, the project or the runs.

    Args:
        window (MainWindow): The main window, with the new isotopes.
        added (list[Isotope]): Those that were not chosen before.

    Returns:
        bool: False when a drive is gone and the user gave up.
    """
    missing = isotopes.add_from_memory(window, added)
    stored = isotopes.in_reserve(window, missing)
    if stored:
        in_runs = sum(len(mine) > len(stored.get(name, ())) for name, mine in missing.items())
        _read_reserve(window, stored, missing, 100 * len(stored) / (len(stored) + in_runs))
    jobs = isotopes.jobs_for(window, {name: mine for name, mine in missing.items() if mine})
    jobs = _in_reach(window, jobs)
    if jobs is None:
        return False
    try:
        _read_runs(window, jobs, begin=window.progress_bar.value(), stop_when_lost=True)
    except SourceLostError as lost:
        QMessageBox.critical(
            window, "Data Source Lost",
            f"Lost access to data source for sample '{lost.sample}' during processing.\n\n"
            f"Path: {lost.path}\n\nPlease reconnect the drive and try again.")
        return False
    return True


def _in_reach(window, jobs):
    """What can be read, after asking the user to bring back a drive that is gone.

    Returns:
        list[Job] | None: The jobs, without those that the user wants to do
        without. None when the user gave up.
    """
    sources = {job.name: str(job.path) for job in jobs}
    while sources and (gone := run_in_background(samples.out_of_reach, sources)):
        _stop_when_closed(window)
        window.set_status("Data sources not accessible. Please reconnect external drives.")
        answer = open_data.ask_to_reconnect(window, gone)
        if answer is None:
            return None
        if answer == "skip":
            jobs = [job for job in jobs if job.name not in gone]
            break
    _stop_when_closed(window)
    return jobs


def isotopes_from_calibration(window, chosen):
    """Use the isotopes chosen in the sensitivity window for the samples too.

    While samples load, this waits until they are loaded.

    Args:
        window (MainWindow): The main window.
        chosen (dict[str, list[float]]): Masses of the isotopes, by element.
    """
    window._isotopes_waiting = {element: list(masses) for element, masses in chosen.items()}

    def use_them():
        if shiboken6.isValid(window) and window._isotopes_waiting is not None:
            waiting, window._isotopes_waiting = window._isotopes_waiting, None
            window.isotope_chooser.waiting = False
            change_isotopes(window, waiting, from_calibration=True)

    when_free("isotopes from the sensitivity window", use_them)
