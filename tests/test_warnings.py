"""The warnings of the main window: spikes, signal drift and saturation."""
from __future__ import annotations

import time as clock

import numpy as np
import pytest
from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app import detection
from core.checks.drift import Drift
from tests.test_saturation_filter import peaks_of, saturating_pair
from tools.parameters_table import COLUMN_OF
from tools.theme import theme
from ui.busy_lock import busy
from ui.warnings.card import WarningCard, percent, some
from ui.warnings.sketch import Line, Sketch, SketchView, levels_sketch

pytestmark = pytest.mark.usefixtures("no_errors")

STEP, SECONDS = 0.002, 40


def wait_for(done, seconds=10.0):
    until = clock.monotonic() + seconds
    while not done() and clock.monotonic() < until:
        QApplication.processEvents()
        clock.sleep(0.002)
    assert done()


def fill(window, sample, dip=None, seed=0):
    """Give the isotopes of a sample other signals, with less of all of them in a moment."""
    rng, time = np.random.default_rng(seed), np.arange(int(SECONDS / STEP)) * STEP
    left = np.ones(len(time)) if dip is None else np.where((time >= dip[0]) & (time < dip[1]), 0.6, 1.0)
    window.time_array_by_sample[sample] = time
    for name in list(window.data_by_sample[sample]):
        window.data_by_sample[sample][name] = rng.poisson(100 * left).astype(np.float32)


def look(window, again=False):
    warnings = window.warnings
    warnings.look_again() if again else warnings.look()
    wait_for(lambda: not warnings.is_looking)
    return warnings


def button(window, kind="spikes"):
    return window.warnings.board.buttons[getattr(window.warnings, kind)]


def card(window):
    return window.warnings.board.card


@pytest.fixture
def window(project_window):
    """Two samples. The background of the first goes down at 10 s and at 25 s, of the second at 25 s."""
    first, second = project_window.data_by_sample
    fill(project_window, first, (10.0, 12.0), 0)
    fill(project_window, second, (25.0, 27.0), 1)
    signals = project_window.data_by_sample[first]
    for name in list(signals):
        signal = signals[name].copy()
        signal[int(25 / STEP):int(27 / STEP)] *= 0.6
        signals[name] = signal
    project_window.resize(1300, 800)
    project_window.show()
    project_window.sample_table.open(first)
    look(project_window)
    assert card(project_window).isHidden() and button(project_window).isVisible(), "it never comes by itself"
    button(project_window).click()
    yield project_window


def test_there_is_no_warning_for_steady_signals(project_window):
    for seed, name in enumerate(project_window.data_by_sample):
        fill(project_window, name, seed=seed)
    warnings = look(project_window)
    assert warnings.drift.found == {} and warnings.spikes.found == {}
    assert card(project_window).isHidden() and not button(project_window).isVisible()


def test_the_warning_is_about_the_open_sample(window):
    warnings, shown = window.warnings, card(window)
    first, second = window.data_by_sample
    assert set(warnings.spikes.found) == {first, second} and warnings.drift.found == {}
    assert shown.isVisible() and shown.title.text() == "Spiked signal" and shown.page.text() == "1 of 2"
    assert shown.isotope.text() == "⁵⁶Fe", "the open isotope comes first"
    assert shown.value.text().startswith("−") and "at 10.0 s" in shown.fact.text()
    assert first in shown.beside.text() + shown.below.toolTip()
    warnings.board.step(1)
    assert shown.page.text() == "2 of 2" and "at 25.0 s" in shown.fact.text()
    warnings.board.step(1)
    assert shown.page.text() == "1 of 2"
    window.sample_table.open(second)
    assert shown.isHidden(), "another sample"
    button(window).click()
    assert second in shown.beside.text() + shown.below.toolTip() and "at 25.0 s" in shown.fact.text()
    assert not shown.page.isVisible(), "there is only one"


