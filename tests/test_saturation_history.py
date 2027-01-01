"""The limits of earlier sessions, and the curve that is fitted from them."""
import json
import math

import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QMessageBox

from app.limit_history import LimitHistory, history, instrument_of, shape_for
from core.checks.curve_fit import Session, fit_shape, hidden, summary, why_not
from core.checks.mass_curve import BUILT_IN, DATA, NU, TOFWERK, CurveShape, MassCurve, curve_through
from core.model import Isotope
from tests.test_mass_curve import LONG, MEASURED, by_element, metals  # noqa: F401
from tests.test_saturation_filter import window  # noqa: F401
from ui.dialogs import saturation as saturation_ui
from ui.dialogs.saturation_history import FIT, INSTRUMENT, SaturationHistoryWindow
from ui.dialogs.saturation_window import SaturationWindow
from widget.windows import release_window

ELEMENTS = {"Mg": 23.985, "Si": 27.977, "Ti": 47.948, "Fe": 55.935, "Cu": 62.930, "Zn": 65.926, "Sn": 119.902,
            "Pb": 207.977}


def made(form, sessions=5, samples=6, noise=0.02, seed=1, dwell=0.2, elements=ELEMENTS):
    """Sessions whose limits follow a shape."""
    random = np.random.default_rng(seed)
    return [Session(name, dwell, tuple(
        {element: (mass, 600.0 * (1 + 0.1 * name) * form.at(mass, element, dwell) * math.exp(random.normal(0, noise)))
         for element, mass in elements.items()} for _ in range(samples))) for name in range(sessions)]


def record(element_limits, project="P", day="2026-12-11", sample="S", instrument=NU, dwell=0.2):
    return {"key": f"{instrument}|{day}|{project}{sample}|{dwell}", "date": f"{day}T10:00:00", "sample": sample,
            "project": project, "instrument": instrument, "dwell": dwell,
            "limits": {element: {"mass": mass, "limit": limit, "error": 0.01, "particles": 20}
                       for element, (mass, limit) in element_limits.items()}}


@pytest.fixture(scope="module", autouse=True)
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def filled(saturation_history):
    """The history with the sessions that were measured on a Nu Vitesse, and one of a TOFWERK."""
    sessions = [name for name in MEASURED if "accumulations" not in name]
    saturation_history.register(
        [record(by_element(MEASURED[name]), name, f"2026-12-{10 + place}") for place, name in enumerate(sessions)]
        + [record({"Mg": (23.985, 1452), "Ti": (47.948, 1285)}, "Ti", "2022-12-13", instrument=TOFWERK, dwell=2.0)])
    return saturation_history


@pytest.fixture
def shown(filled):
    dialog = SaturationHistoryWindow({}, None, None, filled)
    yield dialog
    release_window(dialog)


def test_the_fit_finds_the_shape_that_the_limits_follow():
    real = CurveShape(0.50, 0.15, {"Fe": ((0.2, 0.80),)})
    fit = fit_shape(made(real), NU, BUILT_IN, "2026-12-31")
    assert fit.form.slope == pytest.approx(0.50, abs=4 * fit.spreads["slope"]) and fit.spreads["slope"] < 0.02
    assert fit.form.bend == pytest.approx(0.15, abs=4 * fit.spreads["bend"])
    assert fit.form.at(56, "Fe", 0.2) / fit.form.at(56) == pytest.approx(0.80, abs=0.02)
    assert set(fit.form.beside) == {"Fe"}, "no other element is beside the curve"
    assert fit.after[0] < fit.before[0] and fit.after[0] < 0.02
    assert (fit.form.sessions, fit.form.day, fit.samples) == (5, "2026-12-31", 30)
    assert list(fit.heights.values()) == pytest.approx([600, 660, 720, 780, 840], rel=0.03)


