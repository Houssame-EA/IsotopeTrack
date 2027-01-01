"""Shared pytest configuration for the IsotopeTrack test suite.

This module makes the test suite runnable headlessly:

* It puts the repository root on ``sys.path`` so ``import processing.*``,
  ``import tools.*`` etc. resolve without installing the package.
* It forces Qt into the "offscreen" platform plugin so modules that import
  PySide6 at import time (most of the codebase) load without a display server.
  This is what lets the suite run in CI.

Run the suite with::

    pip install -r requirements-test.txt
    pytest
"""
from __future__ import annotations

import os
import pathlib
import shutil
import sys

# Force Qt offscreen BEFORE any PySide6 import happens anywhere.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# Make the repository importable (tests live in <repo>/tests).
REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import pytest


@pytest.fixture(autouse=True)
def _base_units(monkeypatch):
    """Run every test in the base units (fg, fmol, nm, ppb).

    The units chosen in the app are kept in the user's settings, so without
    this a test could see pg on a machine where someone picked pg.
    """
    import utils.unit as unit_mod
    monkeypatch.setattr(unit_mod, "save_units", lambda u: None)
    monkeypatch.setattr(unit_mod.units, "_current", unit_mod.ExportUnits())


@pytest.fixture(autouse=True)
def kept_looks(monkeypatch):
    """Run every test with the usual look of the plots, and keep what it changes away from the user's settings.

    Returns:
        dict: What was kept for the next start of the app.
    """
    import types

    from widget import plot_look
    kept = {}
    monkeypatch.setattr(plot_look, "_settings", lambda: types.SimpleNamespace(
        value=kept.get, setValue=kept.__setitem__))
    monkeypatch.setattr(plot_look, "_kept", {})
    return kept


@pytest.fixture(autouse=True)
def folded_panels(monkeypatch):
    """Run every test with all panels of the main window open, whatever the user has folded.

    Returns:
        dict: What was kept for the next start of the app.
    """
    import types

    from ui import page
    from ui.widgets import foldable
    kept = {}
    for module in (foldable, page):
        monkeypatch.setattr(module, "_settings", lambda: types.SimpleNamespace(
            value=lambda name, usual, type: kept.get(name, usual), setValue=kept.__setitem__))
    return kept


@pytest.fixture(scope="session")
def _history_folder(tmp_path_factory):
    """Keep the limits that tests find away from the user's saturation history."""
    from app import limit_history
    folder = tmp_path_factory.mktemp("saturation")
    limit_history.default_path = lambda: str(folder / "saturation_history.json")
    limit_history.history.cache_clear()
    return folder


@pytest.fixture(scope="session", autouse=True)
def _own_history(_history_folder):
    """Do that before any window is made."""


@pytest.fixture(autouse=True)
def saturation_history(_history_folder):
    """An empty saturation history for every test.

    Returns:
        app.limit_history.LimitHistory: The history.
    """
    from app.limit_history import history
    (_history_folder / "saturation_history.json").unlink(missing_ok=True)
    return history()


@pytest.fixture
def project_window(monkeypatch):
    """A main window with two detected samples, on the iron of the first one.

    A message box fails the test.
    """
    from PySide6.QtWidgets import QApplication, QMessageBox
    app = QApplication.instance() or QApplication([])
    from ui.main_window import MainWindow
    for kind in ("critical", "warning", "question", "information"):
        monkeypatch.setattr(QMessageBox, kind, lambda *a: pytest.fail(str(a[2:])))
    window = MainWindow()
    assert window.project_manager.load_project(
        str(REPO_ROOT / "tests" / "data" / "old_project_v2.itproj"))
    window.on_sample_selected(window.sample_table.item(0, 0))
    names = [window.parameters_table.item(r, 0).text()
             for r in range(window.parameters_table.rowCount())]
    window.parameters_table_clicked(names.index("56Fe"), 0)
    app.processEvents()
    window.unsaved_changes = False
    window.results_canvas.take_changed()
    yield window
    window.unsaved_changes = False
    window.close()


@pytest.fixture
def new_window(monkeypatch):
    """Makes main windows; a message box fails the test."""
    from PySide6.QtWidgets import QApplication, QMessageBox

    from ui.main_window import MainWindow
    QApplication.instance() or QApplication([])
    for kind in ("critical", "warning", "question", "information"):
        monkeypatch.setattr(QMessageBox, kind, lambda *a: pytest.fail(str(a[2:])))
    windows = []

    def make():
        windows.append(MainWindow())
        return windows[-1]

    yield make
    for window in windows:
        if window.ionic_calibration_window is not None:
            window.ionic_calibration_window.data_modified = False
        window.unsaved_changes = False
        window.close()


@pytest.fixture
def reopened(new_window):
    """Saves a project, deletes run folders of it, and opens it in a new window."""
    def reopen(window, path, runs=()):
        window._project_filepath = str(path)
        assert window.project_manager.save_project(blocking=True)
        for run in runs:
            shutil.rmtree(run)
        other = new_window()
        assert other.project_manager.load_project(str(path))
        return other

    return reopen


@pytest.fixture
def no_errors(caplog):
    """Fails a test in which the app logged an error, such as one it caught itself."""
    yield
    errors = [record for record in caplog.get_records("call") if record.levelname in ("ERROR", "CRITICAL")]
    assert not errors, errors[0].exc_text or errors[0].getMessage()


_SESSION_EXIT_STATUS = [0]


def pytest_sessionfinish(session, exitstatus):
    """Remember the session's exit status for :func:`pytest_unconfigure`."""
    _SESSION_EXIT_STATUS[0] = int(exitstatus)


@pytest.hookimpl(trylast=True)
def pytest_unconfigure(config):
    """End the test process as soon as pytest is done, with its exit status.

    Tests leave windows, dialogs and canvas scenes behind. At a normal
    interpreter exit Python destroys them after Qt has shut down, in no
    particular order, and Qt crashes ("shared QObject was deleted
    directly", a segmentation fault). Every result is already reported at
    this point, so the process stops here instead. Set
    ``ITK_TEST_NORMAL_EXIT=1`` to keep the normal exit, for example to
    look for the objects that are left behind.
    """
    if os.environ.get("ITK_TEST_NORMAL_EXIT"):
        return
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(_SESSION_EXIT_STATUS[0])


@pytest.fixture(autouse=True)
def _close_figure_windows():
    """Close the figure windows that a test leaves open, as the canvas does.

    Python would free the plots of a forgotten window in any order, which Qt
    does not survive. The windows are held before anything is imported, because
    an import can start that cleaning.
    """
    yield
    window_module = sys.modules.get("results.figures.base.window")
    if window_module is None:
        return
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication
    windows = [widget for widget in QApplication.topLevelWidgets()
               if isinstance(widget, window_module.FigureWindow)]
    from results.canvas.figure_windows import close_for_good
    for widget in windows:
        close_for_good(widget)
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
