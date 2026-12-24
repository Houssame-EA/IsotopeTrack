"""What follows from the calibration of a project: fits, limits, and the main window."""

from __future__ import annotations

import math
import pathlib

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from calibration_methods import calibration_registry
from core.calibration.limits import detection_limits
from core.calibration.sensitivity import SENSITIVITY, counts_per_fg, fit_in_use
from core.model import Calibration

PROJECT = pathlib.Path(__file__).parent / "data" / "old_project_v2.itproj"
FE, AU = "Fe-55.9349", "Au-196.9666"
FITS = {"zero": {"slope": 2000.0, "r_squared": 0.99}, "weighted": {"slope": 4000.0, "r_squared": 0.98}}


@pytest.mark.parametrize("results, chosen, name", [
    (FITS, "Weighted", "Weighted"),
    (FITS, None, "Force through zero"),
    (FITS, "a name nobody knows", "Force through zero"),
    (FITS, "Manual", "Weighted"),
    ({"zero": {}, "manual": {"slope": 4.0}}, "Force through zero", "Manual"),
    ({"zero": {}}, "Weighted", ""),
    ({"density": 7.9}, "Weighted", ""),
    (None, "Weighted", ""),
])
def test_the_fit_in_use(results, chosen, name):
    """The chosen fit, else the next one the isotope has; an empty one is no fit."""
    found, fit = fit_in_use(results, chosen)
    assert found == name and bool(fit) == bool(name)


def test_counts_of_one_femtogram():
    """1 µg/L is 1000 fg/µL: at 0.01 µL/s, 10 fg arrive each second."""
    assert counts_per_fg({"slope": 2000.0}, 0.01) == pytest.approx(200.0)
    assert counts_per_fg({"slope": np.array([2000.0])}, np.array([0.01])) == pytest.approx(200.0)
    for fit, rate in (({}, 0.01), ({"slope": 2000.0}, 0), ({"slope": 2000.0}, None)):
        assert counts_per_fg(fit, rate) is None


def test_limits_of_an_isotope():
    """From counts above the background to mass, size and concentration."""
    found = {"LOD_MDL": 10.0, "threshold": 12.0, "background": 4.0}
    limits = detection_limits(found, {"slope": 2000.0}, 0.01, dwell_s=1e-3, density=7.874)
    assert limits["MDL"] == pytest.approx(10.0 / 200)
    assert limits["MQL"] == pytest.approx(limits["MDL"] * 10 / 3)
    volume = math.pi / 6 * (limits["SDL"] * 1e-7) ** 3
    assert volume * 7.874 * 1e15 == pytest.approx(limits["MDL"])
    assert limits["background_cps"] == pytest.approx(4000.0)
    assert limits["background_ppt"] == pytest.approx(4000.0 / 2000.0 * 1000)
    assert limits["background_sd_ppt"] == pytest.approx(2000.0 / 2000.0 * 1000)
    no_net = detection_limits({"threshold": 12.0, "background": 4.0}, {"slope": 2000.0}, 0.01)
    assert no_net["MDL"] == pytest.approx(8.0 / 200) and math.isnan(no_net["SDL"])
    assert no_net["background_cps"] == 4.0


def test_limits_with_a_moving_window():
    """The background is then one value per point: the limits stay single numbers."""
    background = np.linspace(1.0, 9.0, 50_000)
    limits = detection_limits({"LOD_MDL": 10.0, "background": background},
                              {"slope": 2000.0}, 0.01, dwell_s=1e-3)
    assert all(isinstance(value, float) for value in limits.values())
    assert limits["background_cps"] == pytest.approx(5000.0)
    assert limits["background_sd_ppt"] == pytest.approx(np.mean(np.sqrt(background)) * 500)


@pytest.mark.parametrize("found, fit, rate", [
    ({"LOD_MDL": 0.0, "threshold": 3.0, "background": 3.0}, {"slope": 2000.0}, 0.01),
    ({"LOD_MDL": 10.0}, {}, 0.01),
    ({"LOD_MDL": 10.0}, {"slope": -3.0}, 0.01),
    ({"LOD_MDL": 10.0}, {"slope": 2000.0}, 0),
    ({}, {"slope": 2000.0}, 0.01),
])
def test_no_limits_without_a_calibration(found, fit, rate):
    """Nothing to say, rather than zeros."""
    assert detection_limits(found, fit, rate) == {}


