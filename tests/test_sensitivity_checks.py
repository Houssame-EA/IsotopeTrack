"""Tests for core/calibration/sensitivity_checks.py and the Checks window data."""
import numpy as np
import pytest

from core.calibration import regression
from core.calibration import sensitivity_checks as sc
from core.calibration.sensitivity_fits import SensitivityFits


class TestSlopeUncertainty:
    def test_matches_scipy_linregress(self):
        from scipy import stats
        x = np.array([0.0, 1.0, 5.0, 10.0, 20.0])
        y = 1000 * x + 50 + np.array([30.0, -20.0, 40.0, -50.0, 10.0])
        res = regression.slope_uncertainty(x, y, method='simple')
        assert res['se'] == pytest.approx(stats.linregress(x, y).stderr)
        assert res['ci95'] == pytest.approx(stats.t.ppf(0.975, 3) * res['se'])

    def test_perfect_line_has_zero_error(self):
        x = np.array([1.0, 2.0, 3.0])
        for method in ('zero', 'simple'):
            assert regression.slope_uncertainty(x, 4 * x, method=method)['se'] == pytest.approx(0.0, abs=1e-9)

    def test_too_few_points_is_nan(self):
        assert np.isnan(regression.slope_uncertainty([1.0, 2.0], [1.0, 2.0])['se'])

    def test_weighted_uses_known_sigma(self):
        x = np.array([0.0, 1.0, 2.0])
        s = np.array([1.0, 1.0, 1.0])
        res = regression.slope_uncertainty(x, 2 * x, s, method='weighted')
        assert res['se'] == pytest.approx(np.sqrt(3 / (3 * 5 - 9)))


class TestLinearity:
    """The checks say the same as the message "Not linear"."""

    @staticmethod
    def fits(factor=1.0, chosen="Simple linear", least=0):
        x = [0.0, 1.0, 5.0, 10.0, 50.0][least:]
        found = SensitivityFits()
        found.calculate({"56Fe": [(f"run {ppb}", ppb, (1000 * ppb + 10) * (factor if ppb == 10 else 1), 5.0) for ppb in x]},
                        [f"run {ppb}" for ppb in x], chosen)
        return found

    def test_a_standard_in_the_middle_is_flagged(self):
        """It was only looked at the highest one."""
        line = self.fits(0.8)._linearity("56Fe")
        assert line["flag"] and line["at_x"] == 10 and line["deviation_pct"] == pytest.approx(-20.0, abs=0.5)

    def test_a_standard_that_is_left_out_does_not_count(self):
        found = self.fits(0.8)
        assert found.toggle("56Fe", 3)
        line = found._linearity("56Fe")
        assert not line["flag"] and line["up_to"] == 50

    def test_needs_four_standards(self):
        assert self.fits(least=2)._linearity("56Fe") is None

    def test_a_slope_typed_by_hand_has_no_line(self):
        found = self.fits(0.8)
        assert found.type_slope("56Fe", 900.0) and found._linearity("56Fe") is None


class TestAbundance:
    def test_isotope_with_extra_signal_is_flagged(self):
        res = sc.abundance_check({
            '140Ce': ('Ce', 884.5, 88.45),
            '142Ce': ('Ce', 111.1 * 1.3, 11.11),
            '138Ce': ('Ce', 2.51, 0.251),
        })
        assert res['142Ce']['flag']
        assert res['142Ce']['deviation_pct'] == pytest.approx(30.0, abs=0.1)
        assert not res['140Ce']['flag']

    def test_single_isotope_elements_are_skipped(self):
        assert sc.abundance_check({'197Au': ('Au', 500.0, 100.0)}) == {}


class TestDrift:
    def test_repeated_standard_change_is_reported(self):
        res = sc.repeat_standard_drift([0, 1, 5, 10, 5], [0, 100, 500, 1000, 450])
        assert res['at_x'] == 5 and res['repeats'] == 2
        assert res['max_drift_pct'] == pytest.approx(-10.0)
        assert res['flag']

    def test_no_repeats(self):
        assert sc.repeat_standard_drift([0, 1, 5], [0, 1, 5]) is None

    def test_repeated_blanks_are_ignored(self):
        assert sc.repeat_standard_drift([0, 0, 1], [5, 9, 100]) is None


class TestBlank:
    def test_zero_standard_is_a_blank(self):
        assert sc.blank_source([0.0, 1.0])['is_blank']

    def test_without_zero_the_lowest_standard_is_used(self):
        res = sc.blank_source([0.5, 1.0])
        assert not res['is_blank'] and res['x'] == 0.5


