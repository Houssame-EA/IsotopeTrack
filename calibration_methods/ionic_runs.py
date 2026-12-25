"""Reading the standards of the Sensitivity window, with the signals of all their masses.

They are chosen with :func:`calibration_methods.te_runs.choose_runs`, as those
of the Transport Rate windows.
"""
from __future__ import annotations

import logging
from pathlib import Path

from app.samples import other_masses
from calibration_methods.te_runs import each_with_progress
from core.calibration.standards import Standard
from loading.csv import show_csv_structure_dialog
from loading.csv.reader import setups
from loading.sample_reader import read_every_mass, source_kind
from ui.busy_lock import busy_while
from ui.dialogs import open_data
from ui.progress import run_in_background

_itk_log = logging.getLogger("IsotopeTrack.calibration_methods.ionic_runs")


def add_standards(window, standards, paths, measured=None):
    """Read runs, and add them to the standards.

    Args:
        window (QWidget): The window that shows the progress, the questions and
            the problems.
        standards (dict[str, Standard]): The standards by path. The new ones
            are added to them.
        paths (list[str]): Run folders or files, all of the same kind. Those
            that are standards already are left alone.
        measured (Sequence[float] | None): The masses of the samples in the
            main window.

    Returns:
        list[Standard]: The new ones, none when the user changed their mind.
    """
    paths = [path for path in dict.fromkeys(paths) if path not in standards]
    if not paths:
        return []
    kind, how = source_kind(paths[0]), dict.fromkeys(paths)
    if kind == "data":
        config = show_csv_structure_dialog(paths, window)
        how = setups(config) if config else {}
    new, problems = _read(window, how)
    if kind == "nu" and new:
        known = measured if measured is not None and len(measured) else [
            mass for standard in standards.values() for mass in standard.masses]
        other = other_masses(known, {float(mass) for standard in new for mass in standard.masses})
        if other is not None and open_data.ask_about_masses(window, other, own_window=False) != "add":
            return []
    standards.update((standard.path, standard) for standard in new)
    if problems:
        open_data.show_not_read(window, problems)
    return new


@busy_while("Reading calibration files", own_progress=True, delay=0.4)
def _read(window, how):
    """The runs at some paths, and those that cannot be read; none at all after a cancel."""
    new, problems = [], []
    for path in each_with_progress(window, list(how), "Reading", lambda path: Path(path).name):
        try:
            new.append(Standard(path, *run_in_background(read_every_mass, path, how[path])))
        except Exception as error:
            _itk_log.warning("Could not read %s: %s", path, error)
            problems.append((path, error))
    return (new, problems) if len(new) + len(problems) == len(how) else ([], [])
