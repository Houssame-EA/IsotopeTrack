"""The calibration windows in the units of the Settings: what is shown changes, not what is saved."""
from __future__ import annotations

import csv
import json

import pytest
from PySide6.QtWidgets import QApplication, QFileDialog, QLineEdit, QStyleOptionViewItem
from test_sensitivity_window import calibrated, runs, texts, window  # noqa: F401
from test_transport_rate_windows import agreed, mass, messages, rate_of, typed  # noqa: F401

from ui.widgets.amounts import AmountBox, amount, typed_text, unit_title
from utils.unit import ExportUnits, units

SMALL = ExportUnits(mass_unit="pg", diameter_unit="µm", concentration_unit="ng/L")

pytestmark = pytest.mark.usefixtures("no_errors")


def shown(table, row, column):
    """The text of a cell on the screen."""
    option, index = QStyleOptionViewItem(), table.model().index(row, column)
    table.itemDelegateForIndex(index).initStyleOption(option, index)
    return option.text


def write(table, row, column, text):
    """Type in a cell as the user does; returns what stood there."""
    index = table.model().index(row, column)
    delegate = table.itemDelegateForIndex(index)
    editor = delegate.createEditor(table.viewport(), QStyleOptionViewItem(), index)
    assert isinstance(editor, QLineEdit)
    delegate.setEditorData(editor, index)
    before = editor.text()
    editor.setText(text)
    delegate.setModelData(editor, table.model(), index)
    editor.deleteLater()
    return before


def titles(table):
    return [table.horizontalHeaderItem(column).text() for column in range(table.columnCount())]


def test_titles():
    assert unit_title("Slope (cps/ppb)") == "Slope (cps/ppb)" and unit_title("Conc. (ng/L)") == "Conc. (ng/L)"
    units.set(SMALL)
    assert unit_title("Slope (cps/ppb)") == "Slope (cps per ng/L)"
    assert unit_title("Particle Volume (nm³)") == "Particle Volume (µm³)"
    assert unit_title("Particle Mass (fg)") == "Particle Mass (pg)"
    assert amount(10.0, "concentration") == "10000 ng/L"
    assert typed_text("-1", "concentration") == "-1" and typed_text("250", "concentration") == "0.25"
    units.set(ExportUnits(concentration_unit="ppm"))
    assert unit_title("Conc. (ng/L)") == "Conc. (ppm)" and unit_title("LOD (ppb)") == "LOD (ppm)"


def test_the_sensitivity_window(window, runs, tmp_path, monkeypatch):  # noqa: F811
    before = calibrated(window, runs)
    saved, results = window.table.content(), window.results_tab.results_table
    window.results_tab.list_results()
    row = next(row for row in range(results.rowCount()) if results.item(row, 1).text() == "Simple linear")
    slope = results.item(row, 2).value
    window.unit_combo.setCurrentText("ng/L")
    window.unit_combo.textActivated.emit("ng/L")
    assert units.unit("concentration") == "ng/L"
    assert titles(window.table)[1] == "56Fe [ng/L]" and shown(window.table, 3, 1) == "10000"
    assert shown(window.table, 3, 0) == "Std 10 ppb"
    assert titles(results)[2] == "Slope (cps per ng/L)" and titles(results)[7:] == ["LOD (ng/L)", "LOQ (ng/L)"]
    assert results.item(row, 2).value == pytest.approx(slope / 1000)
    assert window.results_tab.calibration_widget._x[-1] == pytest.approx(10000)
    assert window.table.content() == saved

    assert write(window.table, 2, 1, "5000") == "5000"
    assert window.table.item(2, 1).text() == "5.0"
    write(window.table, 2, 1, "-1")
    assert window.table.item(2, 1).text() == shown(window.table, 2, 1) == "-1"
    write(window.table, 2, 1, "5000")
    window.calculate_calibration()
    assert {name: found["simple"]["slope"] for name, found in window.fits.results.items()} == before

    path = tmp_path / "results.csv"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(path), ""))
    monkeypatch.setattr("calibration_methods.te_common.QMessageBox.information", lambda *a: None)
    window.results_tab.export_results()
    head, first, *_ = csv.reader(path.open(encoding="utf-8"))
    assert head[2] == "Slope (cps per ng/L)" and float(first[2]) == pytest.approx(
        window.fits.results["56Fe"]["zero"]["slope"] / 1000, rel=1e-5)


def test_copy_and_paste_in_the_chosen_unit(window, runs):  # noqa: F811
    calibrated(window, runs)
    units.set(SMALL)
    window.table.setCurrentCell(3, 1)
    window.table.copy()
    assert QApplication.clipboard().text() == "10000"
    QApplication.clipboard().setText("2500\t-1")
    window.table.paste()
    assert texts(window)["Std 10 ppb"] == ["2.5", "-1.0", "10.0"]


def test_a_slope_that_is_typed():
    box = AmountBox("slope", " cps/ppb")
    box.setRange(1e-4, 1e15)
    box.setDecimals(4)
    box.setValue(40123.4567)
    changes = []
    box.valueChanged.connect(changes.append)
    units.set(SMALL)
    assert box.text() == "40.1234567 cps per ng/L" and box.value() == 40123.4567 and not changes
    box.interpretText()
    assert not changes
    box.lineEdit().setText("50 cps per ng/L")
    assert box.hasAcceptableInput()
    box.interpretText()
    assert box.value() == 50000 and changes == [50000]
    units.set(ExportUnits())
    assert box.text() == "50000.0000 cps/ppb"


def test_the_mass_method(mass, messages):  # noqa: F811
    before = rate_of(mass)
    table, state = mass.file_info_table, json.dumps(mass.export_project_state(), default=str, sort_keys=True)
    units.set(SMALL)
    assert titles(table)[1] == "Diameter (µm)"
    nominal = float(table.item(0, 1).text())
    assert float(shown(table, 0, 1)) == pytest.approx(nominal / 1000)
    assert mass.regression_plot.axis_name("bottom")[1] == "pg"
    assert mass.diameter_distribution_plot.axis_name("bottom")[1] == "µm"
    assert json.dumps(mass.export_project_state(), default=str, sort_keys=True) == state
    write(table, 0, 1, f"{nominal / 1000:g}")
    assert float(table.item(0, 1).text()) == nominal
    assert rate_of(mass) == pytest.approx(before)