def test_the_average_transport_rate():
    """Only the chosen methods that have a result count."""
    calibration = Calibration()
    assert calibration.average_transport_rate() == 0 and calibration.sensitivity == {}
    calibration.results.update({"Weight Method": {"transport_rate": 0.01},
                                "Mass Method": {"transport_rate": 0.03}})
    calibration.transport_methods = ["Liquid weight", "Weight Method", "Particle Method"]
    assert calibration.methods_in_use() == ["Weight Method"]
    assert calibration.average_transport_rate() == 0.01
    calibration.transport_methods.append("Mass Method")
    assert calibration.average_transport_rate() == pytest.approx(0.02)
    assert calibration.flow_rate_unit == calibration_registry.DEFAULT_FLOW_RATE_UNIT


@pytest.fixture
def window(monkeypatch):
    """A main window with two detected samples; a message box fails the test."""
    from mainwindow import MainWindow
    app = QApplication.instance() or QApplication([])
    for kind in ("critical", "warning", "question", "information"):
        monkeypatch.setattr(QMessageBox, kind, lambda *a: pytest.fail(str(a[2:])))
    win = MainWindow()
    assert win.project_manager.load_project(str(PROJECT))
    win.on_sample_selected(win.sample_table.item(0, 0))
    rows = [win.parameters_table.item(r, 0).text() for r in range(win.parameters_table.rowCount())]
    win.parameters_table_clicked(rows.index("56Fe"), 0)
    app.processEvents()
    win.unsaved_changes = False
    win._set_results_attention(False)
    yield win
    win.unsaved_changes = False
    win.close()


def calibrate(window, rate=0.01):
    """Give the window a transport rate, and a sensitivity for iron and gold."""
    window.handle_calibration_result("Weight Method", rate)
    window.handle_calibration_result(SENSITIVITY, {
        "results": {FE: {**{k: dict(v) for k, v in FITS.items()}, "density": 5.2},
                    AU: {"zero": {"slope": 1000.0, "r_squared": 0.99}}},
        "method_preferences": {FE: "Weighted"}})


def test_every_sample_has_limits_after_a_calibration(window):
    """Not only the open one; and isotopes do not end up among the samples."""
    names = window.samples.names()
    calibrate(window)
    assert window.unsaved_changes and window._results_attention
    assert window.samples.names() == names and len(names) == 2
    for name in names:
        limits = window.element_limits[name]
        assert set(limits) == {FE, AU}
        net = window.element_thresholds[name][FE]["LOD_MDL"]
        assert limits[FE]["MDL"] == pytest.approx(net / 400)
        assert limits[AU]["MDL"] == pytest.approx(window.element_thresholds[name][AU]["LOD_MDL"] / 100)
        assert math.isnan(limits[AU]["SDL"])
    window.handle_calibration_result("Mass Method", 0.03)
    assert window.average_transport_rate == pytest.approx(0.02)
    assert window.element_limits[names[1]][FE]["MDL"] == pytest.approx(2 * limits[FE]["MDL"])


def test_the_limits_follow_the_chosen_fit(window):
    """Also when only the fit changes, or the isotope is no longer calibrated."""
    calibrate(window)
    name = window.current_sample
    before = window.element_limits[name][FE]["MDL"]
    window.unsaved_changes = False
    window.update_method_preferences({FE: "Force through zero"})
    assert window.element_limits[name][FE]["MDL"] == pytest.approx(2 * before)
    assert window.unsaved_changes
    window.handle_calibration_result(SENSITIVITY, {"results": {}, "method_preferences": {}})
    assert name not in window.element_limits


def test_figures_draw_the_limits_of_every_sample(window):
    """They used to come back for the open sample only."""
    from results.figure_builder.core.limits import detection_limits as shown
    calibrate(window)
    names = window.samples.names()
    found = shown(window, names, ["56Fe", "197Au"])["56Fe"]
    assert set(found["mass"]) == set(found["d"]) == set(names)
    for name in names:
        assert found["mass"][name] == pytest.approx(window.element_limits[name][FE]["MDL"])