def test_a_sample_without_a_problem_has_no_warning(window):
    first, second = window.data_by_sample
    fill(window, second, seed=5)
    look(window)
    window.sample_table.open(second)
    assert card(window).isHidden() and not button(window).isVisible()
    window.sample_table.open(first)
    assert card(window).isHidden() and button(window).isVisible()


def test_the_warning_suggests_a_short_window(window):
    advice = card(window).advice
    assert "Suggestion" in advice.text() and "50 points (0.1 s), only in the spikes" in advice.text()
    assert advice.height() >= advice.heightForWidth(advice.width())
    assert card(window).action_button.text() == "Apply window"


def test_the_first_card_has_room_for_all_its_text(window):
    """It was cut when it opened for the first time, before its style was worked out."""
    window.show()
    fresh = WarningCard(window)
    QApplication.processEvents()
    fresh.show_message("Spiked signal", window.warnings.board.message(), 0, 1)
    assert fresh.height() == fresh.layout().sizeHint().height()
    fresh.deleteLater()


def test_the_card_is_at_the_top_right_and_moves_with_the_window(window):
    shown = card(window)
    wait_for(lambda: shown.x() + shown.width() == window.width() - 18)
    toast = window.toasts.info("Something else")
    assert window.toasts._toasts == [shown, toast]
    window.resize(1100, 700)
    wait_for(lambda: shown.x() + shown.width() == window.width() - 18)


def test_the_card_is_drawn_again_only_when_it_changes(window):
    shown = card(window)
    wait_for(lambda: shown.x() + shown.width() == window.width() - 18)
    shown.look_behind()
    window.grab()
    shadow = shown.graphicsEffect()
    before = shadow._picture
    window.plot_widget.setXRange(3, 9)
    window.grab()
    assert shadow._picture is before, "the plot behind it has changed, not the card"
    QApplication.sendEvent(shown.show_button, QEvent(QEvent.Type.Leave))
    window.grab()
    assert shadow._picture is not before, "the mouse has left a button"
    before = shadow._picture
    window.warnings.board.step(1)
    window.grab()
    assert shadow._picture is not before


def test_another_isotope_that_the_user_opens_is_shown(window):
    moment = window.warnings.spikes.found[window.current_sample][0]
    other = next(name for name, _ in moment.changes if name != "56Fe")
    window.open_isotope_named(other)
    assert card(window).isotope.text() == window.isotope_named(other).superscript


def test_show_zooms_to_the_moment_and_hides_the_card(window):
    window.warnings.board.step(1)
    window.plot_panel.show_view("count")
    card(window).show_button.click()
    assert window.plot_panel.view == "time"
    (first, last), (bottom, top) = window.plot_widget.viewRange()
    assert 15 < first < 25 and 27 < last < 35 and bottom == 0 and 200 < top < 400
    assert card(window).isHidden() and button(window).isVisible()
    button(window).click()
    assert card(window).isVisible()


def test_closing_only_hides_the_card(window):
    first, second = window.data_by_sample
    card(window).close_button.click()
    assert card(window).isHidden() and button(window).isVisible()
    assert button(window).text() == "Spiked signal  2"
    look(window)
    assert card(window).isHidden() and button(window).isVisible(), "a new search leaves it hidden"
    window.sample_table.open(second)
    assert card(window).isHidden() and button(window).text() == "Spiked signal", "hidden for the others too"
    button(window).click()
    assert card(window).isVisible()
    button(window).click()
    assert card(window).isHidden(), "the button hides it as well"
    window.sample_table.open(first)
    button(window).click()
    assert card(window).isVisible() and card(window).page.text() == "1 of 2"


def click_on(window, widget, place=None):
    """Click on a widget through the window, as the system does."""
    place = widget.mapTo(window, place or widget.rect().center())
    QTest.mouseClick(window.windowHandle(), Qt.MouseButton.LeftButton, pos=place)
    QApplication.processEvents()


