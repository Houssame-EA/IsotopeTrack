"""Which isotopes wait for a detection."""
import hashlib


def test_nothing_waits_after_a_detection(project_window):
    """Also in a sample that was never detected, such as one of a CSV file."""
    window = project_window
    first, second = window.samples.names()
    window.detect_particles()
    window.needs_initial_detection.add(second)
    window.sample_detected_peaks[second] = {}
    assert window.pending_detection() == {second: len(window.isotopes)}
    window.detect_particles()
    assert window.pending_detection() == {}
    assert set(window.sample_detected_peaks[second]) == {"48Ti", "56Fe", "197Au"}
    window.detect_particles()
    assert "No changes detected" in window.status_label.text()


def test_only_what_changed_waits(project_window):
    """A new setting of one isotope, or an excluded time range of it."""
    window = project_window
    first, second = window.samples.names()
    window.detect_particles()
    window.sample_parameters[first]["56Fe"]["min_continuous"] += 1
    region = {"bounds": (0.5, 0.75), "scope": "element", "element_key": "197Au"}
    window._exclusion_regions_by_sample[second] = [
        *window._exclusion_regions_by_sample.get(second, []), region]
    assert window.pending_detection() == {first: 1, second: 1}
    changed = window.peak_detector.changed_isotopes(window, second)
    assert [isotope.name for isotope in changed] == ["197Au"]
    assert window.pending_detection() == {first: 1}


def test_a_project_of_an_older_version_does_not_wait(project_window):
    """Its hashes were made with the old name of the isotope of an excluded time range."""
    window = project_window
    sample = window.current_sample
    window._exclusion_regions_by_sample[sample] = [
        {"bounds": (1.0, 2.0), "scope": "sample", "element_key": None},
        {"bounds": (0.5, 0.75), "scope": "element", "element_key": "56Fe"},
        {"bounds": (3.0, 4.0), "scope": "element", "element_key": "197Au"}]
    settings = sorted(window.sample_parameters[sample]["56Fe"].items())
    text = f"{settings}[('element', 'Fe-55.9349', (0.5, 0.75)), ('sample', None, (1.0, 2.0))]"
    assert window.get_parameter_hash(sample, "56Fe") == hashlib.md5(text.encode()).hexdigest()
