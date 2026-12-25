"""The linear-range filter: limits and windows in core, settings and actions in app."""
import numpy as np
import pytest

from core.detection.saturation import (
    LIMIT_COEFF,
    LIMIT_MASS_EXP,
    above_limit,
    accumulation_factor,
    clean_isotopes,
    day_factor,
    find_saturation_windows,
    isotope_pairs,
    linear_limit,
    merge_time_windows,
    pair_limit,
    particle_apex_time,
    run_accumulations,
    run_period_ns,
    split_by_windows,
)

RUN_INFO = {
    "MassCalCoefficients": [-0.21525465415495937, 0.0006136135564601879],
    "SampleRateGsSec": 2.0,
    "SegmentInfo": [{"AcquisitionTriggerDelayNs": 7650.0, "AcquisitionPeriodNs": 25550.0}],
    "NumAccumulations1": 8,
    "NumAccumulations2": 1,
}

TABLE = {
    "Cu": [(63, 62.9296, 0.6915), (65, 64.9278, 0.3085)],
    "Fe": [(54, 53.9396, 0.0585), (56, 55.9349, 0.9175), (57, 56.9354, 0.0212), (58, 57.9333, 0.0028)],
    "Ni": [(58, 57.9353, 0.6808), (60, 59.9308, 0.2622), (61, 60.9311, 0.0114), (62, 61.9283, 0.0363)],
    "Cr": [(52, 51.9405, 0.8379), (54, 53.9389, 0.0237)],
    "Ag": [(107, 106.9051, 0.5184), (109, 108.9048, 0.4816)],
    "Au": [(197, 196.9666, 1.0)],
}

TRUE_FACTOR = 0.65


def _saturating_pair(mass=62.9296, ratio=0.6915 / 0.3085, factor=TRUE_FACTOR, n=60000, seed=3):
    """Whole-run signals of a major and a reference isotope with large particles.

    The major isotope follows m = t * (1 + (t / L') ** 4) ** -0.25, which has
    lost 3 % at t = 0.60 L'; L' is set so that this happens at
    ``factor`` times the equation limit.
    """
    rng = np.random.default_rng(seed)
    t3 = factor * linear_limit(mass)
    knee = t3 / ((0.97 ** -4 - 1.0) ** 0.25)
    true = np.zeros(n)
    starts = rng.choice(np.arange(5, n - 5, 6), size=2500, replace=False)
    heights = np.exp(rng.uniform(np.log(30.0), np.log(4.0 * t3), size=starts.size))
    for s0, h in zip(starts, heights):
        true[s0:s0 + 3] += h * np.array([0.4, 1.0, 0.4])
    measured = true * (1.0 + (true / knee) ** 4) ** -0.25
    major = rng.poisson(2.0 + measured).astype(float)
    reference = rng.poisson(1.0 + true / ratio).astype(float)
    return major, reference


def test_limit_follows_the_mass_at_8_accumulations():
    assert linear_limit(208.0) == pytest.approx(LIMIT_COEFF * 208.0 ** LIMIT_MASS_EXP)
    assert linear_limit(207.9767) == pytest.approx(1470, rel=0.01)
    assert linear_limit(62.9296) == pytest.approx(948, rel=0.01)
    assert linear_limit(208.0, 0.64) == pytest.approx(0.64 * linear_limit(208.0))


def test_accumulation_factor_is_linear_then_levels_off():
    assert accumulation_factor(8, 25550.0) == 1.0
    assert accumulation_factor(4, 25550.0) == pytest.approx(0.52, abs=0.02)
    assert accumulation_factor(16, 25550.0) == pytest.approx(1.72, abs=0.03)
    assert accumulation_factor(64, 25550.0) == pytest.approx(2.26, abs=0.05)
    assert linear_limit(208.0, 1.0, 4, 25550.0) == pytest.approx(
        0.52 * linear_limit(208.0), rel=0.05)


def test_clean_isotopes_leave_out_shared_masses():
    clean = clean_isotopes(TABLE)
    assert [n for n, _m, _f in clean["Ni"]] == [60, 62, 61]
    assert [n for n, _m, _f in clean["Fe"]] == [56, 57]
    assert "Cr" not in clean and "Au" not in clean


def test_isotope_pairs_need_an_abundance_gap_and_skip_the_hydride_mass():
    pairs = {(s, round(a), round(b)) for s, a, b, _r in isotope_pairs(TABLE, TABLE)}
    assert pairs == {("Cu", 63, 65), ("Ni", 60, 62)}
    assert isotope_pairs(TABLE, ["Au", "Ag"]) == []


