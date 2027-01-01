"""The pages about the warnings say what the checks of the app find."""

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from tools import help_dialogs, help_warnings
from tools.theme import theme


@pytest.fixture
def page():
    """Make a page, and take it away after the test."""
    QApplication.instance() or QApplication([])
    pages = []

    def make(cls):
        pages.append(cls())
        return pages[-1]

    yield make
    for one in pages:
        one.deleteLater()


def said(page):
    """The head of the result, and whether each line is good, with its text."""
    return page._head.text(), [(mark.text() == "✓", text.text()) for mark, text in page._lines]


def test_a_drift_is_found_and_the_window_helps(page):
    """The counts of the particles are right at the start and at the end with the moving window."""
    drift = page(help_warnings.DriftVisualizer)
    head, before = said(drift)
    assert head.startswith("Signal drift: +") and "during the run" in head and not before[1][0]
    drift.moving.setChecked(True)
    head, after = said(drift)
    assert head.startswith("Signal drift: +") and after[1][0]


@pytest.mark.parametrize("change, sign", [(100, "+"), (-50, "−")])
@pytest.mark.parametrize("kind, when", [("SPIKES", "at 18 s for 3."), ("SPIKE", "at 20 s for 0.")])
def test_a_spike_is_found_where_it_is(page, change, sign, kind, when):
    """Its start, its length and its direction. The window takes the wrong peaks away."""
    drift = page(help_warnings.DriftVisualizer)
    drift.kind.setCurrentText(getattr(drift, kind))
    drift.change.setValue(change)
    head, before = said(drift)
    assert head.startswith(f"Spiked signal: {sign}") and when in head
    assert before[1][0] == (change < 0)
    drift.moving.setChecked(True)
    assert all(good for good, _ in said(drift)[1])


def test_a_steady_run_has_no_drift(page):
    """And the same particles are found as always."""
    drift = page(help_warnings.DriftVisualizer)
    drift.kind.setCurrentText(drift.STEADY)
    head, lines = said(drift)
    assert head == "Nothing is found" and all(good for good, _ in lines)


def test_the_signal_is_the_one_of_the_other_pages(page):
    """Not whole numbers, and particles of many sizes at any time."""
    drift = page(help_warnings.DriftVisualizer)
    _, signal, times, counts = drift._signals()["23Na"]
    assert np.any(signal != np.round(signal))
    assert np.std(np.diff(np.sort(times))) > 0.5 * np.mean(np.diff(np.sort(times))) and np.std(np.log(counts)) > 0.3
    simulator = help_dialogs.SPICPToFMSSimulator()
    run = {"acq_time_s": 3.0, "lambda_bg": 9.0, "particle_rate": 6, "seed": 5}
    same = simulator.generate(**run, background=(lambda time: np.ones(len(time)), 1.0))[1]
    double = simulator.generate(**run, background=(lambda time: 1.0 + (time >= 1.5), 2.0))[1]
    usual = simulator.generate(**run)[1]
    assert np.mean(same) == pytest.approx(np.mean(usual), rel=0.02)
    half = len(usual) // 2
    assert np.median(double[:half]) == pytest.approx(9, rel=0.05) and np.median(double[half:]) == pytest.approx(18, rel=0.05)


@pytest.mark.parametrize("element", list(help_warnings.SaturationVisualizer.ELEMENTS))
def test_the_limit_is_where_5_percent_are_lost(page, element):
    """0.597 of the most counts, plus the background of one count."""
    saturation = page(help_warnings.SaturationVisualizer)
    saturation.element.setCurrentText(element)
    head, lines = said(saturation)
    limit = float(head.split("limit ")[1].split(" counts")[0].replace(",", ""))
    assert limit == pytest.approx(0.597 * saturation.end.value() + 1, rel=0.05)
    assert not lines[0][0]


def test_small_particles_show_no_limit(page):
    """The page says so, as the app does."""
    saturation = page(help_warnings.SaturationVisualizer)
    saturation.largest.setValue(100)
    assert said(saturation)[0].endswith("limit not found")


def test_the_pages_follow_the_theme():
    """Each one is made when it is opened, and drawn again in the other colours."""
    app = QApplication.instance() or QApplication([])
    window = help_dialogs.DetectionMethodsDialog()
    before = theme.name if hasattr(theme, "name") else None
    try:
        for title in ("Coincidence", "Drift and Spikes", "Saturation"):
            window.open_page(title)
        assert len(window._pages_to_redraw) == 3
        for name in ("dark", "light"):
            theme.set_theme(name)
            app.processEvents()
            assert all(page._head.text() for page in window._pages_to_redraw)
    finally:
        if before:
            theme.set_theme(before)
        window.close()
        window.deleteLater()


@pytest.mark.parametrize("part, text", [(0.5, "+50 %"), (-0.274, "−27 %"), (0.001, "0 %"), (-0.001, "0 %")])
def test_changes_have_a_real_minus_sign(part, text):
    """And no sign when there is no change."""
    assert help_warnings.signed(part) == text
