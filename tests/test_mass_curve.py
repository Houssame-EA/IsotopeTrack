"""The limits that follow from the mass, and the window that shows them."""
import numpy as np
import pytest
from PySide6.QtWidgets import QApplication, QDialog

from app.mass_limits import MassLimits
from app.saturation import SOURCE_CURVE, SOURCE_MEASURED, SOURCE_NONE, SOURCE_TYPED
from core.checks.mass_curve import LONGEST_DWELL, MassCurve, curve_through, error_at, shape
from core.model import Isotope
from tests.test_saturation_filter import peaks_of, saturating_pair, window  # noqa: F401
from tools.theme import theme
from ui.dialogs import saturation as saturation_ui
from ui.dialogs.saturation_window import (
    ABOVE,
    BACK,
    LIMIT,
    SOURCE,
    SaturationWindow,
    parse_limit,
)
from widget.windows import release_window

MEASURED = {
    "BF-3": {"24Mg": 589, "28Si": 588, "48Ti": 674, "52Cr": 698, "58Ni": 730, "63Cu": 742, "64Zn": 781, "120Sn": 1025, "208Pb": 1677},
    "B4-6": {"24Mg": 580, "28Si": 590, "48Ti": 669, "52Cr": 718, "63Cu": 749, "64Zn": 824, "120Sn": 1074, "138Ba": 1251, "208Pb": 1675},
    "B7-8": {"28Si": 591, "48Ti": 677, "52Cr": 700, "56Fe": 656, "63Cu": 777, "64Zn": 796, "120Sn": 1061, "208Pb": 1661},
    "AF-5": {"24Mg": 650, "28Si": 677, "48Ti": 783, "52Cr": 787, "56Fe": 751, "63Cu": 870, "64Zn": 955, "120Sn": 1276, "138Ba": 1355, "208Pb": 1977},
    "A-B": {"28Si": 678, "48Ti": 765, "56Fe": 741, "63Cu": 858, "120Sn": 1286, "208Pb": 2061},
    "4 accumulations": {"28Si": 299, "56Fe": 327, "63Cu": 373, "120Sn": 521},
    "16 accumulations": {"28Si": 803, "56Fe": 909, "63Cu": 1066, "120Sn": 1500},
}
"""Limits that were measured with the rarer isotopes on a Nu Vitesse, all samples of a project together."""

LONG = {
    "BF-3": {"28Si": 1021, "48Ti": 1088, "52Cr": 1409, "56Fe": 1024, "63Cu": 1421},
    "B4-6": {"28Si": 1009, "48Ti": 1083, "52Cr": 1219, "56Fe": 985, "63Cu": 1377, "120Sn": 1914, "208Pb": 3182},
    "B7-8": {"28Si": 1072, "48Ti": 899, "52Cr": 1720, "56Fe": 1054, "63Cu": 1459, "120Sn": 2312},
    "B9-10": {"28Si": 1140, "56Fe": 1025, "120Sn": 2211},
    "AF-5": {"28Si": 1181, "48Ti": 1259, "52Cr": 1303, "56Fe": 1159, "63Cu": 1590, "120Sn": 2057, "208Pb": 3463},
    "A-B": {"28Si": 1278, "48Ti": 1099, "56Fe": 1184, "63Cu": 1572, "120Sn": 2785},
}
"""The same with four points of 0.2 ms added together to one of 0.82 ms, the middle one of all samples of a project."""

PAIRS = {"28Si": (("29Si", "30Si"), 0.0843), "90Zr": (("91Zr",), 0.2181), "208Pb": (("206Pb", "207Pb"), 0.8828)}
"""The rarer isotopes, and their natural ratio over the isotope."""

HEIGHT = 800.0


def by_element(limits):
    return {Isotope.named(name).element: (Isotope.named(name).mass, float(limit)) for name, limit in limits.items()}


