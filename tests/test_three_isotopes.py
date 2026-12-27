"""Limits that are calculated from a light, a middle and a heavy isotope, and the history of the detector."""
import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from app.limit_history import NU, TOFWERK, Day, LimitHistory
from app.saturation import SOURCE_CALCULATED, SOURCE_MEASURED
from app.three_isotopes import calculate_for, choices, day_of, instrument_of
from core.checks.three_isotopes import (
    BETWEEN,
    HEAVY,
    LIGHT,
    MIDDLE,
    WITH_HISTORY,
    calculate,
    part_of,
)
from tests.test_saturation_filter import peaks_of, saturating_pair, window  # noqa: F401
from ui.dialogs.three_isotopes import ThreeIsotopesWindow
from widget.windows import release_window

FIRST = {"24Mg": 84, "28Si": 81, "48Ti": 94, "52Cr": 97, "56Fe": 81, "63Cu": 110, "90Zr": 135, "98Mo": 137,
         "120Sn": 136, "138Ba": 166, "208Pb": 231}
"""Ions in an extraction at the limit, a Nu Vitesse on 11 December 2026."""

SECOND = {"24Mg": 92, "28Si": 92, "48Ti": 112, "52Cr": 114, "56Fe": 97, "63Cu": 129, "90Zr": 158, "98Mo": 154,
          "120Sn": 179, "138Ba": 204, "208Pb": 276}
"""The same instrument two days before."""

PAIRS = {"28Si": (("29Si", "30Si"), 1.0, 0.0843), "90Zr": (("91Zr",), 1.6, 0.2181),
         "208Pb": (("206Pb", "207Pb"), 2.6, 0.8828)}
"""The rarer isotopes, how high the limit is, and the natural ratio of the rarer ones over the isotope."""


def test_the_parts_of_the_mass_range():
    assert [part_of(mass) for mass in (24, 59.9, 60.0, 139, 140, 238)] == [LIGHT, LIGHT, MIDDLE, MIDDLE, HEAVY, HEAVY]


@pytest.mark.parametrize("today, earlier", ((FIRST, SECOND), (SECOND, FIRST)))
def test_three_isotopes_and_another_day_give_the_measured_limits(today, earlier):
    chosen = {name: float(today[name]) for name in ("28Si", "90Zr", "208Pb")}
    found = calculate(chosen, [earlier], today)
    off = np.array([found[name].limit / today[name] - 1 for name in today if name not in chosen])
    assert np.sqrt((off ** 2).mean()) < 0.07 and np.abs(off).max() < 0.13
    assert {one.error for one in found.values()} == {WITH_HISTORY} and found["56Fe"].days == 1
    without = calculate(chosen, [], today)
    assert without["56Fe"].limit > 1.25 * today["56Fe"], "iron needs the history"
    assert without["56Fe"].error == BETWEEN and without["56Fe"].days == 0


def test_a_part_without_an_isotope_gets_no_limit():
    found = calculate({"28Si": 700.0, "90Zr": 1200.0}, [FIRST], ["63Cu", "197Au", "208Pb", "28Si"])
    assert set(found) == {"63Cu"}
    assert calculate({"28Si": 700.0, "63Cu": 900.0}, [], ["56Fe", "138Ba"]).keys() == {"56Fe"}, "barium is far beside them"
    assert calculate({"28Si": 700.0}, [], ["56Fe"]) == {}, "one isotope alone says nothing about others"


def test_the_history_keeps_instruments_and_dwell_times_apart(tmp_path):
    path = str(tmp_path / "limits.json")
    history = LimitHistory(path)
    assert history.days == []
    history.remember([Day(NU, "2026-12-09", 0.2, 8, {"A": {"28Si": 700.0}}), Day(NU, "2026-12-09", 0.2, 8, {"B": {"28Si": 720.0}}),
                      Day(NU, "2026-12-11", 0.8, 32, {"C": {"28Si": 1100.0}}), Day(TOFWERK, "2026-12-11", 0.2, None, {"D": {"48Ti": 1300.0}}),
                      Day(NU, "2026-12-12", 0.2, 8, {})])
    history = LimitHistory(path)
    assert [(day.instrument, day.day) for day in history.days].count((NU, "2026-12-09")) == 1 and len(history.days) == 3
    assert [day.limits for day in history.like(NU, 0.2)] == [{"28Si": 710.0}]
    assert [day.day for day in history.like(NU, 0.4)] == ["2026-12-11", "2026-12-09"]
    history.remember([Day(NU, "2026-12-09", 0.2, 8, {"A": {"28Si": 720.0}})])
    assert history.like(NU, 0.2)[0].limits == {"28Si": 720.0}, "a sample is replaced, not counted twice"
    history.forget(history.like(NU, 0.2)[0].key)
    assert LimitHistory(path).like(NU, 0.2) == []


