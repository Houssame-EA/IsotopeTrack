"""The linear-range filter: limits and windows in core, settings and actions in app."""
import math

import numpy as np
import pytest

from core.detection.saturation import (
    LIMIT_COEFF,
    LIMIT_MASS_EXP,
    MASS_ONLY_COEFF,
    MASS_ONLY_EXP,
    above_limit,
    accumulation_factor,
    find_saturation_windows,
    linear_limit,
    merge_time_windows,
    particle_apex_time,
    peak_fwhm_ns,
    run_accumulations,
    run_period_ns,
    split_by_windows,
    split_multi_by_windows,
)

RUN_INFO = {
    "MassCalCoefficients": [-0.21525465415495937, 0.0006136135564601879],
    "SampleRateGsSec": 2.0,
    "SegmentInfo": [{"AcquisitionTriggerDelayNs": 7650.0, "AcquisitionPeriodNs": 25550.0}],
    "NumAccumulations1": 8,
    "NumAccumulations2": 1,
}


def _spectrum(peaks, n=40000):
    """Gaussian peaks ``{mass: fwhm_ns}`` placed with the run's mass calibration."""
    a, b = RUN_INFO["MassCalCoefficients"]
    t = 7650.0 + np.arange(n) / 2.0
    y = np.full(n, 5.0)
    for mass, fwhm in peaks.items():
        t0 = (math.sqrt(mass) - a) / b
        sigma = fwhm / 2.3548
        y += 1e5 * np.exp(-0.5 * ((t - t0) / sigma) ** 2)
    return y


def test_peak_width_is_read_from_the_spectrum():
    spec = _spectrum({63.0: 1.8, 208.0: 3.0})
    assert peak_fwhm_ns(spec, RUN_INFO, 63.0) == pytest.approx(1.8, rel=0.05)
    assert peak_fwhm_ns(spec, RUN_INFO, 208.0) == pytest.approx(3.0, rel=0.05)
    assert peak_fwhm_ns(spec, RUN_INFO, 120.0) is None


def test_limit_follows_width_and_mass_at_8_accumulations():
    assert linear_limit(208.0, 3.0) == pytest.approx(LIMIT_COEFF * 3.0 * 208.0 ** LIMIT_MASS_EXP)
    assert linear_limit(208.0, 3.0) == pytest.approx(2150, rel=0.05)
    assert linear_limit(28.0, None) == pytest.approx(MASS_ONLY_COEFF * 28.0 ** MASS_ONLY_EXP)


def test_accumulation_factor_is_linear_then_levels_off():
    assert accumulation_factor(8, 25550.0) == 1.0
    assert accumulation_factor(4, 25550.0) == pytest.approx(0.52, abs=0.02)
    assert accumulation_factor(16, 25550.0) == pytest.approx(1.72, abs=0.03)
    assert accumulation_factor(64, 25550.0) == pytest.approx(2.26, abs=0.05)
    assert linear_limit(208.0, 3.0, 4, 25550.0) == pytest.approx(
        0.5 * linear_limit(208.0, 3.0), rel=0.05)


def test_run_info_fields():
    assert run_accumulations(RUN_INFO) == 8
    assert run_period_ns(RUN_INFO) == 25550.0
    assert run_accumulations({}) is None and run_period_ns({}) is None


def test_merge_time_windows():
    assert merge_time_windows([]) == []
    assert merge_time_windows([(3, 4), (1, 2), (1.5, 2.5), (4, 5)]) == [(1, 2.5), (3, 5)]


def test_windows_are_flagged_only_above_the_isotope_limit():
    t = np.arange(100) * 1.0
    big = {"left_idx": 10, "right_idx": 12, "max_height": 2500.0}
    small = {"left_idx": 40, "right_idx": 42, "max_height": 900.0}
    cu = {"left_idx": 60, "right_idx": 61, "max_height": 900.0}
    detected = {("Pb", 208.0): [big, small], ("Cu", 63.0): [cu], ("X", 1.0): [big]}
    windows = find_saturation_windows(
        detected, t, {("Pb", 208.0): 2100.0, ("Cu", 63.0): 850.0, ("X", 1.0): None})
    assert windows == [(10.0, 12.0), (60.0, 61.0)]
    assert above_limit(big, 2100.0) and not above_limit(big, None) and not above_limit(None, 1.0)


def test_split_by_windows_uses_the_apex_and_drops_none():
    t = np.arange(100) * 1.0
    inside = {"left_idx": 10, "right_idx": 20}
    outside = {"left_idx": 50, "right_idx": 60}
    assert particle_apex_time({**inside, "peak_time": 0.123}, t) == 0.123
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


def _load(window, spectrum=True):
    t = np.arange(4000) * 2.044e-4
    normal = {"left_idx": 800, "right_idx": 802, "max_height": 900.0, "peak_time": t[801]}
    big = {"left_idx": 2000, "right_idx": 2002, "max_height": 2600.0, "peak_time": t[2001]}
    cu = {"left_idx": 2000, "right_idx": 2001, "max_height": 300.0, "peak_time": t[2001]}
    window.time_array_by_sample["S"] = t
    window.sample_detected_peaks["S"] = {("Pb", 207.9767): [normal, big], ("Cu", 62.9296): [cu]}
    window.sample_run_info["S"] = dict(RUN_INFO)
    if spectrum:
        window.sample_raw_spectrum["S"] = {
            "spectrum": _spectrum({207.9767: 3.0, 62.9296: 1.8}), "n_snapshots": 1}
    else:
        window._raw_spectrum_missing.add("S")
    window.current_sample = "S"
    return normal, big, cu


