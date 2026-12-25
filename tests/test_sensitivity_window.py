"""The standards of the Sensitivity window: how they are read, shown, saved and calibrated with."""
from __future__ import annotations

import csv

import data_files
import numpy as np
import pytest
from nu_run import MASSES, write_run
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QTableWidgetItem

from calibration_methods import ionic_runs, te_runs
from calibration_methods.ionic_CAL import IonicCalibrationWindow
from core.model import Isotope
from ui.dialogs import open_data

IRON, SILVER, GOLD = (Isotope.named(name) for name in ("56Fe", "107Ag", "197Au"))
ALL = {isotope.element: [isotope.mass] for isotope in (IRON, SILVER, GOLD)}
PPB = {"Blank": 0.2, "Std 1 ppb": 2.0, "Std 5 ppb": 10.0, "Std 10 ppb": 20.0}
"""Mean counts of the standards."""


@pytest.fixture
def runs(tmp_path):
    """Four standards, each measured during 0.2 s."""
    return [write_run(tmp_path, f"10-0{n}-00", points=4000, seed=n, mean=mean, called=name)
            for n, (name, mean) in enumerate(PPB.items())]


@pytest.fixture
def window(monkeypatch):
    """The window without a main window; a message box fails the test."""
    QApplication.instance() or QApplication([])
    for kind in ("critical", "warning", "question", "information"):
        monkeypatch.setattr(QMessageBox, kind, lambda *a: pytest.fail(str(a[2:])))
    window = IonicCalibrationWindow()
    yield window
    window.data_modified = False
    window.close()
    window.deleteLater()


def texts(window):
    """The concentrations of each standard, by its name."""
    return {name: found for name, *found in window.table.content()["table_data"][1:]}


def slopes(window):
    """The slope of the simple line of each isotope."""
    return {isotope: found["simple"]["slope"] for isotope, found in window.fits.results.items()}


def calibrated(window, runs, isotopes=ALL):
    """Calibrate with the concentrations in the names of the runs."""
    window.add_standards(runs)
    window.on_selection_confirmed(isotopes)
    window.calculate_calibration()
    return slopes(window)


def test_a_calibration(window, runs, no_errors):
    """2 counts for 1 ppb during 50 µs are 40000 counts/s per ppb."""
    found = calibrated(window, runs)
    assert found == {isotope.name: pytest.approx(40000, rel=0.02) for isotope in (IRON, SILVER, GOLD)}
    assert texts(window) == {"Blank": ["0"] * 3, "Std 1 ppb": ["1.0"] * 3,
                             "Std 5 ppb": ["5.0"] * 3, "Std 10 ppb": ["10.0"] * 3}
    assert window.tab_widget.currentWidget() is window.results_tab and window.data_modified


def test_isotopes_that_a_standard_was_not_measured_with(window, runs, tmp_path, no_errors):
    """They are not calibrated with it. The signal of the closest mass was taken, here that of silver."""
    runs[1] = write_run(tmp_path, "other", points=4000, mean=300.0, masses=(55.935, 106.905), called="Std 1 ppb")
    window.use_isotopes(ALL)
    window.add_standards(runs)
    window.auto_fill_concentrations()
    assert texts(window)["Std 1 ppb"] == ["1.0", "1.0", "–"]
    window.table.selectRow(1)
    window.table.set_selected(3)
    window.table.setCurrentCell(1, 1)
    QApplication.clipboard().setText("7\t8\t9")
    window.table.paste()
    assert texts(window)["Std 1 ppb"] == ["7.0", "8.0", "–"]
    assert "not measured" in window.table.item(1, 3).toolTip()
    window.table.cellClicked.emit(1, 3)
    plot = window.count_vs_time_widget
    assert plot.plotItem.titleLabel.text == "197Au was not measured in Std 1 ppb" and not plot.listDataItems()
    window.calculate_calibration()
    assert window.fits.results["197Au"]["folders"] == [runs[0], *runs[2:]]
    assert slopes(window)["197Au"] == pytest.approx(40000, rel=0.02)