def test_the_summary_shows_the_new_masses(window):
    """Without clicking on the isotope again."""
    before = window.summary_label.text()
    calibrate(window)
    assert window.summary_label.text() != before
    counts = [p["total_counts"] for p in
              window.detected_peaks[(window.current_element, window.current_isotope)]]
    assert f"{np.mean(counts) / 400:.5f}" in window.summary_label.text()


@pytest.mark.parametrize("ticked, changed", [(["Weight Method", "Mass Method"], False),
                                             (["Mass Method"], True)])
def test_looking_at_the_information_window(window, monkeypatch, ticked, changed):
    """Only another choice of methods counts as a change."""
    from widget.calibration_info import CalibrationInfoDialog
    calibrate(window)
    window.handle_calibration_result("Mass Method", 0.03)
    window.unsaved_changes = False
    window._set_results_attention(False)
    shown = []

    def use(dialog):
        table = dialog.transport_rate_table
        for row in range(table.rowCount()):
            table.cellWidget(row, 4).setChecked(table.item(row, 0).text() in ticked)
        limits = dialog.ionic_calibration_table
        titles = [limits.horizontalHeaderItem(c).text() for c in range(limits.columnCount())]
        shown.extend(limits.item(r, titles.index("MDL\n(fg)")).text() for r in range(limits.rowCount()))
        return QDialog.DialogCode.Rejected

    monkeypatch.setattr(CalibrationInfoDialog, "exec", use)
    window.show_calibration_info()
    assert window.average_transport_rate == pytest.approx(0.03 if changed else 0.02)
    assert window.unsaved_changes is changed and window._results_attention is changed
    limits = window.element_limits[window.current_sample]
    assert shown == [f"{limits[key]['MDL']:.2e}" for key in (FE, AU)]


def test_compounds_for_all_or_some_samples(window):
    """Densities go to the calibration only when they are for all samples."""
    calibrate(window)
    given = {"mass_fractions": {"Au": 0.5}, "densities": {"Au": 10.0},
             "molecular_weights": {"Au": 400.0}}
    first, second = window.samples.names()
    window.handle_mass_fractions_updated({**given, "apply_to_all": False, "selected_samples": [first]})
    service = window.mass_fraction_service
    assert service.get_mass_fraction(AU, first) == 0.5 and service.get_mass_fraction(AU, second) == 1.0
    assert math.isnan(window.element_limits[first][AU]["SDL"])
    window.handle_mass_fractions_updated({**given, "apply_to_all": True})
    assert service.get_mass_fraction(AU, second) == 0.5
    assert window.calibration.sensitivity[AU]["density"] == 10.0
    assert window.element_limits[second][AU]["SDL"] > 0


def test_limits_kept_under_an_isotope_by_older_versions(window, tmp_path):
    """They made a sample that does not exist; opening the project leaves it out."""
    from mainwindow import MainWindow
    from save_export.fast_project_io import save_project_v2
    calibrate(window)
    names = window.samples.names()
    window.element_limits[FE] = {"MDL": 1.0}
    assert save_project_v2(tmp_path / "p.itproj", window, include_reserve=False)
    other = MainWindow()
    assert other.project_manager.load_project(str(tmp_path / "p.itproj"))
    assert other.samples.names() == names
    assert dict(other.element_limits) == {n: window.element_limits[n] for n in names}
    assert other.calibration.chosen_fits == {FE: "Weighted"}
    other.unsaved_changes = False
    other.close()


def test_removing_all_samples_keeps_the_whole_calibration(window):
    """The next samples use the same fits, not only the same results."""
    calibrate(window)
    window.reset_data_structures()
    assert window.calibration.fit(FE) == ("Weighted", FITS["weighted"])
    assert window.average_transport_rate == 0.01
    assert not window.element_limits
    window.handle_calibration_result("Weight Method", 0.02)
    assert window.summary_label.text() == window.NO_SUMMARY
