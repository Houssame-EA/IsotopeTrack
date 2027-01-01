"""The linear-range filter: windows in core, limits, settings and actions in app."""
from types import SimpleNamespace

import numpy as np
import pytest

from core.checks.linear_range import counted
from core.detection.saturation import (
    above_limit,
    find_saturation_windows,
    merge_time_windows,
    particle_apex_time,
    split_by_windows,
)
from ui.dialogs.saturation import status_text

CU63, CU65 = 62.9296, 64.9278


def saturating_pair(end=900.0, particles=2500, largest=4000.0, seed=3, ratio=0.446):
    """Whole-run signals of 63Cu, which the detector counts up to *end*, and of 65Cu.

    Args:
        end (float): The most counts of a point of 63Cu.
        particles (int): How many particles, twenty points apart.
        largest (float): Highest real point, in counts.
        seed (int): Start of the random numbers.
        ratio (float): Natural ratio of the second isotope over the first,
            for another element than copper.

    Returns:
        tuple[np.ndarray, np.ndarray, np.ndarray]: Both signals, and the first
        point of each particle.
    """
    rng = np.random.default_rng(seed)
    starts = 5 + 20 * np.arange(particles)
    heights = np.exp(rng.uniform(np.log(30.0), np.log(largest), size=particles))
    real = np.zeros(20 * particles + 10)
    for step, part in enumerate((0.4, 1.0, 0.4)):
        real[starts + step] = heights * part
    return (rng.poisson(2.0 + counted(real, end)).astype(float),
            rng.poisson(1.0 + counted(ratio * real, end)).astype(float), starts)


def peaks_of(signal, starts):
    """Detected particles of three points each."""
    return [{"left_idx": int(start), "right_idx": int(start) + 2, "peak_time": None,
             "max_height": float(signal[start:start + 3].max()), "total_counts": float(signal[start:start + 3].sum())}
            for start in starts]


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
    assert windows == [(9.5, 12.5), (59.5, 61.5)]
    assert above_limit(big, 2100.0) and not above_limit(big, None) and not above_limit(None, 1.0)


def test_a_particle_of_one_point_takes_the_time_of_this_point():
    """With points of 2 ms most of the removed particles took no time, and the concentrations were too low."""
    t = np.arange(1000) * 0.002
    one = {"left_idx": 10, "right_idx": 10, "max_height": 2500.0}
    windows = find_saturation_windows({"28Si": [one]}, t, {"28Si": 2000.0})
    assert sum(end - start for start, end in windows) == pytest.approx(0.002)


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
    window.saturation_limit_overrides = {"208Pb": 1500.0}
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


@pytest.fixture
def copper(window):
    """A sample whose 63Cu is selected and whose 65Cu is only kept from the import."""
    own, rarer, starts = saturating_pair()
    window.selected_isotopes = {"Cu": [CU63]}
    window.data_by_sample["S"] = {"63Cu": own}
    window.session_reserve["S"] = {"65Cu": rarer}
    window.time_array_by_sample["S"] = np.arange(len(own)) * 2.044e-4
    window.sample_detected_peaks["S"] = {"63Cu": peaks_of(own, starts)}
    window.current_sample = "S"
    return window


def test_each_sample_shows_its_own_limit(copper):
    from app.saturation import SOURCE_MEASURED, SOURCE_NONE
    linear = copper.saturation_filter
    assert linear.limit_info("S")["63Cu"] == {"limit": None, "source": SOURCE_NONE}, "not looked for yet"
    own, rarer, starts = saturating_pair(end=1500.0, seed=4)
    copper.data_by_sample["T"], copper.session_reserve["T"] = {"63Cu": own}, {"65Cu": rarer}
    copper.sample_detected_peaks["T"] = {"63Cu": peaks_of(own, starts)}
    alive = []
    linear.measured.look(["S", "T"], alive=lambda: alive.append(1))
    first, second = (linear.limit_info(sample)["63Cu"] for sample in "ST")
    assert first["source"] == second["source"] == SOURCE_MEASURED and alive
    assert first["limit"] == pytest.approx(0.597 * 900, rel=0.06)
    assert second["limit"] == pytest.approx(0.597 * 1500, rel=0.06)
    assert linear.measured.known("S", "Cu").limit_at(CU65) > first["limit"]


