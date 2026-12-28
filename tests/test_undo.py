"""Undo and Redo of the main window: what is a step, what comes back, and what is told to the rest of the app."""
from __future__ import annotations

import numpy as np
import pytest
from PySide6.QtTest import QTest

from app import detection

pytestmark = pytest.mark.usefixtures("no_errors")


@pytest.fixture
def window(project_window, monkeypatch):
    """Two detected samples on their first state, with the texts of the messages in ``window.told``."""
    project_window.detect_particles()
    project_window.told = []
    monkeypatch.setattr(project_window, "notify", lambda text, *_: project_window.told.append(text))
    project_window._undo_manager.look_now()
    return project_window


def threshold(window, sample, isotope="56Fe"):
    return window.element_thresholds[sample][isotope]["threshold"]


def waiting(window):
    return {sample: [isotope.name for isotope in found] for sample, found in detection.waiting(window).items()}


def test_the_threshold_stays_with_its_peaks(window):
    """An undo after a detection showed the old threshold with the new peaks."""
    sample, undo = window.current_sample, window._undo_manager
    before = threshold(window, sample), len(window.sample_detected_peaks[sample]["56Fe"])
    high = 0.5 * max(peak["max_height"] for peak in window.sample_detected_peaks[sample]["56Fe"])
    detection.change_settings(window, sample, "56Fe", {"method": "Manual", "manual_threshold": high})
    window.detect_particles()
    after = threshold(window, sample), len(window.sample_detected_peaks[sample]["56Fe"])
    assert after != before
    undo.undo()
    assert window.told == ["Undone: detection settings of ⁵⁶Fe"]
    assert window.sample_parameters[sample]["56Fe"]["method"] == "Automatic"
    assert (threshold(window, sample), len(window.sample_detected_peaks[sample]["56Fe"])) == after
    assert waiting(window) == {sample: ["56Fe"]}
    window.detect_particles()
    assert (threshold(window, sample), len(window.sample_detected_peaks[sample]["56Fe"])) == before
    assert undo.can_redo() and not undo.can_undo()
    undo.redo()
    assert window.told[-1] == "Done again: detection settings of ⁵⁶Fe" and waiting(window) == {sample: ["56Fe"]}


def test_what_the_app_does_by_itself_is_no_step(window):
    """A new alpha of the automatic method, the settings of a sample that is opened, and a detection."""
    first, second = window.samples.names()[:2]
    window.sample_parameters[first]["56Fe"]["alpha"] = 1e-4
    window.sample_table.open(second)
    detection.mark(window, first, ["56Fe"])
    window.detect_particles()
    window._undo_manager.look_now()
    assert not window._undo_manager.can_undo()
    window._undo_manager.undo()
    assert window.told == ["Nothing to undo"]


def test_a_time_that_is_left_out(window):
    plot, sample = window.plot_widget, window.current_sample
    before = list(window._exclusion_regions_by_sample[sample])
    end, shown = float(window.time_array[-1]), len(plot.get_exclusion_regions())
    plot.add_exclusion_region(0.2 * end, 0.4 * end)
    assert len(window._exclusion_regions_by_sample[sample]) == len(before) + 1 and waiting(window)
    window._undo_manager.undo()
    assert window.told == ["Undone: left-out time"]
    assert window._exclusion_regions_by_sample[sample] == before and len(plot.get_exclusion_regions()) == shown
    assert waiting(window) == {}
    window._undo_manager.redo()
    assert len(plot.get_exclusion_regions()) == shown + 1 and waiting(window) == {sample: ["56Fe"]}


def test_the_canvas_learns_about_other_amounts(window):
    """The figures went on with the dilution that was undone."""
    sample = window.current_sample
    before = window.get_sample_dilution(sample)
    window.set_sample_dilution(sample, 50.0)
    window._undo_manager.look_now()
    window.results_canvas.take_changed()
    assert not window.results_canvas.is_outdated
    window._undo_manager.undo()
    assert window.get_sample_dilution(sample) == before and window.results_canvas.is_outdated
    assert window.told == ["Undone: dilution"]


def test_undo_can_be_used_right_after_a_change(window):
    """It was grey until the app looked, up to 1.2 seconds later."""
    action = window.menus.commands["Undo"]
    detection.change_settings(window, window.current_sample, "56Fe", {"min_continuous": 3})
    assert not action.isEnabled()
    QTest.qWait(400)
    assert action.isEnabled()
    action.trigger()
    detection.change_settings(window, window.current_sample, "56Fe", {"min_continuous": 5})
    window.menus._look_for_a_step()
    assert action.isEnabled()


def test_isotopes_that_come_back_wait_for_a_detection(window):
    sample = window.current_sample
    signal = np.array(window.data_by_sample[sample]["56Fe"])
    window.handle_isotopes_selected({element: masses for element, masses in window.selected_isotopes.items()
                                     if element != "Fe"})
    window._undo_manager.undo()
    assert window.told == ["Undone: isotopes"] and np.array_equal(window.data_by_sample[sample]["56Fe"], signal)
    assert "56Fe" in waiting(window)[sample] and "56Fe" not in window.element_thresholds[sample]
