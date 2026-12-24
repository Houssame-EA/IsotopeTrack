"""The calibration windows come back as they were, from a project without its run folders."""

from __future__ import annotations

import pathlib
import shutil

import pytest
from nu_run import write_run
from PySide6.QtWidgets import QApplication, QMessageBox, QTableWidgetItem

from core.calibration.sensitivity import SENSITIVITY

ISOTOPES = {"Fe": [55.9349], "Au": [196.9666]}


@pytest.fixture
def new_window(monkeypatch):
    """Makes main windows; a message box fails the test."""
    from mainwindow import MainWindow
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


def reopened(window, new_window, path, runs):
    """Save the project, delete the run folders and open it in a new window."""
    window._project_filepath = str(path)
    assert window.project_manager.save_project(blocking=True)
    for run in runs:
        shutil.rmtree(run)
    other = new_window()
    assert other.project_manager.load_project(str(path))
    return other


def names(paths):
    """Names of the folders."""
    return [pathlib.Path(path).name for path in paths]


def test_transport_rate_session(tmp_path, new_window):
    """The typed weights, the samples of the particle method, and the method that was shown."""
    runs = [write_run(tmp_path, name, points=3000) for name in ("S", "standard")]
    window = new_window()
    window.process_folders(runs[:1])
    window.handle_isotopes_selected(ISOTOPES)
    window.open_transport_rate_calibration()
    shown = window.transport_rate_window
    shown._method_widgets["Liquid weight"].initial_weight.setText("12.5")
    number = shown._method_widgets["Number based"]
    number.handle_folder_import(runs[1:])
    number.handle_isotopes_selected({"Au": [196.9666]})
    shown.method_combo.setCurrentText("Number based")

    other = reopened(window, new_window, tmp_path / "p.itproj", runs)
    other.open_transport_rate_calibration()
    shown = other.transport_rate_window
    assert shown.isVisible() and shown.method_combo.currentText() == "Number based"
    assert shown._method_widgets["Liquid weight"].initial_weight.text() == "12.5"
    assert names(shown._method_widgets["Number based"].folder_paths) == ["standard"]
    assert not other.progress_bar.isVisible()
    assert "restored from the project" in other.status_label.text()

    shown.method_combo.setCurrentText("Mass based")
    shown.hide()
    other.open_transport_rate_calibration()
    assert shown.isVisible() and shown.method_combo.currentText() == "Mass based"


def test_sensitivity_session(tmp_path, new_window):
    """The standards with their signals, and results that the main window uses too."""
    runs = [write_run(tmp_path, name, points=3000, seed=n) for n, name in enumerate("SAB")]
    window = new_window()
    window.process_folders(runs[:1])
    window.handle_isotopes_selected(ISOTOPES)
    window.open_ionic_calibration()
    shown = window.ionic_calibration_window
    shown.handle_folder_import(runs[1:])
    for row in range(shown.table.rowCount()):
        for column in range(1, shown.table.columnCount()):
            shown.table.setItem(row, column, QTableWidgetItem(str(10 * row)))
    shown.calculate_calibration()
    results = window.calibration.sensitivity
    assert set(results) == {"Fe-55.9349", "Au-196.9666"}

    other = reopened(window, new_window, tmp_path / "p.itproj", runs)
    other.open_ionic_calibration()
    shown = other.ionic_calibration_window
    assert names(shown.folder_paths) == ["A", "B"] and len(shown.data) == 2
    assert shown.calibration_results is other.calibration.results[SENSITIVITY]
    for isotope, found in results.items():
        assert shown.calibration_results[isotope]["simple"]["slope"] == found["simple"]["slope"]
    assert shown.selected_isotopes == ISOTOPES and not other.unsaved_changes