def test_an_element_that_is_always_beside_the_curve_is_found():
    real = CurveShape(0.43, 0.187, {"Fe": ((0.2, 0.89),), "Zn": ((0.2, 1.3),)})
    form = fit_shape(made(real), NU, BUILT_IN).form
    assert set(form.beside) == {"Fe", "Zn"} and form.beside["Zn"][0][1] == pytest.approx(1.3, abs=0.03)
    twice = made(real, 2) + made(BUILT_IN, 3, elements={one: mass for one, mass in ELEMENTS.items() if one != "Zn"})
    twice = [Session(place, one.dwell, one.samples) for place, one in enumerate(twice)]
    assert "Zn" not in fit_shape(twice, NU, BUILT_IN).form.beside, "two sessions are not enough to say always"


def test_the_curve_of_the_app_comes_out_again_from_the_measured_sessions():
    """Short and long points together, and a session with many samples counts like the others."""
    sessions = [Session((name, dwell), dwell, (by_element(limits),))
                for dwell, table in ((0.2, MEASURED), (0.82, LONG)) for name, limits in table.items()]
    form = fit_shape(sessions, NU, BUILT_IN).form
    assert form.slope == pytest.approx(BUILT_IN.slope, abs=0.05) and form.bend == pytest.approx(BUILT_IN.bend, abs=0.05)
    assert form.beside["Fe"][0][1] == pytest.approx(0.89, abs=0.04)
    many = [Session(one.name, one.dwell, one.samples * 50 if place == 0 else one.samples * 3)
            for place, one in enumerate(sessions)]
    few = [Session(one.name, one.dwell, one.samples * 3) for one in sessions]
    assert fit_shape(many, NU, BUILT_IN).form.slope == pytest.approx(fit_shape(few, NU, BUILT_IN).form.slope)


def test_a_fit_needs_enough_sessions_and_elements():
    assert "3 sessions" in why_not(made(BUILT_IN, 2)) and why_not(made(BUILT_IN, 3)) == ""
    assert why_not(made(BUILT_IN, 4, elements={"Si": 28.0, "Fe": 56.0}))
    assert summary(hidden([Session("one", 0.2, ({"Si": (28.0, 500.0)},))], BUILT_IN)) is None


def test_a_tofwerk_fit_is_only_used_near_its_dwell_times():
    real = CurveShape(0.2, 0.0, {})
    fit = fit_shape(made(real, dwell=2.0), TOFWERK, None)
    assert fit.before is None and set(fit.form.beside) == set() and fit.form.slope == pytest.approx(0.2, abs=0.03)
    assert fit.form.dwells == pytest.approx((2.0 / 1.5, 3.0)) and fit.form.error == fit.after[1]
    assert MassCurve(500.0, ("Ti",), 2.0, fit.form).error == fit.after[1]


def test_a_shape_survives_a_file():
    form = fit_shape(made(BUILT_IN), NU, BUILT_IN, "2026-12-31").form
    assert CurveShape.from_dict(json.loads(json.dumps(form.as_dict()))) == form
    assert CurveShape.from_dict({"slope": 1}) is None and CurveShape.from_dict(None) is None
    assert shape_for({NU: form.as_dict()}, NU) == form and shape_for({}, NU) is BUILT_IN and shape_for({}, TOFWERK) is None
    assert shape_for({NU: {"slope": "broken"}}, NU) is BUILT_IN


def test_samples_are_kept_once_and_grouped_by_project_day_and_dwell_time(saturation_history):
    one = {"Si": (28.0, 600.0), "Fe": (56.0, 650.0)}
    saturation_history.register([record(one), record(one, sample="S2"), record(one, dwell=0.8), record(one, "Q", "2026-12-12")])
    assert [(day.project, day.dwell, len(day.records)) for day in saturation_history.days()] == [
        ("Q", 0.2, 1), ("P", 0.8, 1), ("P", 0.2, 2)]
    saturation_history.register([record({"Si": (28.0, 610.0)}, sample="S2")], [record(one, dwell=0.8)["key"]])
    days = saturation_history.days()
    assert [(day.project, len(day.records)) for day in days] == [("Q", 1), ("P", 2)], "a sample without limits goes away"
    assert days[1].elements() == ["Si", "Fe"] and sorted(
        sample["Si"][1] for sample in days[1].session().samples) == [600.0, 610.0]
    saturation_history.use_day(days[1].key, False)
    assert [day.used for day in saturation_history.days()] == [True, False]
    saturation_history.remove([days[1].key])
    assert [day.project for day in LimitHistory(saturation_history.path).days()] == ["Q"]