def test_pair_limit_finds_the_3_percent_loss():
    major, reference = _saturating_pair()
    measured, equation = pair_limit(major, reference, 62.9296, 0.6915 / 0.3085)
    assert equation == pytest.approx(linear_limit(62.9296))
    assert measured / equation == pytest.approx(TRUE_FACTOR, rel=0.12)


def test_pair_limit_needs_large_particles_and_a_strong_reference():
    major, reference = _saturating_pair()
    small = np.minimum(major, 0.3 * linear_limit(62.9296))
    assert pair_limit(small, reference, 62.9296, 2.24) is None
    assert pair_limit(major, reference, 62.9296, 100.0) is None


def test_day_factor_is_the_median_ratio():
    assert day_factor([(60.0, 100.0), (70.0, 100.0), (200.0, 100.0)]) == pytest.approx(0.7)
    assert day_factor([]) is None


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
    detected = {"208Pb": [big, small], "63Cu": [cu], "1X": [big]}
    windows = find_saturation_windows(
        detected, t, {"208Pb": 2100.0, "63Cu": 850.0, "1X": None})
    assert windows == [(10.0, 12.0), (60.0, 61.0)]
    assert above_limit(big, 2100.0) and not above_limit(big, None) and not above_limit(None, 1.0)


def test_the_windows_of_many_particles():
    """Also windows that touch or lie in each other, and a particle on the edge of one."""
    rng = np.random.default_rng(6)
    for count in (0, 1, 40):
        starts = rng.integers(0, 200, count)
        windows = [(float(start), float(start + size))
                   for start, size in zip(starts, rng.integers(0, 6, count))]
        particles = [{"peak_time": float(t)} for t in rng.integers(0, 210, 300)]
        inside = [any(t0 <= p["peak_time"] <= t1 for t0, t1 in windows) for p in particles]
        kept, removed = split_by_windows(particles, windows, None)
        assert removed == [p for p, out in zip(particles, inside) if out]
        assert kept == [p for p, out in zip(particles, inside) if not out]
        assert bool(removed) == bool(count)


def test_split_by_windows_uses_the_apex_and_drops_none():
    t = np.arange(100) * 1.0
    inside = {"left_idx": 10, "right_idx": 20}
    outside = {"left_idx": 50, "right_idx": 60}
    assert particle_apex_time({**inside, "peak_time": 0.123}, t) == 0.123
    kept, removed = split_by_windows([inside, None, outside], [(12.0, 18.0)], t)
    assert removed == [inside] and kept == [outside]


@pytest.fixture
def window():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from ui.main_window import MainWindow
    w = MainWindow()
    yield w
    w.unsaved_changes = False
    w.close()


def _load(window):
    t = np.arange(4000) * 2.044e-4
    normal = {"left_idx": 800, "right_idx": 802, "max_height": 900.0, "peak_time": t[801]}
    big = {"left_idx": 2000, "right_idx": 2002, "max_height": 2600.0, "peak_time": t[2001]}
    cu = {"left_idx": 2000, "right_idx": 2001, "max_height": 300.0, "peak_time": t[2001]}
    window.time_array_by_sample["S"] = t
    window.selected_isotopes = {"Cu": [62.9296], "Pb": [207.9767]}
    window.sample_detected_peaks["S"] = {"208Pb": [normal, big], "63Cu": [cu]}
    window.sample_run_info["S"] = dict(RUN_INFO)
    window.current_sample = "S"
    return normal, big, cu


def test_window_setting_attributes_are_the_filter_settings(window):
    from app.saturation import WINDOW_ATTRIBUTES, SaturationFilter
    assert isinstance(window.saturation_filter, SaturationFilter)
    for name, field in WINDOW_ATTRIBUTES.items():
        assert getattr(window, name) == getattr(window.saturation_filter, field)
    window.saturation_limit_overrides = {"208Pb": 1500.0}
    assert window.saturation_filter.overrides == {"208Pb": 1500.0}
    window.saturation_filter.enabled = True
    assert window.saturation_filter_enabled is True


def test_limits_come_from_the_equation_then_typed(window):
    from app.saturation import SOURCE_EQUATION, SOURCE_TYPED
    _load(window)
    info = window.saturation_filter.limit_info("S")
    pb = info["208Pb"]
    assert pb["source"] == SOURCE_EQUATION
    assert pb["limit"] == pytest.approx(linear_limit(207.9767))
    window.saturation_limit_overrides = {"208Pb": 1500.0}
    pb = window.saturation_filter.limit_info("S")["208Pb"]
    assert pb["source"] == SOURCE_TYPED and pb["limit"] == 1500.0


def test_day_factor_is_1_and_not_measured_without_isotope_pairs(window):
    _load(window)
    info = window.saturation_filter.factor_info()
    assert info == {"factor": 1.0, "measured": False, "pairs": []}