def test_a_click_anywhere_else_hides_the_card(window):
    first, second = window.data_by_sample
    shown = card(window)
    click_on(window, shown, QPoint(20, 60))
    assert shown.isVisible(), "a click on the card is for the card"
    click_on(window, window.summary_panel)
    assert shown.isHidden() and button(window).isVisible() and button(window).text() == "Spiked signal  2"
    look(window)
    window.open_isotope_named("197Au")
    window.sample_table.open(second)
    window.sample_table.open(first)
    assert shown.isHidden(), "also for another sample"
    click_on(window, button(window))
    assert shown.isVisible()
    click_on(window, button(window))
    assert shown.isHidden(), "its button opens and hides it"
    click_on(window, button(window))
    click_on(window, window.summary_panel)
    assert shown.isHidden() and not window.warnings.board._elsewhere._handle, "it does not listen any more"


def test_apply_window_and_remove_it_again(window):
    sample, shown = window.current_sample, card(window)
    names = {name for moment in window.warnings.spikes.found[sample] for name, _ in moment.changes}
    before = {name: dict(window.sample_parameters[sample][name]) for name in names}
    window.unsaved_changes = False
    shown.action_button.click()
    for name in names:
        settings = window.sample_parameters[sample][name]
        assert settings == {**before[name], "spike_window": 50}, "the rest of the run keeps its background"
        assert name in {isotope.name for isotope in detection.waiting(window)[sample]}
    assert window.unsaved_changes
    assert shown.isVisible() and shown.page.text() == "1 of 2", "nothing goes away"
    assert shown.advice.text().startswith("✓") and shown.action_button.text() == "Remove window"
    shown.action_button.click()
    assert not any(window.sample_parameters[sample][name]["spike_window"] for name in names)
    assert shown.action_button.text() == "Apply window"


def test_a_short_window_that_is_set_in_the_table_counts_too(window):
    """An older project can have one for the whole run. It is taken away with the same button."""
    sample = window.current_sample
    names = {name for moment in window.warnings.spikes.found[sample] for name, _ in moment.changes}
    for name in names:
        detection.change_settings(window, sample, name, {"use_window_size": True, "window_size": 500})
    window.detection_panel._show_rows()
    window.detection_panel._setting_edited(window.parameters_table.row_of("56Fe"), COLUMN_OF["window_size"])
    assert button(window).isVisible() and button(window).text().startswith("✓")
    card(window).action_button.click()
    assert not any(window.sample_parameters[sample][name]["use_window_size"] for name in names)


def test_a_sample_that_is_followed_keeps_its_button(window):
    first, second = window.data_by_sample
    card(window).action_button.click()
    window.sample_table.open(second)
    window.sample_table.open(first)
    assert card(window).isHidden() and button(window).isVisible(), "nothing is left to do"
    assert button(window).text() == "✓ Spiked signal  2"
    window.detect_particles()
    wait_for(lambda: not window.warnings.is_looking)
    assert button(window).isVisible()
    button(window).click()
    assert card(window).action_button.text() == "Remove window"


def test_the_menu_command_opens_it_or_says_where_there_is_one(window, monkeypatch):
    said, (first, second) = [], window.data_by_sample
    monkeypatch.setattr(window, "notify", lambda text, *_: said.append(text))
    window.warnings.board.close()
    look(window, again=True)
    assert card(window).isVisible() and said == []
    fill(window, first, seed=7)
    look(window, again=True)
    assert said.pop() == f"Nothing found in this sample, but a spiked signal in 1 other, such as {second}"
    fill(window, second, seed=8)
    look(window, again=True)
    assert said.pop() == "Nothing found in the signals of this sample"
    window.reset_data_structures()
    look(window, again=True)
    assert said.pop() == "There are no signals to look at yet"


def test_the_search_waits_while_the_app_works(window):
    window.warnings.clear()
    assert card(window).isHidden() and not button(window).isVisible()
    with busy(window, "Working"):
        window.warnings.look()
        assert not window.warnings.is_looking
    wait_for(lambda: button(window).isVisible())
    assert card(window).isHidden()