def test_a_history_that_cannot_be_read_is_empty(tmp_path):
    (tmp_path / "limits.json").write_text("[{]")
    assert LimitHistory(str(tmp_path / "limits.json")).days == []


@pytest.fixture
def metals(window):  # noqa: F811
    """A sample with Si, Zr and Pb that show their limits, and Au that cannot."""
    signals, peaks = {}, {}
    for seed, (name, (rarer, higher, ratio)) in enumerate(PAIRS.items()):
        own, rare, starts = saturating_pair(end=1100.0 * higher, largest=6000.0 * higher, seed=seed, ratio=ratio)
        signals[name], peaks[name] = own, peaks_of(own, starts)
        window.session_reserve.setdefault("S", {}).update({other: rare / len(rarer) for other in rarer})
    signals["197Au"], peaks["197Au"] = signals["208Pb"].copy(), list(peaks["208Pb"])
    window.data_by_sample["S"], window.sample_detected_peaks["S"] = signals, peaks
    window.time_array_by_sample["S"] = np.arange(len(own)) * 0.0002
    window.sample_dwell_times["S"] = 0.2
    window.sample_analysis_dates["S"] = {"date": "2026-12-09", "time": "10:00"}
    window.sample_to_folder_map["S"] = "/data/S"
    window.current_sample = "S"
    window.saturation_filter.measured.look(["S"])
    return window


def test_the_filter_uses_calculated_limits_last(metals, tmp_path):
    linear, history = metals.saturation_filter, LimitHistory(str(tmp_path / "limits.json"))
    assert [list(found) for found in choices(metals, "S").values()] == [["28Si"], ["90Zr"], ["208Pb"]]
    dialog = ThreeIsotopesWindow(metals, history)
    try:
        assert dialog.calculated == {} and linear.limits("S")["197Au"] is None
        dialog.accept()
        assert set(dialog.calculated) == {"S"} and set(dialog.calculated["S"]) == {"197Au"}
        linear.calculated = dialog.calculated
        info = linear.limit_info("S")
        assert info["197Au"]["source"] == SOURCE_CALCULATED and info["208Pb"]["source"] == SOURCE_MEASURED
        assert info["90Zr"]["limit"] < info["197Au"]["limit"] < info["208Pb"]["limit"]
        assert set(history.days[0].limits) == {"28Si", "90Zr", "208Pb"} and history.days[0].day == "2026-12-09"
        assert calculate_for(metals, "S", ["28Si", "90Zr"], history) == {}, "no heavy one"
    finally:
        release_window(dialog)


def test_nothing_is_calculated_for_tofwerk(metals, tmp_path):
    metals.sample_to_folder_map["S"] = "/data/S.h5"
    assert instrument_of(metals, "S") == TOFWERK and day_of(metals, "S").samples
    history = LimitHistory(str(tmp_path / "limits.json"))
    dialog = ThreeIsotopesWindow(metals, history)
    try:
        assert dialog.limits.item(2, 2).text().startswith("not tested with TOFWERK")
        dialog.accept()
        assert dialog.calculated == {} and history.days[0].instrument == TOFWERK
    finally:
        release_window(dialog)


def test_the_window_follows_the_theme_and_removes_a_day(metals, tmp_path):
    from tools.theme import theme
    history = LimitHistory(str(tmp_path / "limits.json"))
    history.remember([Day(NU, "2026-12-01", 0.2, 8, {"X": {"28Si": 600.0, "197Au": 1500.0, "208Pb": 1600.0}})])
    dark, dialog = theme.is_dark, ThreeIsotopesWindow(metals, history)
    try:
        assert "1 day of the history" in dialog.limits.item(2, 2).text()
        theme.set_theme("light" if dark else "dark")
        dialog.days.setCurrentCell(1, 0)
        dialog.forget_button.click()
        assert history.days == [] and dialog.days.rowCount() == 1
        assert "between" in dialog.limits.item(2, 2).text()
    finally:
        theme.set_theme("dark" if dark else "light")
        release_window(dialog)
        QApplication.processEvents()
