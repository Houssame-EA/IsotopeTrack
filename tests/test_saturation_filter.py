"""The non-linearity filter: shape measures in core, settings and actions in app."""
import numpy as np
import pytest

from core.detection.saturation import (
    clamp_top_frac,
    find_saturation_windows,
    merge_time_windows,
    particle_apex_time,
    particle_flat_ratio,
    particle_fwhm_s,
    split_by_windows,
    split_multi_by_windows,
)

DWELL = 1e-4


def _peak(shape, n=2000, center=1000, half=40, height=500.0):
    t = np.arange(n) * DWELL
    s = np.zeros(n)
    x = np.arange(-half, half + 1)
    if shape == "gauss":
        s[center - half:center + half + 1] = height * np.exp(-0.5 * (x / (half / 4.0)) ** 2)
    else:
        s[center - half:center + half + 1] = height * np.clip(1.6 - np.abs(x) / half, 0, 1)
    p = {"left_idx": center - half, "right_idx": center + half, "SNR": 50.0}
    return t, s, p


def test_fwhm_of_a_gaussian_matches_theory():
    t, s, p = _peak("gauss")
    sigma_s = (40 / 4.0) * DWELL
    assert particle_fwhm_s(p, t, s) == pytest.approx(2.3548 * sigma_s, rel=0.1)


def test_stored_fwhm_and_apex_are_preferred():
    t, s, p = _peak("gauss")
    assert particle_fwhm_s({**p, "fwhm_s": 0.007}, t, s) == 0.007
    assert particle_apex_time({**p, "peak_time": 0.123}, t) == 0.123
    assert particle_apex_time(p, t) == pytest.approx(1000 * DWELL)


def test_fwhm_without_signal_is_zero_so_never_flagged():
    t, _s, p = _peak("gauss")
    assert particle_fwhm_s(p, t, None) == 0.0


def test_flat_ratio_separates_gaussian_and_flat_top():
    t, s, p = _peak("gauss")
    assert particle_flat_ratio(p, t, s, 0.90) == pytest.approx(0.39, abs=0.08)
    t, s, p = _peak("flat")
    assert particle_flat_ratio(p, t, s, 0.90) > 0.5


def test_top_frac_is_kept_between_50_and_99_percent():
    assert clamp_top_frac(0.2) == 0.50
    assert clamp_top_frac(1.5) == 0.99
    assert clamp_top_frac(0.8) == 0.8


def test_merge_time_windows():
    assert merge_time_windows([]) == []
    assert merge_time_windows([(3, 4), (1, 2), (1.5, 2.5), (4, 5)]) == [(1, 2.5), (3, 5)]


def test_windows_are_flagged_only_for_large_wide_flat_peaks():
    t, s, flat = _peak("flat")
    _t, g, gauss = _peak("gauss", center=500, half=8)
    detected = {("Au", 197.0): [flat, gauss], ("Fe", 56.0): [{**flat, "SNR": 2.0}]}
    signals = {("Au", 197.0): s + g, ("Fe", 56.0): s}
    windows = find_saturation_windows(detected, t, signals.get, 1.5e-3, 10.0, 0.5, 0.9)
    assert windows == [(t[flat["left_idx"]], t[flat["right_idx"]])]


def test_split_by_windows_uses_the_apex_and_drops_none():
    t = np.arange(100) * 1.0
    inside = {"left_idx": 10, "right_idx": 20}
    outside = {"left_idx": 50, "right_idx": 60}
    kept, removed = split_by_windows([inside, None, outside], [(12.0, 18.0)], t)
    assert removed == [inside] and kept == [outside]
    kept, removed = split_multi_by_windows(
        [{"start_time": 5, "end_time": 11}, {"start_time": 30, "end_time": 31}], [(10.0, 12.0)])
    assert len(removed) == 1 and removed[0]["start_time"] == 5 and len(kept) == 1


@pytest.fixture
def window():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from mainwindow import MainWindow
    w = MainWindow()
    yield w
    w.unsaved_changes = False
    w.close()


def test_window_setting_attributes_are_the_filter_settings(window):
    from app.saturation import WINDOW_ATTRIBUTES, SaturationFilter
    assert isinstance(window.saturation_filter, SaturationFilter)
    for name, field in WINDOW_ATTRIBUTES.items():
        assert getattr(window, name) == getattr(window.saturation_filter, field)
    window.saturation_filter_ms = 2.5
    assert window.saturation_filter.fwhm_ms == 2.5
    window.saturation_filter.enabled = True
    assert window.saturation_filter_enabled is True


def test_filter_and_restore_round_trip_on_the_window(window):
    t, s, flat = _peak("flat", n=4000, center=2000)
    _t, g, normal = _peak("gauss", n=4000, center=800, half=8)
    window.data_by_sample["S"] = {196.966569: s + g}
    window.time_array_by_sample["S"] = t
    window.sample_detected_peaks["S"] = {("Au", 196.966569): [normal, flat]}
    window.current_sample = "S"
    window.data = window.data_by_sample["S"]
    window.saturation_filter_enabled = True
    assert window.apply_saturation_filter() == 1
    assert window.sample_detected_peaks["S"][("Au", 196.966569)] == [normal]
    assert window.get_saturation_excluded_time("S") > 0
    assert window.restore_saturation_filtered() == 1
    assert window.sample_detected_peaks["S"][("Au", 196.966569)] == [normal, flat]
    assert "S" not in window.saturation_windows



def test_filter_holds_its_window_weakly(window):
    """No reference loop window -> filter -> window, which kept closed windows alive."""
    import gc
    filt = window.saturation_filter
    assert filt._window is window
    assert not any(obj is window for obj in gc.get_referents(vars(filt)))
