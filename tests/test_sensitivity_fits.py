"""What the Sensitivity window works out from its standards, without the window."""
import numpy as np
import pytest

from core.calibration.sensitivity_checks import SensitivityHistory
from core.calibration.sensitivity_fits import BEST, SensitivityFits
from core.calibration.standards import Standard
from core.model import Isotope

IRON, SILVER, GOLD = (Isotope.named(name) for name in ("56Fe", "107Ag", "197Au"))
INFO = {"SampleName": "5 ppb", "SegmentInfo": [{"AcquisitionPeriodNs": 25000.0}],
        "NumAccumulations1": 2, "NumAccumulations2": 2}
POINTS = [("blank", 0.0, 20.0, 5.0), ("a", 1.0, 120.0, 11.0), ("b", 2.0, 221.0, 15.0), ("c", 5.0, 519.0, 23.0)]
"""Path, concentration, mean and spread of four standards."""


@pytest.fixture
def standard():
    """Ten points of iron and silver."""
    counts = np.array([[1, 4], [3, 4], [2, 6], [2, 6], [2, 5], [2, 5], [9, 5], [2, 5], [2, 5], [2, 5]])
    return Standard("/runs/10-00-00 A", np.array([55.93, 106.91]), counts, dict(INFO))


@pytest.fixture
def fits():
    """The fits of iron and gold with the same standards."""
    fits = SensitivityFits()
    fits.calculate({"56Fe": POINTS, "197Au": POINTS}, "blank a b c".split(), "Weighted")
    return fits


def test_the_signal_of_a_standard(standard):
    assert standard.name == "5 ppb" and standard.dwell == pytest.approx(1e-4)
    assert standard.time == pytest.approx(np.arange(10) * 1e-4)
    assert standard.signal_of(IRON).tolist() == [1, 3, 2, 2, 2, 2, 9, 2, 2, 2]
    assert standard.measured_mass(SILVER) == 106.91
    standard.info = {**INFO, "SampleName": ""}
    assert standard.name == "10-00-00 A"


def test_the_mean_is_without_what_is_left_out(standard):
    """A range counts for one isotope, or for all of them."""
    assert standard.rate_of(IRON) == pytest.approx((27000.0, 1e4 * np.std([1, 3, 2, 2, 2, 2, 9, 2, 2, 2])))
    assert standard.rate_of(SILVER) == pytest.approx((50000.0, 1e4 * np.std([4, 4, 6, 6, 5, 5, 5, 5, 5, 5])))
    standard.regions = [{"bounds": (5.5e-4, 6.5e-4), "scope": "element", "element_key": "56Fe"},
                        {"bounds": (-1.0, 0.5e-4), "scope": "sample", "element_key": None}]
    assert standard.rate_of(IRON)[0] == pytest.approx(1e4 * 17 / 8)
    assert standard.rate_of(SILVER)[0] == pytest.approx(1e4 * 46 / 9)
    standard.regions[1]["bounds"] = (-1.0, 1.0)
    assert standard.rate_of(SILVER) is None


def test_an_isotope_that_was_not_measured_has_no_signal(standard):
    """It had the signal of the closest mass, here that of silver."""
    assert standard.signal_of(GOLD) is standard.measured_mass(GOLD) is standard.rate_of(GOLD) is None


def test_every_isotope_gets_its_fits(fits):
    found = fits.results["56Fe"]
    assert found["simple"]["slope"] == pytest.approx(np.polyfit([0, 1, 2, 5], [20, 120, 221, 519], 1)[0])
    assert found["zero"]["lod"] == pytest.approx(3 * 5.0 / found["zero"]["slope"])
    assert found["folders"] == ["blank", "a", "b", "c"] and found["density"] == 7.874
    assert fits.chosen == {"56Fe": "Weighted", "197Au": "Weighted"}


def test_one_standard_gives_a_line_through_the_origin():
    fits = SensitivityFits()
    fits.calculate({"56Fe": POINTS[1:2], "197Au": []}, ["a"], "Force through zero")
    found = fits.results["56Fe"]
    assert list(fits.results) == ["56Fe"] and found["single_point"]
    assert {found[key]["slope"] for key in ("zero", "simple", "weighted")} == {120.0}
    assert not fits.toggle("56Fe", 0) and fits.results["56Fe"] is found


def test_leaving_standards_out(fits):
    """Two have to stay. The points are kept, and so is the fit of the other isotope."""
    gold = fits.results["197Au"]
    assert fits.toggle("56Fe", 0) and fits.toggle("56Fe", 3)
    assert not fits.toggle("56Fe", 1)
    found = fits.results["56Fe"]
    assert found["excluded_folders"] == ["blank", "c"] and found["simple"]["slope"] == pytest.approx(101.0)
    assert found["x"] == [0.0, 1.0, 2.0, 5.0] and found["zero"]["lod"] == pytest.approx(
        3 * 11.0 / found["zero"]["slope"])
    assert fits.results["197Au"] is gold
    fits.calculate({"56Fe": POINTS}, "blank a b".split(), "Weighted")
    assert fits.left_out == {"56Fe": {"blank"}}
    assert fits.take_all_back("56Fe") and not fits.take_all_back("56Fe")
    assert fits.results["56Fe"]["excluded_folders"] == []