def test_a_removed_sample_has_no_warning_any_more(window, monkeypatch):
    monkeypatch.setattr("ui.panels.samples.QMessageBox.information", lambda *a: None)
    monkeypatch.setattr(window.sample_table, "_confirmed", lambda *a: True)
    first, second = window.data_by_sample
    window.sample_table.remove(first)
    wait_for(lambda: not window.warnings.is_looking and list(window.warnings.spikes.found) == [second])
    button(window).click()
    assert second in card(window).beside.text() + card(window).below.toolTip()
    window.reset_data_structures()
    assert card(window).isHidden() and not button(window).isVisible()


def test_both_themes_and_a_drift_over_the_whole_run(window):
    dark, shown = theme.is_dark, card(window)
    level = tuple(np.linspace(100, 60, 20))
    slow = Drift((("56Fe", -0.4),), {"56Fe": level}, (0.0, 40.0))
    window.warnings.drift.found = {window.current_sample: [slow]}
    window.warnings.refresh()
    button(window, "drift").click()
    try:
        for name in ("dark", "light"):
            theme.set_theme(name)
            shown.look_behind()
            assert not shown.grab().isNull()
    finally:
        theme.set_theme("dark" if dark else "light")
    assert shown.fact.text() == "during the run" and shown.end.text() == "end of the run"
    assert "5,000 points (10 s)" in shown.advice.text()
    shown.show_button.click()
    assert window.plot_widget.viewRange()[0] == pytest.approx([0.0, 40.0], abs=1.0)


@pytest.fixture
def closed(project_window):
    """An open sample in which the autoblanker closed 56Fe for two seconds."""
    window = project_window
    sample, other = list(window.data_by_sample)[:2]
    for each in (sample, other):
        fill(window, each)
    iron = window.data_by_sample[sample]["56Fe"].astype(np.float32)
    time = window.time_array_by_sample[sample]
    iron[(time >= 10) & (time < 12)] = np.nan
    window.data_by_sample[sample]["56Fe"] = iron
    window._exclusion_regions_by_sample.clear()
    window.resize(1300, 800)
    window.show()
    window.sample_table.open(sample)
    look(window)
    button(window, "closed").click()
    return window


def test_the_autoblanker_is_only_a_suggestion(closed):
    shown, sample = card(closed), closed.current_sample
    assert button(closed, "closed").isVisible() and shown.title.text() == "Autoblanker"
    assert shown.isotope.text() == "⁵⁶Fe" and shown.fact.text() == "10.0 to 12.0 s"
    assert "No particles are found there now" in shown.advice.text() and "this mass" in shown.advice.text()
    assert not closed._exclusion_regions_by_sample.get(sample) and shown.action_button.text() == "Leave out"
    shown.show_button.click()
    assert closed.open_isotope.name == "56Fe" and closed.plot_widget.viewRange()[0] == pytest.approx([8, 14], abs=0.2)
    button(closed, "closed").click()
    shown.action_button.click()
    (region,) = closed._exclusion_regions_by_sample[sample]
    assert region["element_key"] == "56Fe" and region["bounds"] == pytest.approx((10, 12), abs=0.02)
    assert button(closed, "closed").text() == "✓ Autoblanker" and "also from the analysis time" in shown.advice.text()
    assert len(closed.plot_widget.exclusion_items()) == 1 and closed.unsaved_changes
    shown.action_button.click()
    assert closed._exclusion_regions_by_sample[sample] == [] and not closed.plot_widget.exclusion_items()


def test_a_range_that_the_user_moved_can_be_taken_back(closed):
    sample, shown = closed.current_sample, card(closed)
    own = {"bounds": (1.0, 2.0), "scope": "sample", "element_key": None}
    closed._exclusion_regions_by_sample[sample] = [own]
    shown.action_button.click()
    closed._exclusion_regions_by_sample[sample][1]["bounds"] = (9.0, 13.0)
    closed.warnings.refresh()
    assert closed.warnings.closed.messages()[0].solved
    shown.action_button.click()
    assert closed._exclusion_regions_by_sample[sample] == [own]