def test_time_ranges_are_left_out_of_the_fit(window, runs):
    """Of one isotope or of all, until they are taken away again."""
    before = calibrated(window, runs)
    plot = window.count_vs_time_widget
    window.show_signal(runs[3], "56Fe")
    plot.add_exclusion_region(0.05, 0.10, scope="element")
    plot.add_exclusion_region(0.15, 0.30, scope="sample")
    window.show_signal(runs[3], "197Au")
    assert plot.get_exclusion_regions() == [(0.15, 0.30, "sample")]
    window.show_signal(runs[2], "56Fe")
    assert plot.get_exclusion_regions() == []
    window.calculate_calibration()
    time = window.standards[runs[3]].time
    kept = ((time < 0.05) | (time > 0.10)) & (time < 0.15)
    signal = window.standards[runs[3]].signal_of(IRON)
    assert window.fits.results["56Fe"]["y"][3] == pytest.approx(signal[kept].mean() / 5e-5)
    window.show_signal(runs[3], "56Fe")
    plot.clear_exclusion_regions()
    window.calculate_calibration()
    assert slopes(window) == before


def test_new_standards_and_isotopes(window, runs):
    """What was typed stays. A new isotope takes the concentration from the names, a new standard none."""
    window.add_standards(runs[:2])
    window.use_isotopes({"Fe": [IRON.mass]})
    window.table.setItem(1, 1, QTableWidgetItem("1.5"))
    window.add_standards(runs[1:])
    window.use_isotopes({"Au": [GOLD.mass], "Fe": [IRON.mass]})
    assert texts(window) == {"Blank": ["0", "0"], "Std 1 ppb": ["1.5", "1.0"],
                             "Std 5 ppb": ["-1", "5.0"], "Std 10 ppb": ["-1", "10.0"]}
    window.auto_fill_concentrations()
    assert [row[0] for row in texts(window).values()] == ["0", "1.5", "5.0", "10.0"]


def test_a_standard_that_names_its_elements(window, tmp_path):
    """Also when the isotopes are chosen after it: iron only, not every isotope."""
    window.add_standards([write_run(tmp_path, str(n), called=name)
                          for n, name in enumerate(("Fe_10 ppb", "Mix 500 ng/L", "x"))])
    window.use_isotopes(ALL)
    assert texts(window) == {"Fe_10 ppb": ["10.0", "-1", "-1"], "Mix 500 ng/L": ["0.5"] * 3, "x": ["-1"] * 3}


def test_copy_and_paste(window, runs):
    calibrated(window, runs)
    window.data_modified = False
    window.table.setCurrentCell(2, 1)
    window.table.selectRow(2)
    QTest.keySequence(window.table, QKeySequence(QKeySequence.StandardKey.Copy))
    assert QApplication.clipboard().text() == "Std 5 ppb\t5.0\t5.0\t5.0" and not window.data_modified
    window.table.setCurrentCell(3, 1)
    QApplication.clipboard().setText("2\tx\n3")
    QTest.keySequence(window.table, QKeySequence(QKeySequence.StandardKey.Paste))
    assert texts(window)["Std 10 ppb"] == ["2.0", "10.0", "10.0"] and window.data_modified


def test_removing_standards(window, runs, monkeypatch):
    """Their fits go, and the next calculation has the others."""
    calibrated(window, runs)
    window.results_tab.toggle_point(3)
    window.table.clearSelection()
    window.table.item(3, 1).setSelected(True)
    monkeypatch.setattr("calibration_methods.ionic_CAL.confirm_remove_samples", lambda *a: True)
    window.remove_selected_samples()
    assert list(window.standards) == runs[:3] and list(texts(window)) == list(PPB)[:3]
    assert window.fits.results == {} and window.results_tab.results_table.rowCount() == 0
    window.calculate_calibration()
    assert window.fits.results["56Fe"]["folders"] == runs[:3] and window.fits.left_out == {}


def test_data_files_with_the_same_name(window, tmp_path, monkeypatch):
    """Both are standards; the second one took the place of the first one."""
    paths = [data_files.write_data_file(tmp_path / folder / "5 ppb.csv", data_files.table(seed=n))
             for n, folder in enumerate("AB")]
    monkeypatch.setattr(ionic_runs, "show_csv_structure_dialog", lambda files, parent: data_files.set_up(
        files, time_column=data_files.TIME, time_unit="milliseconds"))
    window.use_isotopes(ALL)
    window.add_standards(paths)
    assert list(window.standards) == paths and window.table.rowCount() == 2
    signals = [standard.signal_of(IRON) for standard in window.standards.values()]
    assert [np.array_equal(signal, data_files.table(seed=n)["56Fe"]) for n, signal in enumerate(signals)] == [True] * 2
    monkeypatch.setattr(ionic_runs, "show_csv_structure_dialog", lambda *a: None)
    window.add_standards([data_files.write_data_file(tmp_path / "C.csv")])
    assert len(window.standards) == 2