def hidden_ones(sessions, dwell):
    """How far each element is from the curve through the others."""
    away = {}
    for session, limits in sessions.items():
        whole = by_element(limits)
        for hidden, (mass, limit) in whole.items():
            curve = curve_through({element: one for element, one in whole.items() if element != hidden}, dwell)
            away[session, hidden] = curve.limit(mass, hidden) / limit - 1
    return away


def test_an_element_that_is_hidden_is_found_again():
    away = np.abs(list(hidden_ones(MEASURED, 0.2).values()))
    assert np.median(away) < 0.03 and np.mean(away < error_at(0.2)) > 0.95 and max(away) < 0.13


def test_the_curve_is_the_same_with_long_points_but_iron_is_farther_below_it():
    away = hidden_ones(LONG, 0.8176)
    assert np.median(np.abs(list(away.values()))) < 0.08
    assert np.mean(np.abs(list(away.values())) < error_at(0.8176)) > 0.9
    iron = [far for (_, element), far in away.items() if element == "Fe"]
    before = [far for (_, element), far in hidden_ones(LONG, 0.2).items() if element == "Fe"]
    assert abs(np.median(iron)) < 0.05 < 0.12 < np.median(before)


def test_the_curve_goes_up_with_the_mass_and_iron_is_below_it():
    masses = np.linspace(28, 240, 60)
    assert (np.diff([shape(mass) for mass in masses]) > 0).all() and shape(60.0) == 1.0
    assert shape(55.93, "Fe") < 0.92 * shape(55.93)
    assert curve_through({}) is None
    curve = curve_through({"Pb": (207.98, 1700.0), "Si": (27.98, 600.0)})
    assert curve.elements == ("Si", "Pb") and curve.limit(27.98) < 700 and curve.limit(207.98) > 1600


@pytest.fixture
def metals(window):  # noqa: F811
    """A sample with Si, Zr and Pb that show their limits, and Au that cannot, on a background of 2 counts."""
    signals, peaks = {}, {}
    for seed, (name, (rarer, ratio)) in enumerate(PAIRS.items()):
        end = HEIGHT * shape(Isotope.named(name).mass) / 0.597
        own, rare, starts = saturating_pair(end=end, largest=5.5 * end, seed=seed, ratio=ratio)
        signals[name], peaks[name] = own, peaks_of(own, starts)
        window.session_reserve.setdefault("S", {}).update({other: rare / len(rarer) for other in rarer})
    signals["197Au"], peaks["197Au"] = signals["208Pb"].copy(), list(peaks["208Pb"])
    window.data_by_sample["S"], window.sample_detected_peaks["S"] = signals, peaks
    window.selected_isotopes = {"Si": [27.9769], "Zr": [89.9047], "Pb": [207.9767], "Au": [196.9666]}
    window.time_array_by_sample["S"] = np.arange(len(own)) * 0.0002
    window.sample_dwell_times["S"] = 0.2
    window.sample_to_folder_map["S"] = "/data/S"
    window.current_sample = "S"
    return window


def test_the_filter_takes_the_curve_for_an_element_without_its_own_limit(metals):
    linear = metals.saturation_filter
    assert linear.limit_info("S")["197Au"] == {"limit": None, "source": SOURCE_NONE}, "not looked for yet"
    linear.measured.look(["S"])
    info = linear.limit_info("S")
    assert {name for name, one in info.items() if one["source"] == SOURCE_MEASURED} == set(PAIRS)
    assert info["197Au"]["source"] == SOURCE_CURVE
    assert info["197Au"]["limit"] == pytest.approx(HEIGHT * shape(196.97) + 2, rel=0.06)
    assert linear.curve.curve("S").elements == ("Si", "Zr", "Pb")
    linear.set_limit("S", "197Au", 5000)
    assert linear.limit_info("S")["197Au"] == {"limit": 5000.0, "source": SOURCE_TYPED}


@pytest.mark.parametrize("folder, dwell, why", (
    ("/data/S.h5", 0.2, "TOFWERK"), ("/data/S", 2 * LONGEST_DWELL, "3.4 ms"), ("/data/S", None, "not known")))
