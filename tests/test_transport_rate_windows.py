"""The windows of the number and the mass method of the Transport Rate."""
from __future__ import annotations

import pickle
import zipfile

import data_files
import numpy as np
import pytest
from nu_run import write_run
from PySide6.QtWidgets import QApplication, QLineEdit, QMessageBox, QStyleOptionViewItem, QTableWidgetItem

from calibration_methods.te_common import particle_mass_from_diameter
from calibration_methods.te_detection import detect_sample
from core.detection.settings import default_settings
from core.model import Isotope
from processing.peak_detection import PeakDetection
from save_export.te_store import read_te_channel, write_te_samples
from utils.unit import ExportUnits
from utils.unit import units as app_units

GOLD, SILVER, SILVER_109 = ({isotope.element: [isotope.mass]} for isotope in map(
    Isotope.named, ("197Au", "107Ag", "109Ag")))
METHODS = ("Number based", "Mass based")
UNITS = {"ppb": 1.0, "µg/L": 1.0, "ppt": 1000.0, "ng/L": 1000.0, "ppm": 0.001, "mg/L": 0.001}
"""How many of each unit are 1 ppb."""


def method_of(main, method):
    """The part of the Transport Rate window with a method."""
    main.open_transport_rate_calibration()
    main.transport_rate_window.method_combo.setCurrentText(method)
    return main.transport_rate_window._method_widgets[method]


def particle_window(new_window, runs, method, isotope=GOLD):
    """A Transport Rate window with gold detected in some runs."""
    main = new_window()
    shown = method_of(main, method)
    shown.add_samples(runs)
    shown.handle_isotopes_selected(isotope)
    shown.detect_particles_all_samples()
    return main, shown


def test_the_session_comes_back(tmp_path, new_window, reopened):
    """The typed weights, the samples of the particle method, and the method that was shown."""
    runs = [write_run(tmp_path, name, points=3000) for name in ("S", "standard")]
    window = new_window()
    window.import_samples(runs[:1])
    window.handle_isotopes_selected({"Fe": [55.9349], "Au": [196.9666]})
    window.open_transport_rate_calibration()
    shown = window.transport_rate_window
    shown._method_widgets["Liquid weight"].initial_weight.setText("12.5")
    number = shown._method_widgets["Number based"]
    number.add_samples(runs[1:])
    number.handle_isotopes_selected(GOLD)
    shown.method_combo.setCurrentText("Number based")

    other = reopened(window, tmp_path / "p.itproj", runs)
    other.open_transport_rate_calibration()
    shown = other.transport_rate_window
    assert shown.isVisible() and shown.method_combo.currentText() == "Number based"
    assert shown._method_widgets["Liquid weight"].initial_weight.text() == "12.5"
    assert [run.name for run in shown._method_widgets["Number based"].samples.values()] == ["standard"]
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
    assert {run.name: [region["bounds"] for region in run.regions] for run in shown.samples.values()} == {
        "first": [(0.05, 0.10)], "second": [(0.20, 0.25)]}


def used(number, row=0):
    """The particles and seconds that a rate is calculated from, and the rate."""
    number.calculate_transport_rates()
    table = number.calibration_data_table
    return (int(table.item(row, 1).text()), float(table.item(row, 4).text()),
            float(number.calibration_results_table.item(row, 1).text()))


def test_the_rate_has_the_particles_and_the_time_outside_the_regions(tmp_path, new_window, reopened):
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
    assert used(method_of(reopened(main, tmp_path / "p.itproj", runs), "Number based")) == less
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
    sample = mass.samples[run]
    sample.signal = sample.signal.copy()
    sample.signal[10000:] *= 2
    mass.detect_particles_all_samples()
    average = float(mass.file_info_table.item(0, 3).text())
    small = np.mean([p["total_counts"] for p in sample.particles[:200]])
    assert average == pytest.approx(1.5 * small, rel=0.02)
    mass.plot_widget.add_exclusion_region(0.5, 2.0, scope="sample")
    assert len(sample.particles) == 200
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


