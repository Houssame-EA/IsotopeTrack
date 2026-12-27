"""The main window and the Calibration Information dialog follow the app's units.

Values are still computed in fg and nm; only what is shown changes, and it
changes again as soon as the user picks other units.
"""

from typing import ClassVar

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QWidget

import utils.unit as unit_mod
from core.model import Calibration, Isotope
from utils.unit import ExportUnits


@pytest.fixture
def app_units():
    """The app's units, starting from the base units (see ``conftest.py``)."""
    return unit_mod.units


@pytest.fixture(scope="module")
def qapp():
    """The Qt application."""
    return QApplication.instance() or QApplication([])


class Window:
    """The parts of the main window that the summary reads.

    One Fe particle of 2000 counts, with a slope of 2 and a transport rate
    of 1 µL/s, is 1000 fg of iron.
    """

    current_sample = "S"
    open_isotope = Isotope(55.9349, "Fe")
    data_by_sample: ClassVar = {"S": {}}
    sample_detected_peaks: ClassVar = {"S": {"56Fe": [{"total_counts": 2000.0}]}}
    element_thresholds: ClassVar = {}
    calibration = Calibration(
        {"Ionic Calibration": {"56Fe": {"zero": {"slope": 2000.0}}}}, transport_rate=1.0)

    def particles_per_ml(self, sample, count, isotope):
        """The volume is not known."""
        return 0.0


def test_the_summary_shows_the_chosen_mass_unit(qapp, app_units):
    """Its masses read 1000 fg by default and 1 pg in picograms."""
    from ui.panels.summary import SummaryPanel
    window = Window()
    panel = SummaryPanel(window)
    panel.refresh()
    assert "Total Mass (fg)" in panel.label.text() and "1000.00000" in panel.label.text()
    app_units.set(ExportUnits(mass_unit="pg"))
    panel.refresh()
    assert "Mean Mass (pg)" in panel.label.text() and "1.00000" in panel.label.text()
    assert "(fg)" not in panel.label.text()


def test_the_main_window_shows_the_summary_again_when_the_units_change(project_window, app_units):
    label = project_window.summary_panel.label
    assert "Mean Mass (fg)" in label.text()
    app_units.set(ExportUnits(mass_unit="ng"))
    assert "Mean Mass (ng)" in label.text()


class Owner(QWidget):
    """The main window as the Calibration Information dialog sees it."""

    def __init__(self):
        super().__init__()
        self.current_sample = "S"
        self.element_thresholds = {"S": {}}
        self.element_limits = {"S": {"56Fe": {"MDL": 2000.0, "MQL": 4000.0,
                                                    "SDL": 45.0, "SQL": 60.0}}}

    def calculate_mass_limits(self):
        """Keep the limits as they are."""


def limits_row(dialog):
    """``{column title: text}`` of the first isotope."""
    shown = dialog.shown
    return {shown.headerData(c, Qt.Orientation.Horizontal): shown.index(0, c).data()
            for c in range(shown.columnCount())}


def test_calibration_info_limits_follow_the_units(qapp, app_units):
    """MDL and SDL are shown in fg and nm, then in pg and µm after a change."""
    from ui.dialogs.calibration_info import CalibrationInfoDialog
    owner = Owner()
    results = {"Ionic Calibration": {"56Fe": {"zero": {"slope": 1.0, "r_squared": 0.999}}}}
    dialog = CalibrationInfoDialog(results, [], {"56Fe": "Force through zero"}, parent=owner)
    row = limits_row(dialog)
    assert row["MDL (fg)"] == "2e+03"
    assert row["SDL (nm)"] == "45"
    app_units.set(ExportUnits(mass_unit="pg", diameter_unit="µm"))
    row = limits_row(dialog)
    assert row["MDL (pg)"] == "2"
    assert row["SDL (µm)"] == "0.045"
    dialog.close()


def test_calibration_info_sorts_numbers_and_finds_isotopes(qapp, app_units, tmp_path):
    """The columns were sorted as texts, so that 107Ag came before 23Na."""
    from ui.dialogs.calibration_info import COLUMNS, CalibrationInfoDialog
    results = {"Ionic Calibration": {
        "107Ag": {"zero": {"slope": 2.0e4, "r_squared": 0.97}}, "23Na": {"zero": {"slope": 900.0, "r_squared": 0.85}},
        "56Fe": {"zero": {"slope": 3.0e3, "r_squared": 0.999}}, "197Au": {"manual": {"slope": 10.0}}},
        "Mass Method": {"transport_rate": 0.02}, "Weight Method": {"transport_rate": 0.04}}
    owner = Owner()
    dialog = CalibrationInfoDialog(results, ["Mass Method"], {"197Au": "Manual"}, parent=owner)

    def names():
        return [dialog.shown.index(row, 0).data() for row in range(dialog.shown.rowCount())]

    assert names() == ["²³Na", "⁵⁶Fe", "¹⁰⁷Ag", "¹⁹⁷Au"]
    dialog.table.sortByColumn([column.key for column in COLUMNS].index("slope"), Qt.SortOrder.AscendingOrder)
    assert names() == ["¹⁹⁷Au", "²³Na", "⁵⁶Fe", "¹⁰⁷Ag"]
    dialog.which.setCurrentIndex(1)
    assert names() == ["²³Na", "¹⁰⁷Ag"] and "(2)" in dialog.which.currentText()
    dialog.search_box.setText("107")
    assert names() == ["¹⁰⁷Ag"]
    assert dialog.average_transport_rate == 0.02
    dialog.ticks["Weight Method"].setChecked(True)
    assert owner.average_transport_rate == pytest.approx(0.03)
    dialog.write_to(str(tmp_path / "info.csv"))
    text = (tmp_path / "info.csv").read_text(encoding="utf-8")
    assert "107Ag,Force through zero,0.97" in text and "56Fe" not in text
    dialog.reject()