def test_the_sample_info_tells_which_masses_were_closed():
    from core.model import Isotope
    from ui.warnings.closed import windows_text
    iron, gold = Isotope.named("56Fe"), Isotope.named("197Au")
    blanking = {"fixed": [], "auto": [(33.0, 36.5, 10), (55.2, 57.1, 200)]}
    assert windows_text(blanking, [iron]) == "m/z 55.2 – 57.1"
    assert windows_text(blanking, [gold]) == windows_text(None, [gold]) == "this mass"
    assert windows_text({"auto": None}, [iron, gold]) == "these masses"


@pytest.fixture
def iron(project_window):
    """An open sample with 56Fe that is too high for the detector, and gold as high as that."""
    window, (own, rarer, starts) = project_window, saturating_pair(ratio=0.0637)
    sample = next(iter(window.data_by_sample))
    window.saturation_filtered_peaks.clear()
    window.saturation_filter.enabled = False
    quiet = np.random.default_rng(0).poisson(0.1, len(own)).astype(np.float32)
    window.time_array_by_sample[sample] = np.arange(len(own)) * 2.044e-4
    for name in list(window.data_by_sample[sample]):
        high = name in ("56Fe", "197Au")
        window.data_by_sample[sample][name] = own.astype(np.float32) if high else quiet
        window.sample_detected_peaks[sample][name] = peaks_of(own, starts) if high else []
    window.session_reserve[sample] = {"54Fe": rarer.astype(np.float32)}
    window.resize(1300, 800)
    window.show()
    window.sample_table.open(sample)
    look(window)
    button(window, "saturation").click()
    return window


def test_saturation_has_its_own_button_and_the_same_card(iron):
    shown, sample = card(iron), iron.current_sample
    assert not button(iron).isVisible() and button(iron, "saturation").isVisible()
    count = iron.saturation_filter.events_above(sample)
    assert button(iron, "saturation").text() == f"Saturation  {count:,}"
    assert shown.isVisible() and shown.title.text() == "Saturation" and shown.isotope.text() == "⁵⁶Fe"
    assert shown.value.text() == f"{count:,} particles" and "measured in this sample" in shown.fact.text()
    assert shown.action_button.text() == "Apply filter" and not shown.entry.isVisible()


def test_the_filter_from_the_card_takes_them_out_and_puts_them_back(iron):
    """As this older project was saved."""
    sample, shown = iron.current_sample, card(iron)
    before = len(iron.sample_detected_peaks[sample]["56Fe"])
    assert "leave these particles out" in shown.advice.text()
    shown.action_button.click()
    assert iron.saturation_filter.enabled and iron.saturation_filter_button.isChecked()
    assert len(iron.sample_detected_peaks[sample]["56Fe"]) < before
    assert shown.isVisible() and shown.advice.text().startswith("✓ The filter is on")
    assert button(iron, "saturation").text().startswith("✓ Saturation")
    shown.action_button.click()
    assert not iron.saturation_filter.enabled and len(iron.sample_detected_peaks[sample]["56Fe"]) == before


def test_the_filter_from_the_card_only_marks_them(iron):
    sample = iron.current_sample
    iron.saturation_filter.remove = False
    iron.warnings.refresh()
    shown, before = card(iron), len(iron.sample_detected_peaks[sample]["56Fe"])
    assert "mark these particles" in shown.advice.text()
    shown.action_button.click()
    assert iron.saturation_filter.enabled and len(iron.sample_detected_peaks[sample]["56Fe"]) == before
    assert "only marked" in shown.advice.text() and "only marked" in iron.saturation_filter_button.text()


def search_again(window):
    """Look for the limits as after a new detection, and open the card."""
    window.saturation_filter.measured.forget()
    window.warnings.clear()
    look(window)
    button(window, "saturation").click()