def test_window_setting_attributes_are_the_filter_settings(window):
    from app.saturation import WINDOW_ATTRIBUTES, SaturationFilter
    assert isinstance(window.saturation_filter, SaturationFilter)
    for name, field in WINDOW_ATTRIBUTES.items():
        assert getattr(window, name) == getattr(window.saturation_filter, field)
    window.saturation_limit_overrides = {"Pb-207.9767": 1500.0}
    assert window.saturation_filter.overrides == {"Pb-207.9767": 1500.0}
    window.saturation_filter.enabled = True
    assert window.saturation_filter_enabled is True


def test_limits_come_from_the_spectrum_then_the_mass_then_typed(window):
    from app.saturation import SOURCE_MASS, SOURCE_SPECTRUM, SOURCE_TYPED
    _load(window)
    info = window.saturation_filter.limit_info("S")
    pb = info[("Pb", 207.9767)]
    assert pb["source"] == SOURCE_SPECTRUM and pb["fwhm_ns"] == pytest.approx(3.0, rel=0.05)
    assert pb["limit"] == pytest.approx(linear_limit(207.9767, pb["fwhm_ns"]))
    window.saturation_limit_overrides = {"Pb-207.9767": 1500.0}
    pb = window.saturation_filter.limit_info("S")[("Pb", 207.9767)]
    assert pb["source"] == SOURCE_TYPED and pb["limit"] == 1500.0
    window.saturation_limit_overrides = {}
    window.sample_raw_spectrum.pop("S")
    window._raw_spectrum_missing.add("S")
    assert window.saturation_filter.limit_info("S")[("Pb", 207.9767)]["source"] == SOURCE_MASS


def test_no_run_info_means_no_limit(window):
    from app.saturation import SOURCE_NONE
    _load(window)
    window.sample_run_info.pop("S")
    info = window.saturation_filter.limit_info("S")
    assert info[("Pb", 207.9767)] == {
        "limit": None, "source": SOURCE_NONE, "fwhm_ns": None, "accumulations": None}


def test_filter_and_restore_round_trip_on_the_window(window):
    normal, big, cu = _load(window)
    window.saturation_filter_enabled = True
    assert window.apply_saturation_filter() == 2
    assert window.sample_detected_peaks["S"][("Pb", 207.9767)] == [normal]
    assert window.sample_detected_peaks["S"][("Cu", 62.9296)] == []
    assert window.get_saturation_excluded_time("S") > 0
    assert window.saturation_filter.highlighted("S", ("Pb", 207.9767)) == [big]
    assert window.restore_saturation_filtered() == 2
    assert window.sample_detected_peaks["S"][("Pb", 207.9767)] == [normal, big]
    assert "S" not in window.saturation_windows


def test_highlight_only_keeps_particles_and_time(window):
    normal, big, cu = _load(window)
    window.saturation_filter_enabled = True
    window.saturation_remove = False
    assert window.apply_saturation_filter() == 1
    assert window.sample_detected_peaks["S"][("Pb", 207.9767)] == [normal, big]
    assert window.get_saturation_excluded_time("S") == 0.0
    assert window.saturation_windows.get("S", []) == []
    assert window.saturation_filter.highlighted("S", ("Pb", 207.9767)) == [big]
    assert window.saturation_filter.highlighted("S", ("Cu", 62.9296)) == []


def test_filter_holds_its_window_weakly(window):
    """No reference loop window -> filter -> window, which kept closed windows alive."""
    import gc
    filt = window.saturation_filter
    assert filt._window is window
    assert not any(obj is window for obj in gc.get_referents(vars(filt)))


def test_markers_separate_own_limit_from_another_isotope(window):
    normal, big, cu = _load(window)
    window.saturation_filter_enabled = True
    window.apply_saturation_filter()
    own, others = window.saturation_filter.highlight_groups("S", ("Pb", 207.9767))
    assert [p for p, _ in own] == [big] and others == []
    assert own[0][1].startswith("208Pb: 2,600 > ")
    own, others = window.saturation_filter.highlight_groups("S", ("Cu", 62.9296))
    assert own == [] and [p for p, _ in others] == [cu]
    assert others[0][1].startswith("208Pb: 2,600 > ")


def test_highlight_only_has_no_removed_with_another_isotope(window):
    normal, big, cu = _load(window)
    window.saturation_filter_enabled = True
    window.saturation_remove = False
    window.apply_saturation_filter()
    own, others = window.saturation_filter.highlight_groups("S", ("Cu", 62.9296))
    assert own == [] and others == []


def test_toggling_rebuilds_every_sample_and_flags_results(window, monkeypatch):
    import ui.dialogs.saturation as sui
    _load(window)
    window.sample_detected_peaks["T"] = {}
    rebuilt = []
    monkeypatch.setattr(window, "rebuild_particle_data", lambda s=None: rebuilt.append(s))
    flagged = []
    monkeypatch.setattr(window, "_mark_results_changed", lambda: flagged.append(True))
    sui.on_toggled(window, True)
    assert "T" in rebuilt and flagged
    rebuilt.clear(); flagged.clear()
    sui.on_toggled(window, False)
    assert "T" in rebuilt and flagged