@pytest.fixture
def messages(monkeypatch, new_window):
    """The message boxes that were shown, as their texts."""
    shown = []
    for kind in ("warning", "information"):
        monkeypatch.setattr(QMessageBox, kind, lambda *a: shown.append(a[2]))
    return shown


@pytest.fixture
def agreed(monkeypatch):
    """The user always agrees to remove what they chose."""
    for module in ("te_window", "te_standards"):
        monkeypatch.setattr(f"calibration_methods.{module}.confirm_remove_samples", lambda *a: True)


STANDARDS = {"blank": 0.2, "Au 1 ppb": 2.0, "Au 5 ppb": 10.0, "Au 10 ppb": 20.0}
"""Mean counts of the ionic standards."""


@pytest.fixture
def mass(tmp_path, new_window):
    """The mass method with particles of 60 nm and four ionic standards, before the calculation."""
    run = write_run(tmp_path, "particles", points=20000, every=50)
    _, shown = particle_window(new_window, [run], "Mass based")
    typed(shown.file_info_table, 0, 1, 60)
    shown.ionic.add_standards([write_run(tmp_path, name, mean=mean, seed=n)
                               for n, (name, mean) in enumerate(STANDARDS.items())])
    shown.ionic.auto_fill_concentrations()
    return shown


def typed(table, row, column, text):
    """Type something in a cell."""
    table.setItem(row, column, QTableWidgetItem(str(text)))


def rate_of(mass):
    """Calculate everything in the mass method, and give the transport rate."""
    rates = []
    mass.calibration_completed.connect(lambda _method, rate: rates.append(rate))
    if mass.ionic.fit is None:
        mass.ionic.calculate_calibration()
    mass.calculate_mass_and_regression()
    mass.calculate_transport_rate()
    return rates[-1]


def test_the_rate_of_the_mass_method_is_the_same_in_every_unit(mass, messages):
    """At 1 ppb there are 1000 fg in a µL, whatever unit of the Settings the standards are typed in."""
    table, rates = mass.ionic.concentration_table, {}
    for unit, per_ppb in UNITS.items():
        app_units.set(ExportUnits(concentration_unit=unit))
        assert table.horizontalHeaderItem(1).text() == f"Concentration ({unit})"
        for row, ppb in enumerate((0, 1, 5, 10)):
            index, editor = table.model().index(row, 1), QLineEdit(str(ppb * per_ppb))
            table.itemDelegate().setModelData(editor, table.model(), index)
        assert list(map(float, mass.ionic._typed().values())) == [0, 1, 5, 10]
        mass.ionic.calculate_calibration()
        rates[unit] = rate_of(mass)
        titles, values, shown = zip(*mass.tiles.texts())
        assert titles[0] == "Transport rate" and shown[:2] == ("µL/s", "counts/fg")
        assert float(values[0].replace(",", "")) == pytest.approx(rates[unit], rel=1e-3)
    assert rates == pytest.approx(dict.fromkeys(UNITS, rates["ppb"]))
    counts = float(mass.file_info_table.item(0, 3).text())
    per_fg = counts / particle_mass_from_diameter(60, 19.3)["mass_fg"]
    per_ppb = 2.0 / 5e-5
    assert rates["ppb"] == pytest.approx(per_ppb / (1000 * per_fg), rel=0.02)


def test_the_numbers_follow_the_notation(mass, messages):
    """The particles, the averages and the line are written as the Settings say."""
    rate_of(mass)
    counts = mass.results_table.model().index(0, 3).data()
    average = mass.file_info_table.item(0, 3).text()
    app_units.set(ExportUnits(number_format="scientific", counts_decimals=1))
    assert "e+" in mass.results_table.model().index(0, 3).data() and "e+" not in counts
    option, index = QStyleOptionViewItem(), mass.file_info_table.model().index(0, 3)
    mass.file_info_table.itemDelegateForIndex(index).initStyleOption(option, index)
    assert option.text == f"{float(average):.1e}" and mass.file_info_table.item(0, 3).text() == average
    assert "×10" in mass.ionic.calibration_widget._equation_text.toPlainText()