def test_nothing_is_written_when_nothing_is_new(saturation_history, monkeypatch):
    saturation_history.register([record({"Si": (28.0, 600.0)})])
    monkeypatch.setattr(saturation_history, "_save", lambda kept: pytest.fail("written again"))
    saturation_history.register([record({"Si": (28.0, 600.0)})], ["never seen"])


def test_a_file_that_cannot_be_read_is_left_alone(saturation_history):
    with open(saturation_history.path, "w") as file:
        file.write("{broken")
    saturation_history.register([record({"Si": (28.0, 600.0)})])
    saturation_history.choose(NU, BUILT_IN)
    assert saturation_history.days() == [] and saturation_history.shapes() == {}
    with open(saturation_history.path) as file:
        assert file.read() == "{broken"


def test_a_sample_is_added_when_its_limits_were_looked_for(metals, saturation_history):  # noqa: F811
    linear = metals.saturation_filter
    linear.measured.forget()
    linear.measured.look(["S"])
    day, = saturation_history.days()
    assert set(day.elements()) == set(linear.measured.found("S")) and day.instrument == NU
    kept = day.records[0]["limits"]
    assert all(one["limit"] == pytest.approx(linear.measured.found("S")[element].net, abs=0.1) for element, one in kept.items())


def test_the_window_lists_every_session_with_its_instrument(shown):
    names = [shown.table.item(row, INSTRUMENT).text() for row in range(shown.table.rowCount())]
    assert names == ["Nu Vitesse"] * 5 + ["TOFWERK"] and shown.instrument == NU and not shown.chooser.isHidden()
    assert [title.text() for _, title in shown.titles] == ["Limits of the ticked sessions, Nu Vitesse",
                                                           "From session to session, Nu Vitesse"]
    assert shown.tiles.texts()[1][:2] == ("Slope", "0.430") and "curve of the app" in shown.note.text()
    assert shown.fit_button.isEnabled() and not shown.use_button.isEnabled() and shown.back_button.isHidden()
    shown.table.selectRow(5)
    assert shown.instrument == TOFWERK and shown.chooser.currentText() == "TOFWERK", "a click on it shows its instrument"
    assert shown.titles[0][1].text().endswith("TOFWERK") and len(shown._chosen()) == 1
    assert not shown.fit_button.isEnabled() and "A fit needs" in shown.note.text()


def test_a_fit_is_used_only_when_it_is_chosen(shown, filled):
    shown.fit_button.click()
    assert "→" in shown.tiles.texts()[0][1] and shown.shapes == {} and filled.shapes() == {}
    shown.use_button.click()
    assert shown.result() == QDialog.DialogCode.Accepted
    assert shown.shapes == filled.shapes() and CurveShape.from_dict(shown.shapes[NU]) == shown.fit.form
    again = SaturationHistoryWindow(shown.shapes, None, None, filled)
    assert "fit of 5 sessions" in again.note.text() and not again.back_button.isHidden()
    again.back_button.click()
    assert again.shapes == {} and filled.shapes() == {}
    release_window(again)


def test_a_tick_leaves_a_session_out_and_is_remembered(shown, filled):
    shown.fit_button.click()
    shown.table.item(0, FIT).setCheckState(Qt.CheckState.Unchecked)
    assert shown.fit is None and len(shown._for_fit()) == 4 and [day.used for day in filled.days()].count(False) == 1
    for row in (1, 2):
        shown.table.item(row, FIT).setCheckState(Qt.CheckState.Unchecked)
    assert not shown.fit_button.isEnabled() and "The ticked ones: 2" in shown.note.text()


