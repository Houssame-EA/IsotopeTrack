"""Opening the results: when it is possible, and what the canvas reads again."""
from __future__ import annotations

import pytest
from PySide6.QtWidgets import QMessageBox

from ui.dialogs import saturation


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


def test_the_canvas_only_reads_what_changed(window):
    first, second = window.samples.names()
    window.show_results()
    canvas = window.canvas_results_dialog
    window.show_results()
    assert window.canvas_results_dialog is canvas and canvas.asked == []
    window.results_canvas.mark([first])
    window.results_canvas.mark([second])
    window.show_results()
    window.results_canvas.mark([second])
    window.results_canvas.mark()
    window.show_results()
    window.show_results()
    assert canvas.asked == [{first, second}, None]
    saturation.on_toggled(window, not window.saturation_filter.enabled)
    window.show_results()
    assert canvas.asked[2:] == [None]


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
