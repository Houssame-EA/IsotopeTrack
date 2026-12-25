"""The results of the open sample: the summary, the peaks of an isotope and the particles."""
from __future__ import annotations

import re

import numpy as np
import pytest
from plotted import legend
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

from app import detection
from app.results import mean_signals, summary_of
from tools.parameters_table import COL_INCLUDE
from ui.panels.summary import NO_SAMPLES, NOT_DETECTED

pytestmark = pytest.mark.usefixtures("no_errors")


@pytest.fixture
def window(project_window):
    """Two detected samples, on the iron of the first one."""
    project_window.detect_particles()
    return project_window


def open_sample(window, number):
    window.on_sample_selected(window.sample_table.item(number, 0))


def open_isotope(window, name):
    window.parameters_table_clicked(window.parameters_table.row_of(name), 0)


def summary(window):
    """What the summary shows: its cells, or its text when it has no table."""
    text = window.summary_panel.label.text()
    return re.findall(r"<td>(.*?)</td>", text) or text


def headers(table):
    return [table.header_text(column) for column in range(table.columnCount())]


def test_the_numbers_are_those_of_the_peaks(window):
    first, iron = window.current_sample, window.open_isotope
    peaks = window.sample_detected_peaks[first]
    counts = [peak["total_counts"] for peak in peaks["56Fe"]]
    found = summary_of(window, first, iron)
    assert found.particles == len(counts) > 10
    assert found.counts == pytest.approx((sum(counts), np.mean(counts), np.median(counts)))
    assert found.mass == (0.0, 0.0, 0.0)
    assert found.share == pytest.approx(100 * len(counts) / sum(map(len, peaks.values())))
    levels = window.element_thresholds[first]["56Fe"]
    assert (found.background, found.threshold) == (levels["background"], levels["threshold"])
    assert found.method == "CPLN table (automatic)"
    assert found.mean_signal == pytest.approx(mean_signals(window)[first]["56Fe"])
    assert summary(window)[:2] == ["56Fe", str(len(counts))]


def test_the_median_of_an_even_number_of_particles(window):
    """The mean of the two in the middle, as in the exported files."""
    first, iron = window.current_sample, window.open_isotope
    window.sample_detected_peaks[first]["56Fe"] = [
        {"total_counts": counts} for counts in (10.0, 20.0, 40.0, 100.0)]
    assert summary_of(window, first, iron).counts == (170.0, 42.5, 30.0)


def test_an_isotope_without_particles_has_zeros(window):
    first, iron = window.current_sample, window.open_isotope
    window.sample_detected_peaks[first]["56Fe"] = []
    found = summary_of(window, first, iron)
    assert (found.particles, found.counts, found.share) == (0, (0.0, 0.0, 0.0), 0.0)
    assert found.mean_signal > 0
    window.summary_panel.refresh()
    assert 'class="no-particles"' in window.summary_panel.label.text()


def test_a_sample_that_is_not_detected_does_not_show_another_one(window):
    """The summary used to keep the numbers of the sample that was open before."""
    first, second = window.samples.names()
    panel = window.results_panel
    before = summary(window)
    detection.clear(window, [second])
    open_sample(window, 1)
    assert summary_of(window, second, window.open_isotope) is None
    assert summary(window) == NOT_DETECTED.format("56Fe")
    assert panel.peaks_tab.text() == "Single Element" and panel.peaks_table.rowCount() == 0
    assert panel.particles_tab.text() == "Multi-Element Particles"
    assert panel.info.text() == f"56Fe  ·  sample {second}"
    open_sample(window, 0)
    assert summary(window) == before and panel.info.text() == f"56Fe  ·  sample {first}"
    window.detect_particles()
    open_sample(window, 1)
    assert summary(window)[0] == "56Fe" and panel.peaks_table.rowCount() > 0


def test_nothing_stays_on_screen_when_the_samples_are_removed(window, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QMessageBox, "information", lambda *a: None)
    panel = window.results_panel
    panel.particles_tab.setChecked(True)
    assert panel.particles_table.rowCount() > 0
    for sample in window.samples.names():
        window.sample_table.remove(sample)
    assert summary(window) == NO_SAMPLES and panel.info.text() == ""
    assert panel.particles_table.rowCount() == 0
    panel.peaks_tab.setChecked(True)
    assert panel.peaks_table.rowCount() == 0


