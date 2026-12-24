"""The calibration windows come back as they were, from a project without its run folders."""

from __future__ import annotations

import pathlib
import shutil

import numpy as np
import pytest
from nu_run import write_run
from PySide6.QtWidgets import QApplication, QMessageBox, QTableWidgetItem

from calibration_methods.te_detection import detect_sample
from core.calibration.sensitivity import SENSITIVITY
from processing.peak_detection import PeakDetection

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


def particle_window(new_window, runs, method):
    """A Transport Rate window with gold detected in some runs."""
    main = new_window()
    main.open_transport_rate_calibration()
    shown = main.transport_rate_window._method_widgets[method]
    number = method == "Number based"
    (shown.handle_folder_import if number else shown.process_folder_selection)(runs)
    shown.show_periodic_table()
    choose = shown.handle_isotopes_selected if number else shown._handle_selection_confirmed
    choose({"Au": [196.9666]})
    shown.detect_particles_all_samples()
    return main, shown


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


@pytest.mark.parametrize("method", ["Number based", "Mass based"])
def test_a_region_left_out_stays_with_its_sample(tmp_path, new_window, method):
    """It is drawn again when the sample is shown again, and not in another sample."""
    runs = [write_run(tmp_path, name, points=3000, seed=n) for n, name in enumerate(("first", "second"))]
    _, shown = particle_window(new_window, runs, method)
    plot, samples = shown.plot_widget, shown.sample_combo

    samples.setCurrentText("first")
    plot.add_exclusion_region(0.05, 0.10, scope="sample")
    samples.setCurrentText("second")
    assert plot.get_exclusion_regions() == []
    plot.add_exclusion_region(0.20, 0.25, scope="sample")
    samples.setCurrentText("first")
    assert plot.get_exclusion_regions() == [(0.05, 0.10, "sample")]
    assert {name: [region["bounds"] for region in regions]
            for name, regions in shown._exclusion_regions_by_sample.items()} == {
        "first": [(0.05, 0.10)], "second": [(0.20, 0.25)]}


def used(number, row=0):
    """The particles and seconds that a rate is calculated from, and the rate."""
    number.calculate_transport_rates()
    table = number.calibration_data_table
    return (int(table.item(row, 1).text()), float(table.item(row, 4).text()),
            float(number.calibration_results_table.item(row, 1).text()))


def test_the_rate_has_the_particles_and_the_time_outside_the_regions(tmp_path, new_window):
    """The same for a range that is drawn before the detection, after it, or taken away again."""
    runs = [write_run(tmp_path, name, points=20000, seed=n, every=50) for n, name in enumerate("AB")]
    main, number = particle_window(new_window, runs, "Number based")
    plot = number.plot_widget
    whole = used(number)
    assert whole[:2] == (400, 1.0) and whole[2] > 0
    main.unsaved_changes = False
    plot.add_exclusion_region(0.5, 2.0, scope="element")
    QApplication.processEvents()
    half = used(number)
    assert half[:2] == (200, 0.5) and half[2] == pytest.approx(whole[2])
    assert used(number, row=1)[:2] == (400, 1.0)
    assert number.results_table.rowCount() == 200 and main.unsaved_changes
    assert "0.50 s left out, 200 particles used" in number.visualization_status_label.text()
    number.detect_particles_all_samples()
    assert used(number) == half
    region = plot._excluded_regions[0]
    region.setRegion((0.75, 0.8))
    less = used(number)
    assert less[:2] == (380, 0.95)
    other = reopened(main, new_window, tmp_path / "p.itproj", runs)
    other.open_transport_rate_calibration()
    assert used(other.transport_rate_window._method_widgets["Number based"]) == less
    plot.remove_exclusion_region(region)
    assert used(number) == whole
    plot.add_exclusion_region(-1.0, 2.0, scope="sample")
    assert used(number)[:2] == (0, 0.0)


def test_editing_a_region_does_not_move_the_view(tmp_path, new_window):
    run = write_run(tmp_path, "A", points=20000, every=50)
    _, number = particle_window(new_window, [run], "Number based")
    plot = number.plot_widget
    plot.setXRange(0.2, 0.4, padding=0)
    plot.setYRange(0, 50, padding=0)
    before = plot.getPlotItem().getViewBox().viewRange()
    plot.add_exclusion_region(0.25, 0.30, scope="sample")
    QApplication.processEvents()
    assert plot.getPlotItem().getViewBox().viewRange() == before
    peaks = next(item for item in plot.getPlotItem().items
                 if getattr(item, "_role", "") == "peak_maximum")
    times = peaks.getData()[0]
    assert len(times) == 380 and not ((times > 0.25) & (times < 0.30)).any()
    assert plot.get_exclusion_regions() == [(0.25, 0.30, "sample")]


def test_the_average_counts_are_of_the_particles_outside_the_regions(tmp_path, new_window):
    """In the mass method, whose particles get twice the counts halfway through the run."""
    run = write_run(tmp_path, "A", points=20000, every=50)
    _, mass = particle_window(new_window, [run], "Mass based")
    mass.folder_data[run]["isotope_signal"] = mass.folder_data[run]["isotope_signal"].copy()
    mass.folder_data[run]["isotope_signal"][10000:] *= 2
    mass.detect_particles_all_samples()
    average = float(mass.file_info_table.item(0, 3).text())
    small = np.mean([p["total_counts"] for p in mass.detected_particles[run][:200]])
    assert average == pytest.approx(1.5 * small, rel=0.02)
    mass.plot_widget.add_exclusion_region(0.5, 2.0, scope="sample")
    assert len(mass.detected_particles[run]) == 200
    assert float(mass.file_info_table.item(0, 3).text()) == pytest.approx(small, rel=0.02)
    mass.plot_widget.clear_exclusion_regions()
    assert float(mass.file_info_table.item(0, 3).text()) == average


def test_the_threshold_does_not_see_the_regions():
    """The background of a disturbed range is not that of the sample."""
    rng = np.random.default_rng(1)
    time, signal = np.arange(20000) * 5e-5, rng.poisson(2.0, 20000).astype(np.float32)
    signal[25::50] += 300
    params = {"alpha": 1e-6, "method": "Automatic", "manual_threshold": 10.0, "min_continuous": 1}
    quiet = detect_sample(PeakDetection(), signal, time, params)
    assert len(quiet["particles"]) == 400
    disturbed = signal.copy()
    disturbed[:5000] += rng.poisson(100.0, 5000)
    ranges = [{"bounds": (0.0, 0.25)}]
    found = detect_sample(PeakDetection(), disturbed, time, params, ranges)
    assert found["threshold"] == pytest.approx(quiet["threshold"], rel=0.05)
    assert found["particles"][0]["left_idx"] > 5000 and len(found["particles"]) == 300
    assert found["signal"] is disturbed


def test_sensitivity_session(tmp_path, new_window):
    """The standards with their signals, and results that the main window uses too."""
    runs = [write_run(tmp_path, name, points=3000, seed=n) for n, name in enumerate("SAB")]
    window = new_window()
    window.process_folders(runs[:1])
    window.handle_isotopes_selected(ISOTOPES)
    calibrated(window, runs[1:])
    results = window.calibration.sensitivity
    assert set(results) == {"56Fe", "197Au"}

    other = reopened(window, new_window, tmp_path / "p.itproj", runs)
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
    window.process_folders(runs[:1])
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
    first.process_folders(runs[:1])
    first.handle_isotopes_selected(ISOTOPES)
    results = calibrated(first, runs[1:]).calibration_results
    window.process_folders(runs[:1])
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
