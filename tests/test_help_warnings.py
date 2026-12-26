"""The pages about the warnings say what the checks of the app find."""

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


def test_a_slow_drift_is_found_and_the_window_helps(page):
    """The same drift gives more right particles with the moving window."""
    drift = page(help_warnings.DriftVisualizer)
    head, before = said(drift)
    assert head.startswith("Signal drift: +") and "during the run" in head
    assert not before[0][0] and not before[1][0]
    drift.window.setChecked(True)
    head, after = said(drift)
    assert head.startswith("Signal drift: +") and after[0][0]


@pytest.mark.parametrize("change, sign", [(60, "+"), (-40, "−")])
def test_a_moment_is_found_where_it_is(page, change, sign):
    """Its start, its end and its direction."""
    drift = page(help_warnings.DriftVisualizer)
    drift.kind.setCurrentText("Moment")
    drift.change.setValue(change)
    head, _ = said(drift)
    assert head.startswith(f"Signal drift: {sign}") and head.endswith("from 27 s to 31 s")


def test_a_steady_run_has_no_drift(page):
    """And nearly all particles are found."""
    drift = page(help_warnings.DriftVisualizer)
    drift.kind.setCurrentText("No drift")
    head, lines = said(drift)
    assert head == "No drift is found" and lines[0][0]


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
    saturation.size.setValue(100)
    assert said(saturation)[0].endswith("limit not found")


def test_closed_times_are_taken_out_of_the_analysis_time(page):
    """Five times of 2 s leave 50 s of the minute."""
    closed = page(help_warnings.ClosedVisualizer)
    head, lines = said(closed)
    assert head == "Autoblanker: closed for 17 % of the run"
    assert "in 50.0 s" in lines[0][1] and lines[0][0] and not lines[1][0]
    closed.leave_out.setChecked(False)
    assert "No particles" in said(closed)[1][0][1]
    closed.times.setValue(0)
    assert said(closed)[0] == "The mass was never closed"


def test_every_closed_time_can_cover_the_whole_run(page):
    """Nothing is left to detect then, and nothing breaks."""
    closed = page(help_warnings.ClosedVisualizer)
    closed.times.setValue(60)
    closed.long.setValue(5.0)
    assert "100 %" in said(closed)[0]


def test_the_pages_follow_the_theme():
    """Each one is made when it is opened, and drawn again in the other colours."""
    app = QApplication.instance() or QApplication([])
    window = help_dialogs.DetectionMethodsDialog()
    before = theme.name if hasattr(theme, "name") else None
    try:
        for title in ("Signal Drift", "Saturation", "Autoblanker"):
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