def test_standards_in_different_units(mass, messages):
    """Projects of version 1.15 have a unit for each row; they are read in ppb."""
    whole, ionic = rate_of(mass), mass.ionic
    state = ionic.state()
    assert [row["unit"] for row in state["concentration_rows"]] == ["ppb"] * 4
    state["concentration_rows"] = [{"conc": text, "unit": unit} for text, unit in (
        ("0", "ppm"), ("1000", "ng/L"), ("0.005", "mg/L"), ("10", "µg/L"))]
    signals = {path: run for path, run in ionic.standards.items()}
    ionic.restore(state, None, {})
    ionic.standards = signals
    assert list(map(float, ionic._typed().values())) == [0, 1, 5, 10]
    ionic.calculate_calibration()
    assert rate_of(mass) == pytest.approx(whole)


def test_the_concentration_and_its_unit_come_from_the_name(tmp_path, new_window):
    """What the user typed stays. A number without a unit is in the unit of the Settings."""
    app_units.set(ExportUnits(concentration_unit="ng/L"))
    ionic = method_of(new_window(), "Mass based").ionic
    names = ("blank", "Au 500 ppt", "Au 2 ug/L", "Au 0.01 ppm", "7", "gold", "Au 3 ppb")
    ionic.add_standards([write_run(tmp_path, f"run {n}", points=100, called=name)
                         for n, name in enumerate(names)])
    typed(ionic.concentration_table, 6, 1, 4)
    ionic.auto_fill_concentrations()
    assert [ionic._typed()[path] for path in ionic.standards] == ["0", "0.5", "2.0", "10.0", "0.007", "-1", "4"]


def test_the_rate_uses_the_fit_that_is_chosen(mass, messages):
    rates = {}
    for method in ("Force through zero", "Simple linear", "Weighted"):
        mass.ionic.calibration_method_combo.setCurrentText(method)
        rates[method] = rate_of(mass)
        assert rates[method] == pytest.approx(mass.ionic.fit["slope"] / 1000 / mass._regression["slope"])
    assert len(set(rates.values())) == 3


def test_a_standard_that_is_left_out_of_the_fit(mass, messages):
    """With a click on its point, or -1 as its concentration; two of them have to stay."""
    ionic, whole = mass.ionic, rate_of(mass)
    assert ionic._plots.currentWidget() is ionic.calibration_widget
    ionic.calibration_widget.point_exclusion_toggled.emit(3)
    without = rate_of(mass)
    assert without != whole and "1/4 excluded" in ionic.ionic_exclusion_status_label.text()
    ionic.toggle_point(3)
    assert rate_of(mass) == whole
    typed(ionic.concentration_table, 3, 1, -1)
    ionic.calculate_calibration()
    assert rate_of(mass) == without
    ionic.toggle_point(0)
    ionic.toggle_point(1)
    assert "at least 2" in ionic.ionic_exclusion_status_label.text()
    assert ionic._points_left_out == {list(ionic.standards)[0]}


