"""The slopes that are typed by hand in the Sensitivity window.

Such a slope replaces the fits of an isotope, so it feeds every mass that is
worked out later. These tests use the real widgets: the Override box and the
slope of an isotope in its own tab, the buttons for all of them, and the slope
next to the plot. Each way leaves one record with its slope, line, LOD and LOQ.
"""
import math

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from calibration_methods.ionic_CAL import IonicCalibrationWindow
from calibration_methods.ionic_results import r_squared_text
from core.calibration.regression import run_all_fits_on_subset

FE = '56Fe'
CE = '140Ce'


@pytest.fixture
def window():
    """The window with two isotopes that were calibrated with five standards."""
    QApplication.instance() or QApplication([])
    w = IonicCalibrationWindow()
    x = np.array([0.0, 1.0, 5.0, 10.0, 20.0])
    for key, slope in ((FE, 1200.0), (CE, 800.0)):
        y_std = np.array([50.0, 60.0, 70.0, 80.0, 90.0])
        rec = run_all_fits_on_subset(x, slope * x + 300.0, y_std, np.ones(x.size, bool), 7.87)
        rec['folders'] = [f's{i}' for i in range(x.size)]
        w.fits.results[key] = rec
        w.fits.chosen[key] = 'Simple linear'
    w.use_isotopes({'Fe': [55.9349], 'Ce': [139.9054]})
    yield w
    w.data_modified = False
    w.deleteLater()


def row_of(window, isotope):
    """The Override box and the slope of an isotope in the tab of the slopes."""
    return window.manual_tab._rows[isotope]


def show(window, isotope):
    """Choose the isotope whose fit is shown."""
    combo = window.results_tab.element_isotope_combo
    combo.setCurrentIndex(combo.findData(isotope))


def assert_consistent(window, isotope, slope):
    """The record, the line and the limits belong to the slope, and the row shows it."""
    found = window.fits.results[isotope]
    record = found['manual']
    assert record['slope'] == pytest.approx(slope) == window.fits.typed[isotope]['slope']
    assert record['y_fit'] == pytest.approx((slope * np.asarray(found['x'])).tolist())
    assert record['lod'] == pytest.approx(3.0 * 50.0 / slope)
    assert record['loq'] == pytest.approx(10.0 * 50.0 / slope)
    assert math.isnan(record['r_squared'])
    box, value = row_of(window, isotope)
    assert box.isChecked() and value.isEnabled() and value.value() == pytest.approx(slope)


def test_ticking_override_applies_the_fitted_slope(window):
    """Ticking the box must create the override; it used to delete it."""
    box, value = row_of(window, FE)
    assert not value.isEnabled() and value.value() == pytest.approx(1200.0)
    box.setChecked(True)
    assert window.fits.chosen[FE] == 'Manual' and FE in window.fits.typed
    assert_consistent(window, FE, window.fits.results[FE]['simple']['slope'])


def test_editing_the_slope_updates_line_and_limits(window):
    box, value = row_of(window, FE)
    box.setChecked(True)
    value.setValue(1500.0)
    assert_consistent(window, FE, 1500.0)


def test_unticking_returns_to_a_fitted_method(window):
    box, value = row_of(window, FE)
    box.setChecked(True)
    box.setChecked(False)
    assert FE not in window.fits.typed and 'manual' not in window.fits.results[FE]
    assert window.fits.chosen[FE] in ('Force through zero', 'Simple linear', 'Weighted')
    assert not value.isEnabled()


def test_inline_slope_and_tab_stay_in_sync(window):
    """The slope next to the plot and the one in the row are one value."""
    show(window, FE)
    tab = window.results_tab
    tab.calibration_method_combo.setCurrentText('Manual')
    assert FE in window.fits.typed and tab.manual_slope_input.isVisibleTo(tab)
    tab.manual_slope_input.setValue(999.0)
    tab.manual_slope_input.editingFinished.emit()
    assert_consistent(window, FE, 999.0)
    row_of(window, FE)[1].setValue(1001.0)
    assert tab.manual_slope_input.value() == 1001.0
    tab._match_fit()
    assert_consistent(window, FE, 1200.0)


def test_the_main_window_gets_every_manual_slope(window):
    """Ticking, typing and unticking, in the tab, for all isotopes and next to the plot."""
    got = []
    window.calibration_completed.connect(lambda _, found: got.append(
        (found["method_preferences"][FE], found["results"][FE].get("manual", {}).get("slope"))))
    box, value = row_of(window, FE)
    box.setChecked(True)
    value.setValue(1500.0)
    assert got == [("Manual", pytest.approx(1200.0)), ("Manual", 1500.0)]
    box.setChecked(False)
    assert len(got) == 3 and got[-1][0] != "Manual" and got[-1][1] is None
    window.manual_tab.global_manual_slope_input.setValue(42.0)
    window.manual_tab.apply_global_slope_to_all()
    assert len(got) == 4 and got[-1] == ("Manual", 42.0)
    show(window, FE)
    window.results_tab.manual_slope_input.setValue(1600.0)
    window.results_tab.manual_slope_input.editingFinished.emit()
    assert len(got) == 5 and got[-1] == ("Manual", 1600.0)


def test_a_manual_slope_stays_when_a_standard_is_left_out(window):
    """Its LOD follows the lowest standard that is left."""
    window.fits.type_slope(FE, 1500.0)
    show(window, FE)
    window.results_tab.toggle_point(0)
    found = window.fits.results[FE]
    assert found["excluded_folders"] == ["s0"] and window.fits.chosen[FE] == "Manual"
    assert found["manual"]["slope"] == 1500.0
    assert found["manual"]["lod"] == pytest.approx(3.0 * 60.0 / 1500.0)


def test_override_all_and_apply_to_overridden(window):
    tab = window.manual_tab
    tab.global_manual_slope_input.setValue(42.0)
    tab.apply_global_slope_to_all()
    for isotope in (FE, CE):
        assert_consistent(window, isotope, 42.0)
    row_of(window, CE)[0].setChecked(False)
    tab.global_manual_slope_input.setValue(77.0)
    tab.apply_global_slope_to_checked()
    assert_consistent(window, FE, 77.0)
    assert CE not in window.fits.typed


def test_a_slope_before_there_are_fits():
    """It starts from the slope for all isotopes, and stays when the fits come."""
    QApplication.instance() or QApplication([])
    w = IonicCalibrationWindow()
    w.use_isotopes({'Fe': [55.9349]})
    box, value = row_of(w, FE)
    assert value.value() == w.manual_tab.first_slope() == 10.0
    box.setChecked(True)
    value.setValue(1000.0)
    assert math.isnan(w.fits.typed[FE]['lod'])
    w.fits.calculate({FE: [('a', 0.0, 10.0, 5.0), ('b', 1.0, 900.0, 30.0), ('c', 2.0, 1800.0, 40.0)]},
                     ['a', 'b', 'c'], 'Weighted')
    record = w.fits.results[FE]['manual']
    assert record['slope'] == 1000.0 and record['lod'] == pytest.approx(3.0 * 5.0 / 1000.0)
    assert w.fits.chosen == {FE: 'Manual'}
    w.data_modified = False
    w.deleteLater()


def test_a_slope_has_no_r_squared():
    assert r_squared_text(float('nan')) == r_squared_text(None) == '—'
    assert r_squared_text(0.99951) == '0.9995'