def test_only_the_table_that_is_shown_is_filled(window):
    first, panel = window.current_sample, window.results_panel
    peaks, particles = window.sample_detected_peaks[first]["56Fe"], window.sample_particle_data[first]
    assert panel.peaks_table.rowCount() == len(peaks) and panel.particles_table.rowCount() == 0
    assert panel.peaks_table.cell_value(0, 2) == peaks[0]["total_counts"]
    panel.particles_tab.setChecked(True)
    assert not panel.particles_table.isHidden() and panel.peaks_table.isHidden()
    assert panel.particles_table.rowCount() == len(particles)
    assert headers(panel.particles_table)[3:] == ["48Ti", "56Fe", "197Au"]
    open_sample(window, 1)
    second = window.current_sample
    assert panel.particles_table.rowCount() == len(window.sample_particle_data[second])
    panel.peaks_tab.setChecked(True)
    assert panel.peaks_table.rowCount() == len(window.sample_detected_peaks[second]["56Fe"])


def test_a_row_stays_chosen_as_long_as_the_rows_are_the_same(window):
    """The same number of a row is another peak in another isotope or sample."""
    panel = window.results_panel
    panel.peaks_table.selectRow(4)
    window.show_open_sample()
    panel.particles_tab.setChecked(True)
    panel.particles_table.selectRow(3)
    panel.peaks_tab.setChecked(True)
    assert (panel.peaks_table.selected_row(), panel.particles_table.selected_row()) == (4, 3)
    open_isotope(window, "197Au")
    assert panel.peaks_table.rowCount() > 4 and panel.peaks_table.selected_row() is None
    panel.particles_tab.setChecked(True)
    assert panel.particles_table.selected_row() == 3
    open_sample(window, 1)
    assert panel.particles_table.rowCount() > 3 and panel.particles_table.selected_row() is None


def test_another_isotope_leaves_the_chosen_particle_alone(window):
    panel = window.results_panel
    panel.particles_tab.setChecked(True)
    panel.particles_table.selectRow(3)
    open_isotope(window, "197Au")
    assert panel.particles_table.selected_row() == 3
    assert summary(window)[0] == "197Au" and "197Au" in panel.info.text()


def test_the_plot_goes_back_to_the_isotope_with_its_tab(window):
    panel = window.results_panel
    panel.particles_tab.setChecked(True)
    panel.particles_table.selectRow(0)
    assert window.plot_widget.shows_particle
    panel.peaks_tab.setChecked(True)
    assert not window.plot_widget.shows_particle
    assert "Detection Threshold" in legend(window.plot_widget)


def test_an_isotope_that_is_left_out_has_no_column(window):
    first, panel = window.current_sample, window.results_panel
    panel.particles_tab.setChecked(True)
    model = window.parameters_table.model()
    model.setData(model.index(window.parameters_table.row_of("56Fe"), COL_INCLUDE),
                  Qt.CheckState.Unchecked, Qt.ItemDataRole.CheckStateRole)
    window.detect_particles()
    assert [isotope.name for isotope in detection.included(window, first)] == ["48Ti", "197Au"]
    assert headers(panel.particles_table)[3:] == ["48Ti", "197Au"]
    open_sample(window, 1)
    assert headers(panel.particles_table)[3:] == ["48Ti", "56Fe", "197Au"]


def test_the_open_sample_is_not_a_copy(window):
    for number in (1, 0):
        open_sample(window, number)
        sample = window.current_sample
        assert window.data is window.data_by_sample[sample]
        assert window.time_array is window.time_array_by_sample[sample]
        assert window.detected_peaks is window.sample_detected_peaks[sample]
        assert window.multi_element_particles is window.sample_particle_data[sample]
    window.current_sample = None
    assert (window.data, window.time_array, window.detected_peaks) == ({}, None, {})


def test_mean_signals_of_every_sample(window):
    first, second = window.samples.names()
    gold = window.find_closest_isotope(196.9666, window.data_by_sample[second])
    del window.data_by_sample[second][gold]
    means = mean_signals(window)
    assert list(means) == [first, second]
    assert set(means[first]) == {"48Ti", "56Fe", "197Au"} and set(means[second]) == {"48Ti", "56Fe"}
    window._exclusion_regions_by_sample[first] = [
        {"bounds": (-1.0, 1e6), "scope": "element", "element_key": "56Fe"}]
    assert "56Fe" not in mean_signals(window)[first]