def test_a_time_range_that_is_left_out_of_a_standard(mass, messages, reopened, tmp_path):
    """It is kept by the name of the isotope, and a project has it as version 1.15 does."""
    ionic, whole = mass.ionic, rate_of(mass)
    path = list(ionic.standards)[3]
    ionic.standards[path].signal = ionic.standards[path].signal.copy()
    ionic.standards[path].signal[1000:1500] *= 3
    ionic.calculate_calibration()
    disturbed = rate_of(mass)
    ionic.concentration_table.cellClicked.emit(3, 0)
    ionic.calibration_raw_plot.add_exclusion_region(0.0499, 0.0751, scope="element")
    ionic.calibration_raw_plot.add_exclusion_region(0.09, 0.0951, scope="sample")
    assert ionic.standards[path].regions == [
        {"bounds": (0.0499, 0.0751), "scope": "element", "element_key": "197Au"},
        {"bounds": (0.09, 0.0951), "scope": "sample", "element_key": None}]
    ionic.calculate_calibration()
    kept = rate_of(mass)
    assert abs(kept / whole - 1) < 0.01 < disturbed / whole - 1
    ionic.show_standard(0)
    assert ionic.calibration_raw_plot.get_exclusion_regions() == []

    state = mass.export_project_state()
    assert state["ionic_excl_element"] == {(path, "Au-196.96656"): [(0.0499, 0.0751)]}
    assert state["ionic_excl_sample"] == {path: [(0.09, 0.0951)]}
    main = mass.window().parent()
    back = method_of(reopened(main, tmp_path / "p.itproj"), "Mass based")
    assert back.ionic.standards[path].regions == ionic.standards[path].regions
    assert rate_of(back) == kept


def test_nothing_of_another_isotope_stays(mass, messages):
    """The slope of gold particles is never used with the standards of silver."""
    rate_of(mass)
    typed(mass.file_info_table, 0, 2, 19.0)
    messages.clear()
    mass.handle_isotopes_selected(SILVER)
    assert mass._regression is None and mass.ionic.fit is None and not mass.ionic.view_toggle_button.isEnabled()
    assert mass.tiles.texts() == [] and not mass.regression_plot.listDataItems()
    assert [mass.file_info_table.item(0, column).text() for column in (1, 2, 3)] == ["60.0", "10.5", "N/A"]
    mass.calculate_transport_rate()
    mass.calculate_mass_and_regression()
    assert messages == ["Please perform both particle and ionic calibrations first.",
                        "Please detect particles first."]


def test_removing_a_standard_takes_the_fit_with_it(mass, messages, agreed):
    ionic = mass.ionic
    rate_of(mass)
    ionic.toggle_point(2)
    ionic.concentration_table.item(2, 0).setSelected(True)
    ionic.remove_selected_standards()
    assert [run.name for run in ionic.standards.values()] == ["blank", "Au 1 ppb", "Au 10 ppb"]
    assert list(ionic._typed().values()) == ["0", "1.0", "10.0"]
    assert ionic.fit is None and mass.tiles.texts() == [] and not ionic._points_left_out
    assert mass._regression is not None and rate_of(mass) > 0


@pytest.mark.parametrize("method", METHODS)
def test_samples_with_the_same_name_stay_apart(tmp_path, new_window, reopened, agreed, method):
    """Also after opening the project; removing one leaves the other."""
    runs = [write_run(tmp_path, f"run {n}", points=points, every=50, called="A")
            for n, points in enumerate((10000, 20000))]
    main, shown = particle_window(new_window, runs, method)
    shown.samples[runs[1]].regions = [{"bounds": (0.5, 1.0), "scope": "sample", "element_key": None}]
    shown.detection_params_table.change(runs[1], {"sigma": 0.4})
    for window in (shown, method_of(reopened(main, tmp_path / "p.itproj"), method)):
        window.detect_particles_all_samples()
        assert [run.name for run in window.samples.values()] == ["A", "A (1)"]
        assert [len(run.particles) for run in window.samples.values()] == [200, 200]
        assert [run.left_out for run in window.samples.values()] == [0.0, 0.5]
        assert [found["sigma"] for found in window.detection_params_table.settings().values()] == [0.55, 0.4]
    shown.sample_view.setCurrentIndex(shown.sample_view.model().index(0, 0))
    shown.remove_selected_samples()
    assert list(shown.samples) == [runs[1]] and shown.detection_params_table.rowCount() == 1
    assert shown.sample_combo.count() == 1 and shown._shown().name == "A (1)"