def test_sessions_are_removed_only_after_asking(shown, filled, monkeypatch):
    shown.table.selectRow(0)
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.No)
    shown.remove_button.click()
    assert shown.table.rowCount() == 6
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.Yes)
    shown.remove_button.click()
    assert shown.table.rowCount() == 5 and len(filled.days()) == 5


def test_every_limit_is_exported(shown, tmp_path, monkeypatch):
    path = tmp_path / "limits.csv"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(path), ""))
    shown.export_button.click()
    lines = path.read_text().splitlines()
    assert len(lines) == 1 + sum(len(limits) for name, limits in MEASURED.items() if "accumulations" not in name) + 2
    assert any("TOFWERK" in line and "1452" in line for line in lines)


def test_the_instrument_of_a_sample_follows_from_its_file(metals):  # noqa: F811
    for path, instrument in (("/data/S", NU), ("/data/S.h5", TOFWERK), ("/data/S.CSV", DATA), ("", NU)):
        metals.sample_to_folder_map["S"] = path
        assert instrument_of(metals, "S") == instrument
    assert shape_for({}, DATA) is BUILT_IN


def test_an_empty_history_says_what_to_do(saturation_history):
    empty = SaturationHistoryWindow({}, None, None, saturation_history)
    assert "No session yet" in empty.note.text() and not empty.export_button.isEnabled()
    assert not empty.fit_button.isEnabled() and empty.chooser.isHidden()
    release_window(empty)


OTHER = CurveShape(0.6, 0.1, {"Fe": ((0.2, 0.7),)}, sessions=4, day="2026-12-31")


def test_the_window_with_the_limits_shows_a_chosen_curve_at_once(metals, monkeypatch):  # noqa: F811
    linear = metals.saturation_filter
    linear.measured.look(["S"])
    monkeypatch.setattr(SaturationHistoryWindow, "exec", lambda dialog: dialog._choose(OTHER))
    dialog = SaturationWindow(metals)
    before = dialog.limit_of("197Au")
    dialog.history_button.click()
    assert dialog.limit_of("197Au") != before and "4 sessions" in dialog.note.text()
    curve = curve_through({element: (one.mass, one.net) for element, one in linear.measured.found("S").items()}, 0.2, OTHER)
    assert dialog.curve.limit(Isotope.named("197Au").mass) == pytest.approx(curve.limit(Isotope.named("197Au").mass))
    dialog.reject()
    assert linear.shapes == {}, "Cancel goes back in this project"
    release_window(dialog)


def test_the_curve_of_the_menu_is_used_at_once(metals, monkeypatch):  # noqa: F811
    linear = metals.saturation_filter
    linear.measured.look(["S"])
    before = linear.limits("S", ["197Au"])
    monkeypatch.setattr(SaturationHistoryWindow, "exec",
                        lambda dialog: (dialog._choose(OTHER), QDialog.DialogCode.Accepted)[1])
    monkeypatch.setattr(saturation_ui, "refresh_all", lambda window: None)
    metals.unsaved_changes = False
    saturation_ui.open_history(metals)
    assert linear.limits("S", ["197Au"]) != before and metals.unsaved_changes


def test_a_project_keeps_the_curve_that_it_was_analysed_with(project_window, tmp_path, reopened):
    history().choose(NU, OTHER)
    assert reopened(project_window, tmp_path / "old.itproj").saturation_shapes == {}, "made before the new curve"
    project_window.saturation_shapes = {NU: OTHER.as_dict()}
    history().choose(NU, None)
    kept = reopened(project_window, tmp_path / "new.itproj")
    assert shape_for(kept.saturation_shapes, NU) == OTHER
    kept.reset_data_structures()
    assert kept.saturation_shapes == {}, "a new project has the curve of the user"