def test_a_run_that_cannot_be_read(window, runs, tmp_path, monkeypatch):
    """The others are there, and one message tells which one is not."""
    told = []
    monkeypatch.setattr(open_data, "show_not_read", lambda window, problems: told.append(problems))
    (tmp_path / "empty").mkdir()
    window.add_standards([runs[0], str(tmp_path / "empty"), runs[1], runs[0]])
    assert list(window.standards) == runs[:2]
    assert [[path for path, _ in problems] for problems in told] == [[str(tmp_path / "empty")]]


@pytest.mark.parametrize("answer, added", [("add", 2), (None, 0)])
def test_runs_with_other_masses(window, runs, tmp_path, monkeypatch, answer, added):
    """One question for all of them, not one for each."""
    asked = []
    monkeypatch.setattr(open_data, "ask_about_masses", lambda window, other, own_window: asked.append(
        (other.common, own_window)) or answer)
    window.add_standards(runs[:2])
    window.add_standards([write_run(tmp_path, name, masses=(23.0, 24.0, 106.905)) for name in "XY"])
    assert asked == [(1, False)] and len(window.standards) == 2 + added == window.table.rowCount()


def test_nothing_is_added_after_a_cancel(window, runs, monkeypatch):
    monkeypatch.setattr(te_runs.QProgressDialog, "wasCanceled", lambda dialog: True)
    window.add_standards(runs)
    assert window.standards == {} and window.table.rowCount() == 0 and not window.data_modified


def test_the_isotopes_are_chosen_with_confirm(window, runs):
    """A click in the periodic table alone does not add an isotope to every sample of the main window."""
    window.add_standards(runs[:1])
    window.use_isotopes({"Fe": [IRON.mass]})
    told = []
    window.isotopes_selection_changed.connect(told.append)
    window.show_periodic_table()
    table = window.periodic_table
    marked = {symbol for symbol, button in table.buttons.items()
              if button.isotope_display and button.isotope_display.selected_isotopes}
    assert marked == {"Fe"} and told == []
    gold = table.buttons["Au"].isotope_display
    gold.on_isotope_clicked(gold.mass_labels[GOLD.mass], GOLD.mass)
    assert told == [] and window.selected_isotopes == {"Fe": [IRON.mass]}
    table.confirm_selections()
    assert told == [{"Fe": [IRON.mass], "Au": [GOLD.mass]}] and window.table.columnCount() == 3
    window.show_periodic_table()
    assert window._chooser.isVisible()
    window._chooser.close()


def save(window, path, monkeypatch):
    """Write a session file."""
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(path), ""))
    assert window.save_session() and not window.data_modified


def test_a_session_file(window, runs, tmp_path, monkeypatch):
    """It has no signals: the runs find their row by the name when they are loaded again."""
    calibrated(window, runs)
    window.results_tab.toggle_point(3)
    window.manual_tab._rows["197Au"][0].setChecked(True)
    window.table.setItem(1, 1, QTableWidgetItem("1.5"))
    save(window, tmp_path / "session", monkeypatch)
    before, shown = slopes(window), texts(window)

    other = IonicCalibrationWindow()
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(tmp_path / "session.csv"), ""))
    other.load_session()
    assert texts(other) == shown and slopes(other) == before and other.standards == {}
    assert other.selected_isotopes == ALL and other.fits.left_out == {"56Fe": {runs[3]}}
    assert other.manual_tab._rows["197Au"][0].isChecked()
    other.calculate_calibration()
    assert slopes(other) == before
    other.add_standards(runs[2:])
    assert texts(other) == shown and other.table.concentrations()["56Fe"] == {runs[2]: 5.0, runs[3]: 10.0}
    other.add_standards(runs[:2])
    other.calculate_calibration()
    assert other.table.rowCount() == 4 and other.fits.results["56Fe"]["x"] == [0.0, 1.5, 5.0, 10.0]
    other.data_modified = False
    other.deleteLater()


