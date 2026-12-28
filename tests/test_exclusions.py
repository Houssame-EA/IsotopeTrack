"""The time ranges that the user leaves out of a sample."""
from __future__ import annotations

import numpy as np
import pytest

from core.detection.exclusions import (
    after_editing,
    excluded_time,
    kept_points,
    peaks_outside,
    regions_of,
    without_regions,
)

TIME = np.arange(10.0)
SAMPLE = {"bounds": (1.0, 2.0), "scope": "sample", "element_key": None}
IRON = {"bounds": (4.0, 5.0), "scope": "element", "element_key": "56Fe"}
GOLD = {"bounds": (7.0, 8.0), "scope": "element", "element_key": "197Au"}


def test_a_region_counts_for_the_sample_or_for_its_isotope():
    assert regions_of([SAMPLE, IRON, GOLD], "56Fe") == [SAMPLE, IRON]
    assert regions_of([SAMPLE, IRON, GOLD], None) == [SAMPLE]
    assert regions_of(None, "56Fe") == []


def test_editing_one_isotope_leaves_the_regions_of_the_others():
    """The plot shows the regions of iron only."""
    now = after_editing([SAMPLE, IRON, GOLD], [(1.0, 2.0, "sample"), (3.0, 3.5, "element")], "56Fe")
    assert sorted(now, key=str) == sorted(
        [GOLD, SAMPLE, {"bounds": (3.0, 3.5), "scope": "element", "element_key": "56Fe"}], key=str)
    assert after_editing([SAMPLE, IRON, GOLD], [], "56Fe") == [GOLD]


def test_the_region_of_an_isotope_can_be_given_to_the_sample():
    assert after_editing([GOLD], [(7.0, 8.0, "sample")], "197Au") == [{**SAMPLE, "bounds": (7.0, 8.0)}]


def test_points_inside_get_the_median_of_the_others():
    signal = np.array([1, 90, 90, 1, 2, 2, 3, 3, 3, 3], dtype=np.float32)
    changed = without_regions(signal, TIME, [SAMPLE])
    assert changed.tolist() == [1, 2.5, 2.5, 1, 2, 2, 3, 3, 3, 3]
    assert signal[1] == 90
    assert kept_points(TIME, [SAMPLE, GOLD]).tolist() == [
        True, False, False, True, True, True, True, False, False, True]


@pytest.mark.parametrize("time, regions", [
    (TIME, []), (TIME, [{**SAMPLE, "bounds": (20.0, 30.0)}]), (None, [SAMPLE]), (TIME[:5], [SAMPLE])])
def test_a_signal_without_excluded_points_is_the_same_object(time, regions):
    signal = np.arange(10.0)
    assert without_regions(signal, time, regions) is signal


def test_a_signal_that_is_left_out_completely_is_zero():
    assert not without_regions(np.ones(10), TIME, [{**SAMPLE, "bounds": (0.0, 9.0)}]).any()


def test_a_peak_belongs_to_a_region_by_its_middle():
    peaks = [{"left_idx": 0, "right_idx": 1}, {"left_idx": 0, "right_idx": 2}, {"left_idx": 2, "right_idx": 3}]
    assert peaks_outside(peaks, TIME, [SAMPLE]) == [peaks[0], peaks[2]]
    assert peaks_outside(peaks, TIME, []) is peaks
    assert peaks_outside([], TIME, [SAMPLE]) == []


def test_time_in_several_regions_is_taken_once():
    regions = [{"bounds": bounds} for bounds in ((3.0, 5.0), (1.0, 2.0), (4.0, 6.0), (5.5, 5.8), (9.0, 40.0), (50, 60))]
    assert excluded_time(regions, 0.0, 10.0) == 1.0 + 3.0 + 1.0
    assert excluded_time([{"bounds": (-3.0, 1.0)}, {"bounds": (0.5, 0.2)}], 0.0, 10.0) == 1.0
    assert excluded_time([], 0.0, 10.0) == 0.0


def test_the_files_have_the_concentration_of_the_window(project_window, tmp_path):
    """The time left out for iron is taken from the volume of iron only."""
    from save_export.export_utils import (
        export_sample_file_with_mass_fractions,
        export_summary_file_with_mass_fractions,
    )
    from utils.unit import ExportUnits
    window, sample = project_window, project_window.current_sample
    window.average_transport_rate = 0.02
    window._exclusion_regions_by_sample[sample] = [{**IRON, "bounds": (0.5, 1.5)}]
    window.detect_particles()
    expected = {
        isotope.name: f"{window.particles_per_ml(sample, len(peaks), isotope.name, apply_dilution=False):.2f}"
        for isotope in window.isotopes
        for peaks in [window.sample_detected_peaks[sample][isotope.name]]}
    assert window.effective_volume_ml(sample, "56Fe") < 0.6 * window.effective_volume_ml(sample, "197Au")

    file, summary = tmp_path / "sample.csv", tmp_path / "summary.csv"
    export_sample_file_with_mass_fractions(
        window, sample, str(file), window.isotopes, window.element_thresholds[sample],
        dilution_factor=1.0, data_type="element", units=ExportUnits())
    lines = file.read_text(encoding="utf-8").splitlines()
    begin = lines.index("Particle Statistics:") + 2
    rows = [line.split(",") for line in lines[begin:begin + len(expected)]]
    assert {row[0]: row[2] for row in rows} == expected

    with open(summary, "w", encoding="utf-8", newline="") as opened:
        export_summary_file_with_mass_fractions(
            window, opened, [sample], window.isotopes, {}, "element", units=ExportUnits())
    lines = summary.read_text(encoding="utf-8").splitlines()
    title = next(n for n, line in enumerate(lines) if line.startswith("Particles per mL (Original)"))
    row = next(line for line in lines[title:] if line.startswith(sample)).split(",")
    assert row[1:len(expected) + 1] == [expected[isotope.name] for isotope in window.isotopes]
