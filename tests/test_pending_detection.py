"""Which isotopes wait for a detection."""
from __future__ import annotations

from app import detection


def waiting(window):
    """Names of the isotopes that wait, by sample."""
    return {sample: [isotope.name for isotope in isotopes]
            for sample, isotopes in detection.waiting(window).items()}


def test_nothing_waits_after_a_detection(project_window):
    """Also in a sample that was never detected, such as one of a CSV file."""
    window = project_window
    first, second = window.samples.names()
    window.detect_particles()
    window.needs_initial_detection.add(second)
    window.sample_detected_peaks[second] = {}
    assert waiting(window) == {second: [isotope.name for isotope in window.isotopes]}
    window.detect_particles()
    assert waiting(window) == {}
    assert set(window.sample_detected_peaks[second]) == {"48Ti", "56Fe", "197Au"}
    window.detect_particles()
    assert "No changes detected" in window.status_label.text()


def test_only_what_changed_waits(project_window):
    """A new setting of one isotope, or an excluded time range of it."""
    window = project_window
    first, second = window.samples.names()
    window.detect_particles()
    settings = window.sample_parameters[first]["56Fe"]
    points = settings["min_continuous"]
    detection.change_settings(window, first, "56Fe", {"min_continuous": points + 1})
    window._exclusion_regions_by_sample[second] = [
        *window._exclusion_regions_by_sample.get(second, []),
        {"bounds": (0.5, 0.75), "scope": "element", "element_key": "197Au"}]
    assert waiting(window) == {first: ["56Fe"], second: ["197Au"]}
    detection.change_settings(window, first, "56Fe", {"min_continuous": points})
    assert waiting(window) == {second: ["197Au"]}


def test_opening_the_samples_changes_nothing(project_window):
    """The settings stay as they were detected, so Detect Peaks does not blink."""
    window = project_window
    window.detect_particles()
    before = repr(dict(window.sample_parameters))
    for row in (1, 0, 1):
        window.on_sample_selected(window.sample_table.item(row, 0))
        assert detection.waiting(window) == {}
    assert repr(dict(window.sample_parameters)) == before


def test_a_high_background_does_not_make_an_isotope_wait(project_window):
    """The alpha that the automatic method takes for it is chosen before it is remembered."""
    window = project_window
    second = window.samples.names()[1]
    iron = window.isotope_named("56Fe")
    channel = window.find_closest_isotope(iron.mass, window.data_by_sample[second])
    window.data_by_sample[second][channel] = window.data_by_sample[second][channel] + 100
    detection.mark(window, second, ["56Fe"])
    window.detect_particles()
    assert window.sample_parameters[second]["56Fe"]["alpha"] == 1e-7
    assert detection.waiting(window) == {}


def test_what_an_older_version_only_wrote_in_another_way_does_not_wait(project_window):
    """Up to 1.15, opening a sample changed the text of its settings, not what they say."""
    window = project_window
    first, second = window.samples.names()
    window.detect_particles()
    settings = window.sample_parameters[first]["56Fe"]
    points = settings["min_continuous"]
    settings["min_continuous"] = int(points) if isinstance(points, float) else float(points)
    settings["_sigma_from_sia"] = False
    window.sample_parameters[second]["48Ti"]["min_continuous"] = 4
    assert waiting(window) == {first: ["56Fe"], second: ["48Ti"]}
    detection.update_opened_project(window)
    assert waiting(window) == {second: ["48Ti"]}


def test_an_isotope_that_is_selected_again_waits(project_window):
    """Its earlier detection is forgotten, its settings are not."""
    window = project_window
    window.detect_particles()
    sample = window.samples.names()[1]
    detection.change_settings(window, sample, "56Fe", {"min_continuous": 2})
    chosen = {element: list(masses) for element, masses in window.selected_isotopes.items()}
    window.handle_isotopes_selected({element: masses for element, masses in chosen.items() if element != "Fe"})
    assert all("56Fe" not in peaks for peaks in window.sample_detected_peaks.values())
    window.handle_isotopes_selected(chosen)
    assert waiting(window) == {name: ["56Fe"] for name in window.samples.names()}
    assert window.sample_parameters[sample]["56Fe"]["min_continuous"] == 2