def test_the_file_with_the_first_seconds(window, runs, tmp_path, monkeypatch):
    """The isotopes have their name of the app, and one that was not measured is not in it."""
    runs[1] = write_run(tmp_path, "other", points=4000, masses=MASSES[:3], called="Std 1 ppb")
    calibrated(window, runs[:3])
    save(window, tmp_path / "a.b.csv", monkeypatch)
    with open(tmp_path / "a.b_summary_5sec.csv", encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert [(row["sample_name"], row["isotope_key"], row["isotope_label"]) for row in rows] == [
        (sample, name, name) for sample in ("Blank", "Std 1 ppb", "Std 5 ppb")
        for name in ("56Fe", "107Ag", "197Au") if (sample, name) != ("Std 1 ppb", "197Au")]
    silver = rows[-2]
    signal = window.standards[runs[2]].signal_of(SILVER)
    assert float(silver["mean_counts_5sec"]) == pytest.approx(np.mean(signal))
    assert float(silver["mean_cps_5sec"]) == pytest.approx(np.mean(signal) / 5e-5)
    assert (silver["five_sec_points"], silver["data_points_5sec"]) == ("4000", "4000")


def test_a_large_session_file(window, tmp_path, monkeypatch):
    """A cell of more than a million characters could be written, but not read."""
    window.fits.results = {"56Fe": {"folders": ["x" * 1_100_000], "x": [1.0], "y": [2.0], "y_std": [0.1]}}
    save(window, tmp_path / "large.csv", monkeypatch)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(tmp_path / "large.csv"), ""))
    window.load_session()
    assert len(window.fits.results["56Fe"]["folders"][0]) == 1_100_000


def test_what_is_no_session_file(window, tmp_path, monkeypatch):
    told = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *a: told.append(a[2]))
    for text in ("", "a,b\n1,2\n"):
        (tmp_path / "x.csv").write_text(text)
        monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(tmp_path / "x.csv"), ""))
        window.load_session()
    assert len(told) == 2 and "not a session file" in told[0]


def test_a_project_keeps_the_time_ranges_and_the_table(tmp_path, runs, new_window, reopened):
    """Without the runs, and next to a row of a session file that has no run."""
    main = new_window()
    main.open_ionic_calibration()
    shown = main.ionic_calibration_window
    before = calibrated(shown, runs)
    shown.show_signal(runs[3], "56Fe")
    shown.count_vs_time_widget.add_exclusion_region(0.05, 0.10, scope="element")
    shown.count_vs_time_widget.add_exclusion_region(0.15, 0.30, scope="sample")
    shown.table.insertRow(0)
    shown.table.setItem(0, 0, QTableWidgetItem("no run"))
    assert main.unsaved_changes
    other = reopened(main, tmp_path / "p.itproj", runs)
    other.open_ionic_calibration()
    again = other.ionic_calibration_window
    assert texts(again) == {name: [text] * 3 for name, text in zip(PPB, ("0", "1.0", "5.0", "10.0"))}
    assert slopes(again) == before and not again.data_modified and not other.unsaved_changes
    assert [region["bounds"] for region in again.standards[runs[3]].regions] == [(0.05, 0.10), (0.15, 0.30)]
    again.calculate_calibration()
    assert again.fits.results["56Fe"]["y"][:3] == shown.fits.results["56Fe"]["y"][:3]
    assert again.fits.results["56Fe"]["y"][3] != shown.fits.results["56Fe"]["y"][3]


def test_the_question_about_changes(window, runs, tmp_path, monkeypatch):
    """The window stays open when the user cancels it, or the file dialog after it."""
    window.add_standards(runs[:1])
    window.show()
    buttons = QMessageBox.StandardButton
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: ("", ""))
    for answer, closed in ((buttons.Cancel, False), (buttons.Yes, False), (buttons.No, True)):
        monkeypatch.setattr(QMessageBox, "question", lambda *a, answer=answer: answer)
        assert window.close() == closed


def test_the_fits_of_an_old_project(new_window, no_errors):
    """The main window has them without points or standards. They are shown, and can be typed over."""
    main = new_window()
    main.handle_isotopes_selected(ALL)
    fit = {"slope": 100.0, "intercept": 0.0, "r_squared": 0.99, "bec": 0.0, "lod": 1.0, "loq": 3.0}
    main.handle_calibration_result("Ionic Calibration", {
        "results": {name: {"zero": dict(fit), "weighted": dict(fit), "density": None} for name in ("56Fe", "197Au")},
        "method_preferences": {"56Fe": "Weighted"}})
    main.open_ionic_calibration()
    shown = main.ionic_calibration_window
    table = shown.results_tab.results_table
    assert [table.item(0, column).text() for column in range(3)] == ["56Fe", "Weighted", "1.000000e+02 cps/ppb"]
    shown.manual_tab._rows["56Fe"][0].setChecked(True)
    shown.manual_tab._rows["56Fe"][1].setValue(200.0)
    assert main.calibration.fit("56Fe")[1]["slope"] == 200.0 and table.item(0, 1).text() == "Manual"
    shown.show_periodic_table()
    shown._chooser.close()