def test_choosing_the_fits(fits):
    """Of one isotope, of all, or the best one of each. A slope typed by hand stays."""
    slope = fits.results["56Fe"]["simple"]["slope"]
    fits.choose("56Fe", "Manual", 10.0)
    assert fits.typed["56Fe"]["slope"] == slope and fits.chosen["56Fe"] == "Manual"
    fits.choose_for_all("Force through zero", ["56Fe", "197Au"], 10.0)
    assert fits.chosen == {"56Fe": "Manual", "197Au": "Force through zero"}
    fits.choose_for_all(BEST, ["56Fe", "197Au"], 10.0)
    assert fits.chosen == {"56Fe": "Manual", "197Au": fits.best("197Au")}
    fits.choose_for_all("Manual", ["56Fe", "197Au", "107Ag"], 10.0)
    assert set(fits.chosen.values()) == {"Manual"} and fits.typed["107Ag"]["slope"] == 10.0
    fits.forget_slope("56Fe")
    fits.forget_slope("107Ag")
    assert fits.chosen == {"56Fe": fits.best("56Fe"), "197Au": "Manual"}
    assert not any(fits.type_slope("56Fe", slope) for slope in (0.0, -5.0, float("nan"), float("inf")))


def test_a_slope_typed_by_hand_goes_with_new_standards(fits):
    fits.type_slope("56Fe", 100.0)
    louder = [(path, ppb, mean, 2 * spread) for path, ppb, mean, spread in POINTS]
    fits.calculate({"56Fe": louder}, "blank a b c".split(), "Weighted")
    assert fits.results["56Fe"]["manual"] is fits.typed["56Fe"]
    assert fits.typed["56Fe"]["lod"] == pytest.approx(3 * 10.0 / 100.0)


def test_calculating_again_keeps_the_chosen_fit(fits):
    """It went back to the slope that was typed before another fit was chosen."""
    fits.type_slope("56Fe", 100.0)
    fits.choose("56Fe", "Weighted", 10.0)
    fits.calculate({"56Fe": POINTS}, "blank a b c".split(), "Simple linear")
    assert fits.chosen["56Fe"] == "Weighted" and fits.results["56Fe"]["manual"]["slope"] == 100.0
    del fits.chosen["56Fe"]
    fits.calculate({"56Fe": POINTS}, "blank a b c".split(), "Simple linear")
    assert fits.chosen["56Fe"] == "Manual"


def test_a_new_isotope_is_not_typed_by_hand(fits):
    """The method that is shown may be that of an isotope with a slope typed by hand."""
    fits.calculate({"56Fe": POINTS, "107Ag": POINTS}, "blank a b c".split(), "Manual")
    assert fits.chosen["107Ag"] == "Force through zero" and fits.chosen["56Fe"] == "Weighted"


def test_the_state_comes_back(fits):
    """Also from a session file of version 1.15, which has less in it."""
    fits.toggle("56Fe", 0)
    fits.type_slope("197Au", 100.0)
    fits.corrects_drift = True
    for less in ((), ("excluded_points", "sensitivity_overrides")):
        other = SensitivityFits()
        other.restore({name: value for name, value in fits.state().items() if name not in less})
        assert other.left_out == {"56Fe": {"blank"}} and other.corrects_drift
        assert other.chosen == fits.chosen and list(other.typed) == ["197Au"]
        assert other.results["197Au"]["manual"]["slope"] == 100.0
        assert other.refit("56Fe")
        assert other.results["56Fe"]["simple"] == fits.results["56Fe"]["simple"]


def test_the_fits_of_an_old_project(fits, tmp_path):
    """They have no points, or not the paths of their standards."""
    fit = {"slope": 100.0, "intercept": 0.0, "r_squared": 0.99, "bec": 0.0, "lod": 1.0, "loq": 3.0}
    results = {"56Fe": {"zero": dict(fit), "manual": dict(fit), "density": None},
               "197Au": {name: value for name, value in fits.results["197Au"].items() if name != "folders"}}
    other = SensitivityFits()
    other.use(results, {"56Fe": "Manual"})
    assert other.results is results and other.typed["56Fe"]["slope"] == 100.0
    assert results["56Fe"]["folders"] == [] == results["56Fe"]["zero"]["y_fit"]
    assert results["197Au"]["folders"] == ["Point 1", "Point 2", "Point 3", "Point 4"]
    rows = other.checks(SensitivityHistory(str(tmp_path / "h.json")))
    assert [(row["isotope"], row["blank"] is None) for row in rows] == [("56Fe", True), ("197Au", False)]
    assert not other.refit("56Fe") and other.refit("197Au")


def test_the_fits_go_when_standards_go(fits):
    fits.toggle("56Fe", 0)
    fits.type_slope("197Au", 100.0)
    fits.forget_standards(["blank"])
    assert fits.results == {} and fits.left_out == {"56Fe": set()} and list(fits.typed) == ["197Au"]
    assert not fits.refit("56Fe")