def test_the_filter_looks_for_the_limits_by_itself(copper):
    linear = copper.saturation_filter
    before = copper.sample_detected_peaks["S"]["63Cu"]
    linear.enabled = linear.remove = True
    taken = linear.apply()
    limit = linear.limits("S")["63Cu"]
    assert taken == sum(peak["max_height"] > limit for peak in before) > 100
    assert linear.events_above("S") == taken
    assert linear.restore() == taken and len(copper.sample_detected_peaks["S"]["63Cu"]) == len(before)


def test_a_typed_limit_comes_first_and_the_one_of_the_sample_before_all(copper):
    from app.saturation import SOURCE_MEASURED, SOURCE_TYPED
    linear = copper.saturation_filter
    linear.measured.look(["S"])
    copper.saturation_limit_overrides = {"63Cu": 1000.0}
    assert linear.limit_info("S")["63Cu"] == {"limit": 1000.0, "source": SOURCE_TYPED}
    linear.set_limit("S", "63Cu", 700)
    assert linear.limits("S") == {"63Cu": 700.0} and linear.limits("T", ["63Cu"]) == {"63Cu": 1000.0}
    linear.set_limit("S", "63Cu", None)
    assert linear.sample_overrides == {} and linear.limits("S") == {"63Cu": 1000.0}
    copper.saturation_limit_overrides = {}
    assert linear.limit_info("S")["63Cu"]["source"] == SOURCE_MEASURED


def test_a_limit_is_looked_for_again_only_when_the_signals_change(copper, monkeypatch):
    from app import linear_limits
    measured, calls, real = copper.saturation_filter.measured, [], linear_limits.find_linear_range
    monkeypatch.setattr(linear_limits, "find_linear_range", lambda *a: calls.append(1) or real(*a))
    measured.look(["S"])
    measured.look(["S"])
    assert len(calls) == 1
    copper.data_by_sample["S"]["63Cu"] = copper.data_by_sample["S"]["63Cu"] + 1
    measured.look(["S"])
    assert len(calls) == 2
    del copper.data_by_sample["S"]
    list(measured.search())
    assert measured.known("S", "Cu") is None, "forgotten with its sample"


def test_why_there_is_no_limit(copper):
    linear = copper.saturation_filter
    peaks = copper.sample_detected_peaks["S"]["63Cu"]
    copper.sample_detected_peaks["S"] = {"63Cu": peaks, "197Au": list(peaks), "107Ag": list(peaks), "48Ti": []}
    assert linear.measured.elements("S") == ["Cu", "Au", "Ag"], "no large particles of Ti"
    linear.measured.look(["S"])
    assert linear.limits("S")["197Au"] is None
    why = linear.measured.why_not
    assert "only one isotope" in why("S", "Au") and "too much alike" in why("S", "Ag")
    copper.session_reserve["S"] = {}
    assert "No rarer isotope" in why("S", "Cu")


def test_an_element_without_large_particles_is_not_looked_for(copper):
    small = [{**peak, "max_height": 40.0} for peak in copper.sample_detected_peaks["S"]["63Cu"]]
    copper.sample_detected_peaks["S"]["63Cu"] = small
    copper.saturation_filter.measured.look(["S"])
    assert copper.saturation_filter.measured._known == {}


def test_filter_and_restore_round_trip_on_the_window(window):
    normal, big, cu = _load(window)
    window.saturation_filter_enabled = window.saturation_remove = True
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
    window.saturation_filter_enabled = window.saturation_remove = True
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
    window.saturation_remove = True
    window.coincidence_method = "overlap"
    peaks = {name: [{**peak, "total_counts": 100.0} for peak in mine]
             for name, mine in window.sample_detected_peaks["S"].items()}
    for sample in ("S", "T"):
        window.time_array_by_sample[sample] = window.time_array_by_sample["S"]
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


def test_the_status_counts_every_sample_and_its_time():
    """It said how many particles of all samples were removed, but only the time of the open one, such as 0.0 ms."""
    particle = {"left_idx": 1, "right_idx": 1, "max_height": 9.0}
    main = SimpleNamespace(
        saturation_filter=SimpleNamespace(remove=True), current_sample="blank",
        saturation_filtered_peaks={"A": {"28Si": [particle, particle], "24Mg": [particle]}, "B": {"28Si": [particle]}},
        saturation_excluded_time_s={"A": 1.5, "B": 0.25})
    text = status_text(main, 0)
    assert "4 particle event(s) removed in 2 samples" in text and "1.75 s" in text
