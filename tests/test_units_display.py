"""The main window and the Calibration Information dialog follow the app's units.

Values are still computed in fg and nm; only what is shown changes, and it
changes again as soon as the user picks other units.
"""

from typing import ClassVar

import pytest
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

    def find_closest_isotope(self, mass, channels):
        """There is no signal."""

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
    """``{column title: text}`` of the first row of the ionic table."""
    table = dialog.ionic_calibration_table
    return {table.horizontalHeaderItem(c).text(): table.item(0, c).text()
            for c in range(table.columnCount()) if table.item(0, c)}


def test_calibration_info_limits_follow_the_units(qapp, app_units):
    """MDL and SDL are shown in fg and nm, then in pg and µm after a change."""
    from widget.calibration_info import CalibrationInfoDialog
    owner = Owner()
    results = {"Ionic Calibration": {"56Fe": {"zero": {"slope": 1.0, "r_squared": 0.999}}}}
    dialog = CalibrationInfoDialog(results, [], {"56Fe": "Force through zero"}, parent=owner)
    row = limits_row(dialog)
    assert row["MDL\n(fg)"] == "2.00e+03"
    assert row["SDL\n(nm)"] == "45.0"
    app_units.set(ExportUnits(mass_unit="pg", diameter_unit="µm"))
    row = limits_row(dialog)
    assert row["MDL\n(pg)"] == "2.00e+00"
    assert row["SDL\n(µm)"] == "0.0450"
    dialog.close()