@pytest.mark.parametrize("method", METHODS)
def test_an_isotope_that_was_not_measured(tmp_path, new_window, messages, method):
    """Not the one next to it, and not the signal of the isotope before."""
    runs = [write_run(tmp_path, name, every=50, masses=masses)
            for name, masses in (("both", (106.905, 108.905)), ("one", (106.905,)))]
    _, shown = particle_window(new_window, runs, method, SILVER)
    assert not messages and all(run.found for run in shown.samples.values())
    shown.handle_isotopes_selected(SILVER_109)
    assert len(messages) == 1 and "one: 109Ag was not measured in it." in messages[0]
    both, one = shown.samples.values()
    assert one.signal is None and one.found is None and one.error and both.signal is not None
    assert shown.detection_params_table.rowCount() == 1 and shown._shown() is both
    shown.detect_particles_all_samples()
    assert both.found and not one.found
    shown.handle_isotopes_selected(SILVER)
    assert one.signal is not None and not one.error and len(messages) == 1


@pytest.mark.parametrize("method", METHODS)
def test_new_samples_join_those_that_are_there(tmp_path, new_window, method):
    """With the isotope that is chosen; what was detected and typed for the others stays."""
    runs = [write_run(tmp_path, name, every=50, seed=n) for n, name in enumerate("AB")]
    _, shown = particle_window(new_window, runs[:1], method)
    shown.detection_params_table.change(runs[0], {"alpha": 1e-4})
    table = shown.calibration_data_table if method == METHODS[0] else shown.file_info_table
    column = 2 if method == METHODS[0] else 1
    typed(table, 0, column, 40)
    found = shown.samples[runs[0]].found
    shown.add_samples(runs)
    first, second = shown.samples.values()
    assert first.found is found and second.found is None and second.signal is not None
    assert [settings["alpha"] for settings in shown.detection_params_table.settings().values()] == [1e-4, 1e-6]
    assert float(table.item(0, column).text()) == 40 and float(table.item(1, column).text()) == 100
    shown.detect_particles_all_samples()
    assert len(second.particles) == 40 and shown._shown() is first


@pytest.mark.parametrize("method", METHODS)
def test_the_settings_of_the_detection(tmp_path, new_window, reopened, method):
    """They start as in the main window, are used, and come back with the project."""
    run = write_run(tmp_path, "A", points=20000, every=50)
    main, shown = particle_window(new_window, [run], method)
    table = shown.detection_params_table
    assert {**default_settings(), **table.settings_of(run)} == {**default_settings(), "follow_spikes": False}
    changed = {"method": "Automatic", "manual_threshold": 80.0, "min_continuous": 2, "alpha": 1e-5, "sigma": 0.45,
               "iterative": False, "use_window_size": True, "window_size": 3000,
               "follow_spikes": True, "integration_method": "Midpoint", "split_method": "No Splitting", "valley_ratio": 0.3}
    assert set(changed) == set(table.settings_of(run))
    table.change(run, changed)
    assert table.settings_of(run) == changed
    shown.detect_particles_all_samples()
    assert shown.samples[run].found["params"] == changed
    back = method_of(reopened(main, tmp_path / "p.itproj", [run]), method)
    assert back.detection_params_table.settings_of(run) == changed
    assert back.samples[run].particles == shown.samples[run].particles


@pytest.mark.parametrize("method", METHODS)
def test_a_window_size_for_the_background(tmp_path, new_window, method):
    """Its threshold is another one at each point."""
    run = write_run(tmp_path, "A", points=20000, every=50)
    _, shown = particle_window(new_window, [run], method)
    shown.detection_params_table.change(run, {"use_window_size": True, "window_size": 2000})
    shown.detect_particles_all_samples()
    assert np.size(shown.samples[run].found["threshold"]) == 20000
    assert shown.results_table.rowCount() == len(shown.samples[run].particles) == 400