def test_day_factor_is_measured_from_the_project_and_scales_the_limits(window):
    _load(window)
    major, reference = _saturating_pair()
    window.data_by_sample["S"] = {"63Cu": major}
    window.session_reserve["S"] = {"65Cu": reference}
    window.selected_isotopes = {"Cu": [62.9296], "Pb": [207.9767]}
    info = window.saturation_filter.factor_info()
    assert info["measured"] and len(info["pairs"]) == 1
    pair = info["pairs"][0]
    assert pair["element"] == "Cu" and round(pair["reference"]) == 65
    assert info["factor"] == pytest.approx(TRUE_FACTOR, rel=0.12)
    pb = window.saturation_filter.limit_info("S")["208Pb"]
    assert pb["limit"] == pytest.approx(info["factor"] * linear_limit(207.9767))


def test_no_run_info_means_no_limit(window):
    from app.saturation import SOURCE_NONE
    _load(window)
    window.sample_run_info.pop("S")
    info = window.saturation_filter.limit_info("S")
    assert info["208Pb"] == {"limit": None, "source": SOURCE_NONE, "accumulations": None}


def test_filter_and_restore_round_trip_on_the_window(window):
    normal, big, cu = _load(window)
    window.saturation_filter_enabled = True
    assert window.saturation_filter.apply() == 2
    assert window.sample_detected_peaks["S"]["208Pb"] == [normal]
    assert window.sample_detected_peaks["S"]["63Cu"] == []
    assert window.saturation_filter.excluded_time("S") > 0
    assert window.saturation_filter.highlighted("S", "208Pb") == [big]
    assert window.saturation_filter.restore() == 2
    assert window.sample_detected_peaks["S"]["208Pb"] == [normal, big]
    assert "S" not in window.saturation_windows


def test_highlight_only_keeps_particles_and_time(window):
    normal, big, cu = _load(window)
    window.saturation_filter_enabled = True
    window.saturation_remove = False
    assert window.saturation_filter.apply() == 1
    assert window.sample_detected_peaks["S"]["208Pb"] == [normal, big]
    assert window.saturation_filter.excluded_time("S") == 0.0
    assert window.saturation_windows.get("S", []) == []
    assert window.saturation_filter.highlighted("S", "208Pb") == [big]
    assert window.saturation_filter.highlighted("S", "63Cu") == []


def test_filter_holds_its_window_weakly(window):
    """No reference loop window -> filter -> window, which kept closed windows alive."""
    import gc
    filt = window.saturation_filter
    assert filt._window is window
    assert not any(obj is window for obj in gc.get_referents(vars(filt)))


def test_markers_separate_own_limit_from_another_isotope(window):
    normal, big, cu = _load(window)
    window.saturation_filter_enabled = True
    window.saturation_filter.apply()
    own, others = window.saturation_filter.highlight_groups("S", "208Pb")
    assert [p for p, _ in own] == [big] and others == []
    assert own[0][1].startswith("208Pb: 2,600 > ")
    own, others = window.saturation_filter.highlight_groups("S", "63Cu")
    assert own == [] and [p for p, _ in others] == [cu]
    assert others[0][1].startswith("208Pb: 2,600 > ")


def test_highlight_only_has_no_removed_with_another_isotope(window):
    normal, big, cu = _load(window)
    window.saturation_filter_enabled = True
    window.saturation_remove = False
    window.saturation_filter.apply()
    own, others = window.saturation_filter.highlight_groups("S", "63Cu")
    assert own == [] and others == []


def test_toggling_puts_the_particles_of_every_sample_together_again(window):
    """Also of the one that is not open, and Results shows that something changed."""
    import ui.dialogs.saturation as sui
    _load(window)
    peaks = {name: [{**peak, "total_counts": 100.0} for peak in mine]
             for name, mine in window.sample_detected_peaks["S"].items()}
    for sample in ("S", "T"):
        window.time_array_by_sample[sample] = window.time_array_by_sample["S"]
        window.sample_run_info[sample] = dict(RUN_INFO)
        window.sample_detected_peaks[sample] = {name: list(mine) for name, mine in peaks.items()}

    def particles(sample):
        return [particle["elements"] for particle in window.sample_particle_data[sample].to_dicts()]

    sui.on_toggled(window, True)
    assert particles("S") == particles("T") == [{"208Pb": 100.0}]
    assert window.results_canvas.take_changed() is None
    assert not window.results_canvas.is_outdated
    sui.on_toggled(window, False)
    assert particles("S") == particles("T") == [{"208Pb": 100.0}, {"208Pb": 100.0, "63Cu": 100.0}]
    assert window.results_canvas.is_outdated