class TestHistory:
    def test_compare_with_latest_earlier_day(self, tmp_path):
        h = sc.SensitivityHistory(str(tmp_path / 'h.json'))
        h.record({'56Fe': 1000.0}, day='2026-10-01')
        h.record({'56Fe': 1100.0}, day='2026-10-05')
        h.record({'56Fe': 700.0}, day='2026-10-09')
        res = sc.SensitivityHistory(str(tmp_path / 'h.json')).compare('56Fe', 700.0, day='2026-10-09')
        assert res['day'] == '2026-10-05'
        assert res['change_pct'] == pytest.approx(-36.36, abs=0.01)
        assert res['flag']

    def test_same_day_replaces(self, tmp_path):
        h = sc.SensitivityHistory(str(tmp_path / 'h.json'))
        h.record({'K': 1.0}, day='2026-10-09')
        h.record({'K': 2.0}, day='2026-10-09')
        assert h.data['K'] == {'2026-10-09': 2.0}
        assert h.compare('K', 2.0, day='2026-10-09') is None


def fits_of(points, isotopes=("140Ce",)):
    """The fits of isotopes that were measured with the same standards."""
    fits = SensitivityFits()
    fits.calculate({isotope: points[isotope] for isotope in isotopes}, "abcdefgh", "Simple linear")
    return fits


def test_every_check_of_a_calibration(tmp_path):
    """The warnings are counted for each isotope."""
    history = sc.SensitivityHistory(str(tmp_path / 'h.json'))
    points = {name: [(path, x, slope * x + 20.0, 5.0) for path, x in zip("abcde", (0.0, 1.0, 5.0, 10.0, 20.0))]
              for name, slope in (("142Ce", 111.1 * 1.4), ("140Ce", 884.5))}
    fits = fits_of(points, points)
    assert np.isfinite(fits.results['140Ce']['simple']['slope_se'])
    rows = fits.checks(history)
    assert [row["isotope"] for row in rows] == ["140Ce", "142Ce"]
    assert rows[1]['abundance']['flag'] and [row['warnings'] for row in rows] == [1, 1]
    assert rows[0]['blank']['is_blank'] and rows[0]["method"] == "simple"
    fits.toggle("140Ce", 0)
    fits.type_slope("142Ce", 111.1)
    rows = fits.checks(history)
    assert rows[0]["blank"] == {"x": 1.0, "is_blank": False}
    assert rows[1]["method"] == "manual" and np.isnan(rows[1]["ci95"]) and not rows[1]["abundance"]["flag"]


class TestDriftFactors:
    def test_interpolates_between_bracketing_repeats(self):
        x = [5, 0, 1, 10, 5, 20, 5]
        y = [500, 0, 98, 960, 480, 1880, 460]
        f = sc.drift_factors(x, y)
        assert f[0] == pytest.approx(1.0)
        assert f[4] == pytest.approx(0.96)
        assert f[6] == pytest.approx(0.92)
        assert f[2] == pytest.approx(1.0 - 0.04 * 2 / 4)
        assert f[5] == pytest.approx(0.94)

    def test_correction_restores_a_linear_calibration(self):
        x = np.array([5.0, 1.0, 10.0, 5.0, 20.0, 5.0])
        true = 100.0 * x
        decay = np.linspace(1.0, 0.85, x.size)
        f = sc.drift_factors(x, true * decay)
        assert true * decay / f == pytest.approx(true)

    def test_excluded_repeat_is_not_used(self):
        f = sc.drift_factors([5, 1, 5], [500, 100, 400], included=[True, True, False])
        assert f is None

    def test_no_repeat(self):
        assert sc.drift_factors([0, 1, 5], [0, 1, 5]) is None


def test_a_calibration_with_and_without_drift_correction(tmp_path):
    x = np.array([5.0, 1.0, 10.0, 5.0, 20.0, 5.0])
    y = 100.0 * x * np.linspace(1.0, 0.85, x.size)
    points = {"39K": list(zip("abcdef", x, y, np.full(x.size, 2.0)))}
    history = sc.SensitivityHistory(str(tmp_path / 'h.json'))
    fits = fits_of(points, points)
    assert 'drift_factors' not in fits.results["39K"] and fits.checks(history)[0]["drift"]["flag"]
    fits.corrects_drift = True
    fits.calculate(points, "abcdef", "Simple linear")
    found = fits.results["39K"]
    assert found['simple']['slope'] == pytest.approx(100.0) and found['y_raw'] == pytest.approx(y.tolist())
    drift = fits.checks(history)[0]["drift"]
    assert drift['corrected'] and not drift['flag'] and drift['max_drift_pct'] < -10
    fits.toggle("39K", 1)
    assert fits.results["39K"]['y_raw'] == pytest.approx(y.tolist())
    assert fits.results["39K"]['simple']['slope'] == pytest.approx(100.0)
