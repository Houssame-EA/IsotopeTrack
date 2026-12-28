"""The choice of how peaks become particles: in the window, in projects, with Undo, and its help page."""
from __future__ import annotations

import time

import pytest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app import coincidence, detection
from tools import help_coincidence
from tools.help_coincidence_data import EVENTS

pytestmark = pytest.mark.usefixtures("no_errors")


@pytest.fixture
def window(project_window):
    """Two detected samples; nothing waits."""
    project_window.detect_particles()
    project_window.unsaved_changes = False
    project_window.results_canvas.take_changed()
    return project_window


def particles(window):
    return {sample: table.to_dicts() for sample, table in window.sample_particle_data.items()}


def choose(window, method):
    box = window.detection_panel.coincidence.method
    box.setCurrentIndex(box.findData(method))


def test_a_new_project_uses_the_peak_centres(new_window):
    window = new_window()
    assert (window.coincidence_method, window.overlap_threshold_percentage) == ("centre", 70)
    choice = window.detection_panel.coincidence
    assert choice.learned.isVisibleTo(choice) and not choice.percentage.isVisibleTo(choice)
    choose(window, "overlap")
    assert choice.percentage.value() == 70 and choice.percentage.isVisibleTo(choice)


def test_an_older_project_keeps_its_percentage(window):
    assert (window.coincidence_method, window.overlap_threshold_percentage) == ("overlap", 75)
    assert window.detection_panel.coincidence.percentage.value() == 75


def test_a_typed_percentage_is_used_without_leaving_the_field(window):
    """It was only used after a click somewhere else, such as on a sample."""
    window.show()
    window.results_panel.particles_tab.click()
    choice, table = window.detection_panel.coincidence, window.results_panel.particles_table
    choice.percentage.setFocus()
    choice.percentage.selectAll()
    QTest.keyClicks(choice.percentage.lineEdit(), "100")
    assert window.overlap_threshold_percentage == 75, "it waits until the number is complete"
    until = time.monotonic() + 5
    while window.overlap_threshold_percentage != 100 and time.monotonic() < until:
        QApplication.processEvents()
    assert window.overlap_threshold_percentage == 100
    assert table.rowCount() == len(window.multi_element_particles) > 0


def test_the_peak_centre_method(window):
    before, peaks = particles(window), dict(window.sample_detected_peaks)
    choose(window, coincidence.CENTRE)
    choice = window.detection_panel.coincidence
    assert window.coincidence_method == "centre" and window.coincidence_rules
    assert choice.learned.isVisibleTo(choice) and not choice.percentage.isVisibleTo(choice)
    assert window.unsaved_changes and window.results_canvas.take_changed() is not False
    assert detection.waiting(window) == {}
    assert all(window.sample_detected_peaks[sample] is mine for sample, mine in peaks.items())
    for sample, table in particles(window).items():
        for name in {name for particle in table for name in particle["elements"]}:
            assert (sum(particle["elements"].get(name, 0) for particle in table)
                    == pytest.approx(sum(particle["elements"].get(name, 0)
                                         for particle in before[sample])))
    choose(window, coincidence.OVERLAP)
    assert particles(window) == before


def test_the_percentage_is_used_after_a_moment(window, monkeypatch):
    used = []
    monkeypatch.setattr(detection, "build_particles", lambda window, sample: used.append(sample))
    choice = window.detection_panel.coincidence
    choice.percentage.setValue(40)
    choice.percentage.setValue(30)
    assert used == [] and choice._wait.isActive()
    choice._wait.timeout.emit()
    assert used == list(window.sample_detected_peaks)
    assert window.overlap_threshold_percentage == 30
    choice._use()
    assert len(used) == len(window.sample_detected_peaks)


def test_a_project_keeps_the_method_and_what_was_learned(window, new_window, tmp_path):
    choose(window, coincidence.CENTRE)
    window._project_filepath = str(tmp_path / "saved.itproj")
    assert window.project_manager.save_project(blocking=True)
    other = new_window()
    assert other.project_manager.load_project(window._project_filepath)
    assert other.coincidence_method == "centre"
    assert other.coincidence_rules == window.coincidence_rules
    assert particles(other) == particles(window)
    sample = next(iter(other.sample_detected_peaks))
    detection.build_particles(other, sample)
    assert particles(other) == particles(window)
    assert other.detection_panel.coincidence.method.currentData() == "centre"


def test_the_rule_is_learned_again_when_it_is_missing(window):
    choose(window, coincidence.CENTRE)
    rules, before = window.coincidence_rules, particles(window)
    window.coincidence_rules = {}
    detection.build_particles(window, next(iter(window.sample_detected_peaks)))
    assert window.coincidence_rules == rules and particles(window) == before


def test_undo_brings_the_particles_back(window):
    manager = window._undo_manager
    manager.stop()
    manager._sample_sig = None
    manager._maybe_record()
    before = particles(window)
    choose(window, coincidence.CENTRE)
    window.detection_panel.coincidence.percentage.setValue(5)
    window.detection_panel.coincidence._use()
    manager._maybe_record()
    manager.undo()
    assert window.coincidence_method == "overlap" and window.overlap_threshold_percentage == 75
    assert particles(window) == before
    assert window.detection_panel.coincidence.method.currentData() == "overlap"


def test_all_samples_change_when_the_distance_does(window, monkeypatch):
    choose(window, coincidence.CENTRE)
    samples = list(window.sample_detected_peaks)
    assert detection.build_all(window, samples[:1]) == samples[:1]
    window.coincidence_rules = {"another": None}
    assert detection.build_all(window, samples[:1]) == samples


def test_the_explanation_opens(window):
    window.detection_panel.coincidence.explain.click()
    dialog = window.help_manager.detection_dialog
    QApplication.processEvents()
    page = dialog.findChild(help_coincidence.CoincidenceVisualizer)
    assert page is not None and page.isVisible()
    dialog.close()


@pytest.mark.parametrize("event", EVENTS, ids=lambda event: event["label"])
def test_the_real_events_of_the_page(event):
    """The new method is right for all of them."""
    assert help_coincidence.particles_in(event, coincidence.CENTRE, 70) == event["particles"]


def test_where_overlap_is_wrong():
    wrong = [event["label"] for event in EVENTS if help_coincidence.particles_in(
        event, coincidence.OVERLAP, 70) != event["particles"]]
    assert wrong == ["Au and Ag particles, 1", "Au and Ag particles, 2",
                     "Ag core with Au shell, 2"]


def test_the_page_follows_the_choices(window):
    page = help_coincidence.CoincidenceVisualizer()
    assert page._head.text() == "Two particles"
    page.method.setCurrentIndex(page.method.findData(coincidence.OVERLAP))
    assert page._head.text() == "One particle"
    page.example.setCurrentIndex(3)
    assert page._head.text() == "Two particles"
    page.percentage.setValue(50)
    assert page._head.text() == "One particle"
    page.deleteLater()