def test_gold_gets_its_limit_from_the_mass_curve(iron):
    sample = iron.current_sample
    signal = iron.data_by_sample[sample]["197Au"] = iron.data_by_sample[sample]["197Au"] * 4
    iron.sample_detected_peaks[sample]["197Au"] = peaks_of(signal, 5 + 20 * np.arange(2500))
    search_again(iron)
    shown = card(iron)
    if shown.isotope.text() != "¹⁹⁷Au":
        iron.warnings.board.step(1)
    assert shown.isotope.text() == "¹⁹⁷Au" and "from the mass curve" in shown.fact.text()
    assert shown.action_button.text() == "Apply filter" and not shown.entry.isVisible()


def test_without_a_limit_the_particles_are_only_shown_and_the_user_can_set_one(iron, monkeypatch):
    sample, shown, said = iron.current_sample, card(iron), []
    monkeypatch.setattr(iron, "notify", lambda text, *_: said.append(text))
    iron.sample_dwell_times[sample] = 2.0
    search_again(iron)
    iron.warnings.board.step(1)
    assert shown.isotope.text() == "¹⁹⁷Au" and shown.value.text() == "limit not found"
    assert "Au has only one isotope" in shown.advice.text() and "Nothing is filtered" in shown.advice.text()
    assert shown.entry.isVisible() and shown.action_button.text() == "Set limit"
    shown.entry.setText("a lot")
    shown.action_button.click()
    assert "number" in said.pop() and iron.saturation_sample_limits == {}
    shown.entry.setText("600")
    shown.action_button.click()
    assert iron.saturation_sample_limits == {sample: {"197Au": 600.0}}
    assert shown.isotope.text() == "¹⁹⁷Au" and "the limit that you set" in shown.fact.text()
    assert shown.action_button.text() == "Apply filter" and shown.entry.text() == "600"
    shown.entry.setText("700")
    shown.action_button.click()
    assert iron.saturation_sample_limits == {sample: {"197Au": 700.0}} and iron.saturation_filter.enabled
    shown.entry.setText("")
    shown.action_button.click()
    assert iron.saturation_sample_limits == {} and shown.value.text() == "limit not found"


def test_particles_without_a_limit_have_the_button_too(iron):
    iron.session_reserve.clear()
    iron.saturation_filter.measured.forget()
    iron.warnings.clear()
    look(iron)
    assert card(iron).isHidden() and button(iron, "saturation").text() == "Saturation"
    button(iron, "saturation").click()
    assert card(iron).value.text() == "limit not found"


def test_show_lights_up_what_is_above_the_limit(iron):
    card(iron).show_button.click()
    (first, last), (bottom, top) = iron.plot_widget.viewRange()
    assert first <= 0 and last > 3 and bottom == 0
    assert top == pytest.approx(1.05 * iron.data["56Fe"].max(), rel=0.01)
    assert iron.open_isotope.name == "56Fe"


def test_limits_of_a_sample_are_saved_with_the_project(project_window, tmp_path, reopened):
    sample = project_window.current_sample
    project_window.saturation_filter.set_limit(sample, "56Fe", 640)
    other = reopened(project_window, tmp_path / "limits.itproj")
    assert other.saturation_sample_limits == {sample: {"56Fe": 640.0}}


def test_a_sketch_leaves_out_what_is_not_known():
    sketch = levels_sketch((10.0, float("nan"), 5.0), (0.2, 0.4))
    assert sketch.lines[0].ys[0] == 1.0 and sketch.lines[0].ys[2] == 0.5 and sketch.lines[0].strong == (0.2, 0.4)
    assert levels_sketch((float("nan"), 0.0)) == Sketch()
    view = SketchView()
    view.resize(210, 66)
    view.show_sketch(Sketch((Line((0.0, 1.0), (0.0, 1.0), "dashed"), sketch.lines[0]), ((0.5, 0.5),),
                            ((0.2, 0.3),), ((0.4, 0.6),), ((0.0, 0.5, "closed"),)))
    assert not view.grab().isNull()


@pytest.mark.parametrize("change, text", [(-0.344, "−34 %"), (1.627, "+163 %")])
def test_changes_are_written_in_percent(change, text):
    assert percent(change) == text


def test_numbers_have_their_word():
    assert (some(1, "particle"), some(1200, "particle")) == ("1 particle", "1,200 particles")