def test_the_curve_is_only_used_where_it_was_tested(metals, folder, dwell, why):
    linear = metals.saturation_filter
    linear.measured.look(["S"])
    metals.sample_to_folder_map["S"], metals.sample_dwell_times["S"] = folder, dwell
    info = linear.limit_info("S")
    assert info["197Au"]["limit"] is None and info["28Si"]["source"] == SOURCE_MEASURED
    assert why in linear.curve.why_not("S")


def test_a_notch_changes_the_ratio_of_the_isotopes_but_not_the_limit(metals):
    """A TOFWERK run had a notch at 29, and its 28Si was taken for another element."""
    linear, signals = metals.saturation_filter, metals.session_reserve["S"]
    linear.measured.look(["S"])
    limit = linear.measured.found("S")["Si"].net
    for name in ("29Si", "30Si"):
        signals[name] = signals[name] / 4
    linear.measured.forget()
    linear.measured.look(["S"])
    assert "Si" not in linear.measured.found("S")
    linear.measured.forget()
    metals.sample_to_folder_map["S"] = "/data/S.h5"
    metals.samples["S"].info.tuning = {"source": "TOFWERK", "notches": [29.0, 39.0]}
    linear.measured.look(["S"])
    assert linear.measured.found("S")["Si"].net == pytest.approx(limit, rel=0.1)


def test_a_project_without_dwell_times_gets_them_from_the_time(project_window, tmp_path, monkeypatch, reopened):
    """Without them the limits were looked for as in very short points, twice too high at 2 ms."""
    from save_export import fast_project_io
    dwell, today = dict(project_window.sample_dwell_times), fast_project_io.build_metadata
    monkeypatch.setattr(fast_project_io, "build_metadata", lambda main: {**today(main), "sample_dwell_times": {}})
    other = reopened(project_window, tmp_path / "older.itproj")
    time = {name: 1000 * np.diff(time).mean() for name, time in other.time_array_by_sample.items()}
    assert dict(other.sample_dwell_times) == pytest.approx(time) and len(time) == len(dwell)


def test_the_background_follows_the_signal(metals):
    linear = metals.saturation_filter
    linear.measured.look(["S"])
    before = linear.limits("S")["197Au"]
    metals.data_by_sample["S"]["197Au"] = metals.data_by_sample["S"]["197Au"] + 100
    assert linear.limits("S")["197Au"] == pytest.approx(before + 100)


def test_the_window_says_how_exact_a_long_dwell_time_is(metals):
    metals.sample_dwell_times["S"] = 0.8176
    metals.saturation_filter.measured.look(["S"])
    made = SaturationWindow(metals)
    try:
        assert made.curve.dwell == 0.8176 and "within about 25 %" in made.note.text()
        assert made.curve_button.isEnabled()
    finally:
        release_window(made)


def test_a_new_window_only_marks_and_the_curve_marks_gold(metals):
    linear = metals.saturation_filter
    assert linear.remove is False
    whole = len(metals.sample_detected_peaks["S"]["197Au"])
    saturation_ui.on_toggled(metals, True)
    assert len(metals.sample_detected_peaks["S"]["197Au"]) == whole and linear.excluded_time("S") == 0
    own, others = linear.highlight_groups("S", "197Au")
    assert len(own) > 100 and others == []


@pytest.fixture
def dialog(metals):
    metals.saturation_filter.measured.look(["S"])
    made = SaturationWindow(metals)
    yield made
    release_window(made)
    QApplication.processEvents()


def row_of(dialog, name):
    return dialog._names.index(name)


def test_the_window_shows_each_limit_and_where_it_comes_from(metals, dialog):
    table = dialog.table
    assert [table.item(row, 0).text() for row in range(4)] == ["²⁸Si", "⁹⁰Zr", "¹⁹⁷Au", "²⁰⁸Pb"], "all have some, so by mass"
    assert table.item(row_of(dialog, "197Au"), SOURCE).text() == "mass curve"
    assert table.item(row_of(dialog, "208Pb"), SOURCE).text() == "measured here"
    first, second, third = dialog.tiles.texts()
    assert int(first[1].replace(",", "")) == dialog._events(dialog._names) == metals.saturation_filter.events_above("S") > 300
    assert second[1:] == ("1", "Au")
    assert float(third[1]) == pytest.approx(HEIGHT, rel=0.06) and third[2] == "counts, from Si, Zr, Pb"


