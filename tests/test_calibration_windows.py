"""The Sensitivity window: its fits are those in use, and it comes back as it was from a project."""

from __future__ import annotations

import pathlib

import pytest
from nu_run import write_run
from PySide6.QtWidgets import QTableWidgetItem

from core.calibration.sensitivity import SENSITIVITY

ISOTOPES = {"Fe": [55.9349], "Au": [196.9666]}


def names(paths):
    """Names of the folders."""
    return [pathlib.Path(path).name for path in paths]


def calibrated(window, runs):
    """Calibrate iron and gold in the sensitivity window, with 0, 10, 20… ppb."""
    window.open_ionic_calibration()
    shown = window.ionic_calibration_window
    shown.handle_folder_import(runs)
    for row in range(shown.table.rowCount()):
        for column in range(1, shown.table.columnCount()):
            shown.table.setItem(row, column, QTableWidgetItem(str(10 * row)))
    shown.calculate_calibration()
    return shown


def test_sensitivity_session(tmp_path, new_window, reopened):
    """The standards with their signals, and results that the main window uses too."""
    runs = [write_run(tmp_path, name, points=3000, seed=n) for n, name in enumerate("SAB")]
    window = new_window()
    window.import_samples(runs[:1])
    window.handle_isotopes_selected(ISOTOPES)
    calibrated(window, runs[1:])
    results = window.calibration.sensitivity
    assert set(results) == {"56Fe", "197Au"}

    other = reopened(window, tmp_path / "p.itproj", runs)
    other.open_ionic_calibration()
    shown = other.ionic_calibration_window
    assert names(shown.folder_paths) == ["A", "B"] and len(shown.data) == 2
    assert shown.calibration_results is other.calibration.results[SENSITIVITY]
    for isotope, found in results.items():
        assert shown.calibration_results[isotope]["simple"]["slope"] == found["simple"]["slope"]
    assert shown.selected_isotopes == ISOTOPES and not other.unsaved_changes


def show(sensitivity_window, isotope):
    """Choose the isotope whose fit is shown."""
    combo = sensitivity_window.element_isotope_combo
    combo.setCurrentIndex(combo.findData(isotope))


def test_the_masses_use_the_fit_that_is_shown(tmp_path, new_window):
    """After a standard is left out or a slope is typed, and when the window is opened again."""
    runs = [write_run(tmp_path, name, points=3000, seed=n) for n, name in enumerate("SABCD")]
    window = new_window()
    window.import_samples(runs[:1])
    window.handle_isotopes_selected(ISOTOPES)
    window.detect_particles()
    window.handle_calibration_result("Weight Method", 0.01)
    shown = calibrated(window, runs[1:])
    show(shown, "56Fe")

    def in_use():
        """Slope of iron in the main window, and the mass limit that it gives."""
        return window.calibration.fit("56Fe")[1]["slope"], window.element_limits["S"]["56Fe"]["MDL"]

    slope, limit = in_use()
    window.unsaved_changes = False
    shown.on_calibration_point_exclusion_toggled(2)
    changed = shown.calibration_results["56Fe"]["zero"]["slope"]
    assert changed != pytest.approx(slope)
    assert in_use() == pytest.approx((changed, limit * slope / changed))
    assert window.unsaved_changes
    shown.reset_current_isotope_exclusions()
    assert in_use() == pytest.approx((slope, limit))

    shown.calibration_method_combo.setCurrentText("Manual")
    shown.manual_slope_input.setValue(2 * slope)
    shown.manual_slope_input.editingFinished.emit()
    typed = shown.manual_slope_input.value()
    assert in_use() == pytest.approx((typed, limit * slope / typed))

    shown.data_modified = False
    shown.close()
    window.open_ionic_calibration()
    assert shown.calibration_results["56Fe"]["manual"]["slope"] == typed
    assert in_use()[0] == typed and window.calibration.chosen_fits["56Fe"] == "Manual"


def test_the_sensitivity_window_starts_with_the_fits_in_use(tmp_path, new_window):
    """In a project without the standards: choosing one fit does not reset the others."""
    runs = [write_run(tmp_path, name, points=3000, seed=n) for n, name in enumerate("SABC")]
    first, window = new_window(), new_window()
    first.import_samples(runs[:1])
    first.handle_isotopes_selected(ISOTOPES)
    results = calibrated(first, runs[1:]).calibration_results
    window.import_samples(runs[:1])
    window.handle_isotopes_selected(ISOTOPES)
    window.handle_calibration_result(SENSITIVITY, {
        "results": results, "method_preferences": {"56Fe": "Weighted", "197Au": "Simple linear"}})
    window.open_ionic_calibration()
    shown = window.ionic_calibration_window
    show(shown, "56Fe")
    assert shown.calibration_method_combo.currentText() == "Weighted"
    show(shown, "197Au")
    shown.calibration_method_combo.setCurrentText("Force through zero")
    assert window.calibration.chosen_fits == {"56Fe": "Weighted", "197Au": "Force through zero"}
