"""Opening the results: when it is possible, and what the canvas reads again."""
from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from app.results import mean_signals
from ui.busy_lock import busy
from ui.dialogs import saturation
from utils.signal_stats import mean_signal


@pytest.fixture
def window(project_window, monkeypatch):
    """Two detected samples, with a canvas that only notes what it has to read again."""
    class Canvas:
        """Only what the main window calls."""

        def __init__(self, _window):
            self.asked = []
            self.closed = False

        def refresh_data(self, samples):
            """Note the samples."""
            self.asked.append(samples)

        def batched_windows(self):
            """No Batch Windows node."""
            return []

        def showMaximized(self):
            """Nothing to show."""

        raise_ = activateWindow = showMaximized

        def close(self):
            """Note it."""
            self.closed = True

    monkeypatch.setattr("ui.results_canvas.CanvasResultsDialog", Canvas)
    monkeypatch.setattr("ui.results_canvas.maybe_prompt_dilution", lambda window: None)
    window = project_window
    window.detect_particles()
    window.results_canvas.take_changed()
    return window


def test_the_canvas_follows_by_itself_and_only_reads_what_changed(window):
    """A click on Results was needed after every change."""
    first, second = window.samples.names()
    window.show_results()
    canvas = window.canvas_results_dialog
    window.show_results()
    assert window.canvas_results_dialog is canvas and canvas.asked == []
    window.results_canvas.mark([first])
    window.results_canvas.mark([second])
    QApplication.processEvents()
    window.results_canvas.mark([second])
    window.results_canvas.mark()
    QApplication.processEvents()
    window.show_results()
    assert canvas.asked == [{first, second}, None]
    saturation.on_toggled(window, not window.saturation_filter.enabled)
    QApplication.processEvents()
    assert canvas.asked[2:] == [None]


def test_the_canvas_of_a_project_reads_the_amounts(window):
    """A project keeps no masses; the canvas that it brings along showed no mass until something else changed."""
    first, second = window.samples.names()
    window.show_results()
    canvas = window.canvas_results_dialog
    table = window.sample_particle_data[second]
    window.calibration.results["Ionic Calibration"] = {"56Fe": {"simple": {"slope": 4000.0}}}
    window.calibration.transport_rate = 1e-3
    window.show_results()
    changed = window.sample_particle_data[second] is not table
    assert changed and canvas.asked == [{first, second}]


def test_detect_peaks_updates_the_results(window):
    first, second = window.samples.names()
    window.show_results()
    canvas = window.canvas_results_dialog
    window.detection_panel.detect_again(second)
    assert canvas.asked == [{second}] and not window.results_canvas.is_outdated
    window.detection_panel.coincidence.percentage.setValue(10)
    window.detection_panel.coincidence._use()
    assert canvas.asked[1:] == [None]
    QApplication.processEvents()
    assert len(canvas.asked) == 2


def test_it_waits_while_the_app_works(window):
    window.show_results()
    canvas = window.canvas_results_dialog
    with busy(window, "Something long"):
        window.results_canvas.mark()
        QApplication.processEvents()
        assert canvas.asked == []
    QApplication.processEvents()
    assert canvas.asked == [None]


def test_a_mean_signal_is_only_worked_out_for_new_signals(window, monkeypatch):
    first, second = window.samples.names()
    read = []
    monkeypatch.setattr("app.results.mean_signal", lambda window, sample, name, *a, **k: read.append(
        (sample, name)) or mean_signal(window, sample, name, *a, **k))
    window.show_results()
    before = {sample: dict(means) for sample, means in window.sample_mean_signal.items()}
    read.clear()
    window.show_results()
    assert not read and window.sample_mean_signal == before == mean_signals(window)
    read.clear()
    window.data_by_sample[first]["56Fe"] = window.data_by_sample[first]["56Fe"] * 2
    window._exclusion_regions_by_sample[second] = [
        *window._exclusion_regions_by_sample[second],
        {"bounds": (0.0, 0.1), "scope": "element", "element_key": "197Au"}]
    window.show_results()
    assert set(read) == {(first, "56Fe"), (second, "197Au")}
    assert window.sample_mean_signal == mean_signals(window) != before


def test_the_click_shows_how_far_it_is(window, monkeypatch):
    monkeypatch.setattr("ui.results_canvas.EVERY_MS", 0)
    seen = []
    monkeypatch.setattr(window, "set_progress", lambda value=None, visible=None: seen.append((value, visible)))
    window.show_results()
    assert seen[0] == (0, True) and seen[-1] == (None, False)
    percents = [value for value, _ in seen if value is not None]
    assert percents == sorted(percents) and len(set(percents)) > 2


def test_a_new_canvas_has_nothing_to_read_again(window):
    window.results_canvas.mark()
    window.show_results()
    assert not window.results_canvas.is_outdated and window.canvas_results_dialog.asked == []


def test_results_open_while_a_sample_without_particles_is_open(window):
    """With a blank open it said that nothing was detected, although the other samples were."""
    first, second = window.samples.names()
    window.sample_particle_data[first] = window.sample_particle_data[first].take([])
    window.sample_table.open(first)
    assert not window.multi_element_particles and window.sample_particle_data[second]
    window.show_results()
    assert window.canvas_results_dialog is not None


def test_no_results_to_open(window, monkeypatch):
    shown = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: shown.append(a[1]))
    for name in window.samples.names():
        window.sample_particle_data[name] = []
    window.show_results()
    assert shown == ["No Data"] and window.canvas_results_dialog is None


def test_the_canvas_closes_with_its_window(window):
    window.show_results()
    canvas = window.canvas_results_dialog
    window.unsaved_changes = False
    window.close()
    assert canvas.closed and window.canvas_results_dialog is None