def test_a_particle_that_is_too_high_in_two_isotopes_counts_once(metals):
    metals.saturation_filter.measured.look(["S"])
    metals.saturation_filter.set_limit("S", "28Si", 50_000)
    made = SaturationWindow(metals)
    try:
        assert made._names == ["90Zr", "197Au", "208Pb", "28Si"], "without saturated particles it is the last one"
        each = {name: len(events) for name, events in made._too_high.items()}
        assert max(each.values()) <= made._events(made._names) < sum(each.values())
    finally:
        release_window(made)


def test_a_limit_is_typed_cleared_and_kept(metals, dialog):
    linear, row = metals.saturation_filter, row_of(dialog, "197Au")
    automatic = dialog.table.item(row, LIMIT).text()
    dialog.table.item(row, LIMIT).setText("2,500")
    assert dialog.table.item(row, SOURCE).text() == "typed" and dialog.typed == {"197Au": 2500.0}
    dialog.table.item(row, LIMIT).setText("")
    assert dialog.table.item(row, LIMIT).text() == automatic and dialog.typed == {}
    dialog.table.item(row, LIMIT).setText("99999")
    assert dialog.table.item(row, ABOVE).text() == "0" and linear.sample_overrides == {}, "nothing is changed yet"
    dialog.keep()
    assert linear.sample_overrides == {"S": {"197Au": 99999.0}} and linear.overrides == {}
    dialog.everywhere.setChecked(True)
    dialog.keep()
    assert linear.overrides == {"197Au": 99999.0} and linear.sample_overrides == {}
    again = SaturationWindow(metals)
    assert again.table.item(row_of(again, "197Au"), SOURCE).text() == "typed"
    again.reset_button.click()
    again.keep()
    release_window(again)
    assert linear.overrides == {} and linear.sample_overrides == {}


def test_all_points_can_be_put_on_the_curve_and_back(metals, dialog):
    """The elements that show their own limit stand a little beside it, iron the most."""
    linear, shown = metals.saturation_filter, set(dialog._measured())
    before = {name: dialog.limit_of(name) for name in dialog._names}
    assert shown and {before[name][1] for name in shown} == {"measured"}
    dialog.table.item(row_of(dialog, "197Au"), LIMIT).setText("2,500")
    dialog.curve_button.click()
    assert dialog.curve_button.text() == BACK and "on the curve" in dialog.note.text()
    for name in shown:
        assert dialog.limit_of(name)[1] == "mass curve"
        assert dialog._automatic[name][2] == pytest.approx(dialog.curve.limit(Isotope.named(name).mass))
    assert dialog.limit_of("197Au") == (2500.0, "typed")
    assert not linear.on_curve, "nothing is changed yet"
    dialog.keep()
    assert linear.limits("S", shown) == {name: pytest.approx(dialog.limit_of(name)[0]) for name in shown}
    again = SaturationWindow(metals)
    assert again.on_curve and again.curve_button.text() == BACK
    again.curve_button.click()
    assert {name: again.limit_of(name) for name in shown} == {name: before[name] for name in shown}
    release_window(again)


def test_iron_is_on_the_curve_only_when_all_points_are():
    curve, limits = MassCurve(850.0, ("Ti",)), MassLimits.__new__(MassLimits)
    limits._background = lambda sample, name: 0.0
    assert limits.limit(curve, "S", "56Fe", exactly=True) == pytest.approx(curve.limit(Isotope.named("56Fe").mass))
    assert limits.limit(curve, "S", "56Fe") == pytest.approx(0.89 * curve.limit(Isotope.named("56Fe").mass))