@pytest.mark.parametrize("method", METHODS)
def test_another_isotope_of_a_data_file(tmp_path, new_window, reopened, monkeypatch, method):
    """The project knows how the file is read."""
    path = data_files.write_data_file(tmp_path / "gold 60 nm.csv")
    asked = []
    monkeypatch.setattr("calibration_methods.te_runs.show_csv_structure_dialog", lambda paths, parent: (
        asked.append(paths), data_files.set_up(paths, time_column=data_files.TIME, time_unit="milliseconds"))[1])
    main, shown = particle_window(new_window, [path], method)
    assert shown.all_masses == pytest.approx([55.935, 106.905, 196.967], abs=0.001)
    assert shown.samples[path].duration == pytest.approx(0.2)
    back = method_of(reopened(main, tmp_path / "p.itproj"), method)
    signal = back.samples[path].signal
    assert np.array_equal(signal, shown.samples[path].signal)
    back.handle_isotopes_selected(SILVER)
    assert not np.array_equal(back.samples[path].signal, signal) and asked == [[path]]
    assert back.samples[path].name == "gold 60 nm"


def test_version_1_15_finds_what_it_reads(mass, messages):
    """The parts of a project that it opens the window with."""
    rate_of(mass)
    state = pickle.loads(pickle.dumps(mass.export_project_state()))
    path, *_ = mass.samples
    standards = list(mass.ionic.standards)
    assert state["particle_folder_paths"] == [path] and state["calibration_folder_paths"] == standards
    assert state["folder_meta"][path]["status"] == "Loaded" and state["folder_meta"][path]["is_tofwerk"] is False
    assert state["calibration_meta"][standards[0]]["source_type"] == "folder"
    assert "SegmentInfo" in state["calibration_meta"][standards[0]]["run_info"]
    assert state["sample_name_to_folder"] == {"particles": path}
    assert state["selected_element"]["symbol"] == "Au" and state["selected_element"]["selected_isotope"] == GOLD["Au"][0]
    assert state["folder_diameters"] == {path: 60.0} and state["folder_densities"] == {}
    assert state["concentration_rows"][1] == {"conc": "1.0", "unit": "ppb"}
    assert state["detection_params"][0]["sample_name"] == "particles" and state["detected"]
    assert state["particle_slope"] == state["regression"]["slope"] and state["ionic_calibrated"]
    assert set(state) == {
        "particle_folder_paths", "folder_meta", "sample_name_to_folder", "all_masses", "selected_element",
        "default_diameter", "default_density", "folder_diameters", "folder_densities", "detection_params",
        "detected", "exclusions", "regression", "particle_slope", "calibration_folder_paths",
        "calibration_meta", "concentration_rows", "ionic_method", "ionic_calibrated", "ionic_excl_element",
        "ionic_excl_sample", "ionic_excluded_folders", "transport_rows"}


def test_the_signal_in_a_project(tmp_path):
    """With exactly the same times, and only for the isotope that was stored."""
    path, dwell = tmp_path / "p.itproj", 4.656e-5
    even, uneven = np.arange(99991) * dwell, np.array([0.0, 0.1, 0.1, 0.3])
    arrays = {name: {"channels": {47.94795: np.ones(len(times))}, "time_array": times}
              for name, times in (("even", even), ("uneven", uneven))}
    with zipfile.ZipFile(path, "w") as file:
        index = write_te_samples(file, "mass", list(arrays), arrays, None, None)
    assert np.array_equal(np.arange(99991) * index["even"]["dwell"], even)
    assert index["uneven"]["dwell"] == pytest.approx(0.1)
    assert len(read_te_channel(path, index["even"], 47.948)[0]) == 99991
    with pytest.raises(ValueError, match="No suitable isotope"):
        read_te_channel(path, index["even"], 48.94787)