def test_a_project_remembers_that_all_points_are_on_the_curve(project_window, tmp_path, reopened):
    assert reopened(project_window, tmp_path / "measured.itproj").saturation_on_curve is False
    project_window.saturation_on_curve = True
    assert reopened(project_window, tmp_path / "curve.itproj").saturation_on_curve is True


def test_apply_switches_the_filter_on_and_leaves_out_only_when_chosen(metals, monkeypatch):
    linear, whole = metals.saturation_filter, len(metals.sample_detected_peaks["S"]["208Pb"])

    def answer(leave_out, result):
        def exec_(dialog):
            (dialog.leave_out if leave_out else dialog.keep_them).setChecked(True)
            return result
        monkeypatch.setattr(SaturationWindow, "exec", exec_)
        saturation_ui.configure(metals)

    answer(True, QDialog.DialogCode.Rejected)
    assert not linear.enabled and not linear.remove
    answer(True, QDialog.DialogCode.Accepted)
    assert linear.enabled and linear.remove and metals.saturation_filter_button.isChecked()
    assert len(metals.sample_detected_peaks["S"]["208Pb"]) < whole and linear.excluded_time("S") > 0
    answer(False, QDialog.DialogCode.Accepted)
    assert linear.enabled and len(metals.sample_detected_peaks["S"]["208Pb"]) == whole
    assert linear.excluded_time("S") == 0


def test_without_a_curve_the_window_says_why(metals):
    metals.sample_to_folder_map["S"] = "/data/S.h5"
    metals.saturation_filter.measured.look(["S"])
    made = SaturationWindow(metals)
    try:
        assert "TOFWERK" in made.note.text() and len(made.tiles.texts()) == 1
        assert made.table.item(row_of(made, "197Au"), SOURCE).text() == "not found"
        assert made.table.item(row_of(made, "197Au"), ABOVE).text() == "–"
    finally:
        release_window(made)


def test_the_window_follows_the_theme(dialog):
    dark = theme.is_dark
    dialog.table.item(0, LIMIT).setText("321")
    try:
        theme.set_theme("light" if dark else "dark")
        assert dialog.table.item(0, LIMIT).text() == "321"
    finally:
        theme.set_theme("dark" if dark else "light")


def test_without_a_sample_there_is_a_message(window, monkeypatch):  # noqa: F811
    said = []
    monkeypatch.setattr(window, "notify", lambda text, *_: said.append(text))
    saturation_ui.configure(window)
    assert said == ["Open a sample first"]


def test_what_is_typed():
    assert parse_limit("1,500") == 1500.0 and parse_limit(" 12.5 ") == 12.5
    assert [parse_limit(text) for text in ("", None, "abc", "-3", "0", "nan", "inf")] == [None] * 7


def test_a_project_with_limits_from_three_isotopes_still_opens(project_window, tmp_path, monkeypatch, reopened):
    """They were saved for a few days in December 2026, and follow from the mass now."""
    from save_export import fast_project_io
    sample, today = project_window.current_sample, fast_project_io.build_metadata
    project_window.saturation_filter.set_limit(sample, "56Fe", 640)
    monkeypatch.setattr(fast_project_io, "build_metadata", lambda main: {
        **today(main), "saturation_calculated_limits": {sample: {"197Au": 1200.0}}})
    other = reopened(project_window, tmp_path / "three.itproj")
    assert other.saturation_sample_limits == {sample: {"56Fe": 640.0}}
    assert "saturation_calculated_limits" not in today(other)


def test_older_projects_keep_what_they_did_with_the_particles(project_window, tmp_path, monkeypatch, reopened):
    """They left them out when they do not say anything else; a new choice is saved."""
    from save_export import fast_project_io
    today = fast_project_io.build_metadata
    assert project_window.saturation_remove is True
    project_window.saturation_remove = False
    assert reopened(project_window, tmp_path / "marked.itproj").saturation_remove is False
    monkeypatch.setattr(fast_project_io, "build_metadata", lambda main: {
        name: value for name, value in today(main).items() if name != "saturation_remove"})
    assert reopened(project_window, tmp_path / "older.itproj").saturation_remove is True
