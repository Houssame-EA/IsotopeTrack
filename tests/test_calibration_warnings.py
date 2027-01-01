"""The warnings inside the Sensitivity and the Transport Rate windows."""
from __future__ import annotations

import time

import numpy as np
import pytest
from nu_run import write_run
from PySide6.QtWidgets import QApplication, QMessageBox

from calibration_methods import te_window
from calibration_methods.ionic_CAL import IonicCalibrationWindow
from calibration_methods.te_common import particle_mass_from_diameter
from calibration_methods.te_runs import Run
from core.calibration.standards import Standard
from core.model import Isotope
from core.model.elements import element_data

GOLD, SILVER = Isotope.named("197Au"), Isotope.named("107Ag")
STEP = 1e-3
POINTS = 40_000
PPB = 0, 1, 2, 5, 10
SLOPE = 20.0


def wait_for(warnings, seconds=10.0):
    """Handle events until the search is over."""
    until = time.monotonic() + seconds
    QApplication.processEvents()
    while warnings.is_looking and time.monotonic() < until:
        QApplication.processEvents()
    QApplication.processEvents()
    assert not warnings.is_looking


def counts(mean, seed, dip=None):
    """The signal of a solution; *dip* is a second in which less of it arrives."""
    level = np.full(POINTS, float(mean))
    if dip is not None:
        level[int(dip / STEP):int((dip + 2) / STEP)] *= 0.4
    return np.random.default_rng(seed).poisson(level).astype(np.float32)


def standard(name, *signals):
    """A run with gold and silver."""
    return Standard(name, np.array([SILVER.mass, GOLD.mass]), np.stack(signals, axis=1), {
        "SampleName": name, "NumAccumulations1": 1, "NumAccumulations2": 1,
        "SegmentInfo": [{"AcquisitionPeriodNs": STEP * 1e9}]})


def shown(warnings, kind):
    """The messages of a kind, and whether its button can be seen."""
    return kind.messages(), warnings.board.buttons[kind].isVisible()


@pytest.fixture
def silent(monkeypatch):
    QApplication.instance() or QApplication([])
    for kind in ("critical", "warning", "question", "information"):
        monkeypatch.setattr(QMessageBox, kind, lambda *a: pytest.fail(str(a[2:])))


@pytest.fixture
def sensitivity(silent):
    """Gives the window with standards of gold and silver, calculated."""
    window = IonicCalibrationWindow()
    window.resize(1400, 900)
    window.show()

    def fill(gold=PPB, dip=None, repeat=None):
        """The mean of gold over its slope in each standard, a dip in the last one, and one more 5 ppb."""
        when = [None] * (len(PPB) - 1) + [dip]
        found = [standard(f"{ppb} ppb", counts(0.2 + 8.0 * ppb, n, when[n]), counts(0.2 + SLOPE * mean, 9 + n, when[n]))
                 for n, (ppb, mean) in enumerate(zip(PPB, gold))]
        if repeat is not None:
            found.append(standard("again 5 ppb", counts(0.2 + 40.0 * repeat, 20), counts(0.2 + 5 * SLOPE * repeat, 21)))
        window.standards.update({one.path: one for one in found})
        window.table.add(found)
        window.use_isotopes({"Au": [GOLD.mass], "Ag": [SILVER.mass]})
        window.auto_fill_concentrations()
        window.calculate_calibration()
        wait_for(window.warnings)
        return window

    yield fill
    window.data_modified = False
    window.close()
    window.deleteLater()


def test_good_standards_have_no_warning(sensitivity):
    window = sensitivity()
    assert not window.warnings.board.card.isVisible()
    assert all(shown(window.warnings, kind) == ([], False) for kind in window.warnings.board.buttons)


def test_a_standard_that_is_not_on_the_line(sensitivity):
    """It is only suggested. It is left out for its isotope alone, and can be taken back."""
    window = sensitivity(gold=(0, 1, 2, 3.5, 10))
    warnings, card = window.warnings, window.warnings.board.card
    (message,), visible = shown(warnings, warnings.lines)
    assert visible and not card.isVisible(), "it never comes by itself"
    warnings.board.buttons[warnings.lines].click()
    assert card.isVisible() and card.title.text() == "Not linear"
    assert message.isotope == "¹⁹⁷Au" and message.place == "in 5 ppb" and message.value == "−30 %"
    assert message.fact == "5 ppb is below the line" and "leave out 5 ppb" in message.advice
    assert window.fits.left_out == {} and card.action_button.text() == "Leave out 5 ppb"
    before = window.fits.results["197Au"]["zero"]["r_squared"]

    card.action_button.click()
    assert window.fits.left_out == {"197Au": {"5 ppb"}} and card.isVisible()
    after = window.fits.results["197Au"]["zero"]["r_squared"]
    assert after > before and f"R² {before:.4f} → {after:.4f}" in card.advice.text()
    assert card.advice.text().startswith("✓") and warnings.board.buttons[warnings.lines].text().startswith("✓")
    card.action_button.click()
    assert not window.fits.left_out["197Au"] and window.fits.results["197Au"]["zero"]["r_squared"] == before


def test_a_standard_that_is_wrong_in_both_isotopes_is_one_message(sensitivity):
    window = sensitivity(gold=(0, 1, 2, 3.5, 10))
    path = "5 ppb"
    window.standards[path].signals[:, 0] *= 0.6
    window.calculate_calibration()
    (message,), _ = shown(window.warnings, window.warnings.lines)
    assert "with 1 more isotope" in message.fact and "107Ag  −40 %" in message.more
    window.warnings.board.open(window.warnings.lines)
    window.warnings.board.card.action_button.click()
    assert window.fits.left_out == {"197Au": {path}, "107Ag": {path}}


def test_show_goes_to_the_isotope(sensitivity):
    window = sensitivity(gold=(0, 1, 2, 3.5, 10))
    window.results_tab.show_isotope("107Ag")
    window.tab_widget.setCurrentIndex(0)
    window.warnings.board.open(window.warnings.lines)
    window.warnings.board.card.show_button.click()
    assert window.tab_widget.currentWidget() is window.results_tab and window.results_tab.isotope == "197Au"
    assert not window.warnings.board.card.isVisible()


def test_a_slope_typed_by_hand_is_not_judged(sensitivity):
    window = sensitivity(gold=(0, 1, 2, 3.5, 10))
    window.fits.type_slope("197Au", 1000.0)
    window.warnings.refresh()
    assert shown(window.warnings, window.warnings.lines) == ([], False)


def test_a_spike_in_a_standard_is_left_out(sensitivity):
    window = sensitivity(dip=20)
    warnings, card = window.warnings, window.warnings.board.card
    (message,), _ = shown(warnings, warnings.spikes)
    assert warnings.drift.messages() == []
    assert message.isotope in ("¹⁹⁷Au", "¹⁰⁷Ag") and message.place == "in 10 ppb" and message.value in ("−60 %", "−61 %")
    slope = window.fits.results["197Au"]["zero"]["slope"]
    warnings.board.open(warnings.spikes)
    card.show_button.click()
    assert window.tab_widget.currentIndex() == 0
    assert window.count_vs_time_widget.viewRange()[0] == pytest.approx([18, 24], abs=0.5)

    warnings.board.open(warnings.spikes)
    card.action_button.click()
    wait_for(warnings)
    (region,) = window.standards["10 ppb"].regions
    assert region["bounds"] == pytest.approx((20, 22), abs=0.3) and region["scope"] == "sample"
    assert window.fits.results["197Au"]["zero"]["slope"] > slope * 1.02 and window.tab_widget.currentIndex() == 0
    assert warnings.board.buttons[warnings.spikes].text() == "✓ Spiked signal"
    warnings.board.open(warnings.spikes)
    card.action_button.click()
    wait_for(warnings)
    assert window.standards["10 ppb"].regions == []
    assert window.fits.results["197Au"]["zero"]["slope"] == pytest.approx(slope)
    assert not warnings.spikes.messages()[0].solved


def test_repeats_that_changed_are_corrected(sensitivity):
    window = sensitivity(repeat=0.8)
    warnings, card = window.warnings, window.warnings.board.card
    message = warnings.drift.messages()[0]
    assert message.place == "5 ppb, 2 times" and message.value == "−20 %" and "1 more isotope" in message.fact
    warnings.board.open(warnings.drift)
    assert card.title.text() == "Signal drift" and card.action_button.text() == "Correct drift"
    card.action_button.click()
    wait_for(warnings)
    assert window.fits.corrects_drift and window.drift_action.isChecked()
    assert card.advice.text().startswith("✓") and card.action_button.text() == "Remove correction"
    card.action_button.click()
    assert not window.fits.corrects_drift


def test_a_hidden_window_waits(sensitivity):
    window = sensitivity()
    window.hide()
    window.standards["5 ppb"].signals[:, 1] *= 0.6
    window.calculate_calibration()
    window.warnings.look()
    QApplication.processEvents()
    assert not window.warnings.is_looking and not window.warnings.board.buttons[window.warnings.lines].isVisibleTo(window)
    window.show()
    wait_for(window.warnings)
    assert window.warnings.lines.messages() and window.warnings.board.buttons[window.warnings.lines].isVisible()


def test_the_card_leaves_the_toolbar_free(sensitivity):
    window = sensitivity(gold=(0, 1, 2, 3.5, 10))
    card = window.warnings.board.card
    window.warnings.board.open(window.warnings.lines)
    until = time.monotonic() + 1.0
    while time.monotonic() < until:
        QApplication.processEvents()
    below = window.calculate_button.mapTo(window, window.calculate_button.rect().bottomLeft()).y()
    assert card.y() > below and card.geometry().right() < window.width()
    assert all(not action.icon().isNull() for action in (window.checks_action, window.drift_action))


@pytest.fixture
def transport(silent, monkeypatch, new_window):
    """The mass method with four sizes of gold and the standards; 100 nm is counted too little."""
    monkeypatch.setattr(te_window, "read_signals", lambda *a, **k: None)
    main = new_window()
    main.open_transport_rate_calibration()
    dialog = main.transport_rate_window
    dialog.method_combo.setCurrentText("Mass based")
    mass, rng = dialog.method, np.random.default_rng(1)

    def run(name, signal):
        return Run(f"/{name}", name, "nu", [GOLD.mass], signal=signal.astype(np.float32), dwell=STEP,
                   time=np.arange(len(signal)) * STEP)

    for size in (40, 60, 80, 100):
        fg = particle_mass_from_diameter(size, 19.3)["mass_fg"]
        drift = 1 + (np.arange(POINTS) / POINTS if size == 60 else 0)
        signal = rng.poisson(2.0 * drift * np.ones(POINTS)).astype(float)
        for start in range(100, POINTS - 10, 200):
            signal[start:start + 3] += rng.poisson(np.array([0.25, 0.5, 0.25]) * 60 * fg * (0.7 if size == 100 else 1))
        sample = run(f"{size} nm", signal)
        sample.diameter = float(size)
        mass.samples[sample.path] = sample
    for n, ppb in enumerate(PPB):
        one = run(f"{ppb} ppb", counts(0.2 + SLOPE * ppb, n, 20 if ppb == 10 else None))
        mass.ionic.standards[one.path] = one
    mass._show_samples()
    mass.ionic._list_standards()
    mass.use_isotope({**next(e for e in element_data() if e["symbol"] == "Au"), "selected_isotope": GOLD.mass})
    wait_for(dialog.warnings)
    return dialog, mass


def calculated(dialog, mass):
    mass.detect_particles_all_samples()
    mass.calculate_mass_and_regression()
    mass.ionic.auto_fill_concentrations()
    mass.ionic.calculate_calibration()
    mass.calculate_transport_rate()
    wait_for(dialog.warnings)


def test_drift_in_a_sample(transport):
    """A moving window for the whole run helps."""
    dialog, mass = transport
    warnings, card = dialog.warnings, dialog.warnings.board.card
    (message,) = warnings.drift.messages()
    assert message.place == "in 60 nm" and message.action == "Apply window"
    warnings.board.open(warnings.drift)
    card.action_button.click()
    settings = mass.detection_params_table.settings_of("/60 nm")
    assert settings["use_window_size"] and settings["window_size"] == 10_000
    assert warnings.drift.messages()[0].solved and card.action_button.text() == "Remove window"
    calculated(dialog, mass)
    found = mass.samples["/60 nm"].found
    warnings.board.open(warnings.drift)
    card.action_button.click()
    assert not mass.detection_params_table.settings_of("/60 nm")["use_window_size"]
    assert mass.samples["/60 nm"].found is not found


def test_a_spike_in_a_standard_and_in_a_sample(transport):
    """Its time is left out of a standard. The background of a sample follows it, only there."""
    dialog, mass = transport
    warnings, run = dialog.warnings, mass.samples["/80 nm"]
    run.signal = run.signal.copy()
    inside = slice(int(10 / STEP), int(10.4 / STEP))
    run.signal[inside] += np.random.default_rng(3).poisson(28.0, inside.stop - inside.start)
    warnings.clear()
    mass.signals_changed.emit()
    calculated(dialog, mass)
    of_sample, of_standard = warnings.spikes.messages()
    assert of_sample.place == "in 80 nm" and of_sample.action == "Apply window" and "only in the spikes" in of_sample.advice
    assert of_standard.place == "in 10 ppb" and of_standard.action == "Leave out" and of_standard.value.startswith("−")
    assert not of_sample.solved
    before = [particle["left_idx"] for particle in run.particles]
    of_sample.act("")
    assert mass.detection_params_table.settings_of("/80 nm")["follow_spikes"] and warnings.spikes.messages()[0].solved
    after = [particle["left_idx"] for particle in run.particles]
    count = lambda places: sum(inside.start - 100 <= place < inside.stop + 100 for place in places)
    assert count(before) > count(after) and count(after) == pytest.approx(3, abs=1)
    assert len(before) - count(before) == len(after) - count(after), "the rest of the run stays as it was"
    warnings.spikes.messages()[0].act("")
    assert [particle["left_idx"] for particle in run.particles] == before

    rate = mass._rate
    of_standard.act("")
    wait_for(warnings)
    assert len(mass.standards["/10 ppb"].regions) == 1 and mass._rate > rate
    assert [message.solved for message in warnings.spikes.messages()] == [False, True]


def test_a_spike_that_does_not_change_the_mean_is_not_worth_a_warning(sensitivity):
    window = sensitivity()
    signal = window.standards["10 ppb"].signals[:, 1]
    signal[int(20 / STEP):int(20.3 / STEP)] *= 1.5
    window.warnings.clear()
    window.warnings.look()
    wait_for(window.warnings)
    assert window.warnings.spikes.found and window.warnings.spikes.messages() == []


def test_a_size_that_is_counted_too_little(transport):
    """Leaving it out calculates the transport rate again."""
    dialog, mass = transport
    calculated(dialog, mass)
    message = dialog.warnings.lines.messages()[0]
    assert message.place == "in the particle samples" and message.fact == "100 nm is below the line"
    assert "detector may count too little" in message.advice and message.isotope == "¹⁹⁷Au"
    rate = mass._rate
    message.act("")
    assert mass.samples["/100 nm"].diameter == -1 and [size["diameter"] for size in mass.used_sizes()] == [40, 60, 80]
    assert mass._rate < 0.9 * rate
    (solved,) = dialog.warnings.lines.messages()
    assert solved.solved and solved.action == "Take back"
    solved.act("")
    assert mass.samples["/100 nm"].diameter == 100 and mass._rate == pytest.approx(rate)


def test_a_standard_of_the_mass_method(transport):
    dialog, mass = transport
    mass.standards["/2 ppb"].signal = counts(0.2 + SLOPE * 3, 1)
    calculated(dialog, mass)
    message = next(one for one in dialog.warnings.lines.messages() if one.key[0] == "standard")
    assert message.place == "in 2 ppb" and message.fact == "2 ppb is above the line"
    message.act("")
    assert mass.ionic.is_left_out("/2 ppb") and len(mass.ionic.used_points()) == 4
    message.show()
    QApplication.processEvents()
    assert mass.ionic._plots.currentWidget() is mass.ionic.calibration_widget


def test_the_warnings_are_about_the_method_that_is_shown(transport):
    dialog, mass = transport
    calculated(dialog, mass)
    kinds = {kind: button for kind, button in dialog.warnings.board.buttons.items()
             if kind is not dialog.warnings.closed}
    assert all(button.isVisible() for button in kinds.values())
    for method in ("Liquid weight", "Number based"):
        dialog.method_combo.setCurrentText(method)
        wait_for(dialog.warnings)
        assert not any(button.isVisible() for button in dialog.warnings.board.buttons.values()) and not dialog.warnings.board.card.isVisible()
    dialog.method_combo.setCurrentText("Mass based")
    wait_for(dialog.warnings)
    assert all(button.isVisible() for button in kinds.values())


def test_the_number_method_looks_at_its_samples(tmp_path, new_window, silent):
    main = new_window()
    main.open_transport_rate_calibration()
    dialog = main.transport_rate_window
    dialog.method_combo.setCurrentText("Number based")
    number = dialog.method
    number.add_samples([write_run(tmp_path, "S", points=20_000, every=100)])
    number.handle_isotopes_selected({"Au": [GOLD.mass]})
    wait_for(dialog.warnings)
    assert dialog.warnings.drift.messages() == []
    run = next(iter(number.samples.values()))
    run.dwell = STEP
    run.signal = counts(4.0, 1) + np.random.default_rng(2).poisson(np.arange(POINTS) / POINTS * 4)
    run.time = np.arange(POINTS) * STEP
    number.signals_changed.emit()
    wait_for(dialog.warnings)
    (message,) = dialog.warnings.drift.messages()
    assert message.fact == "during the run" and message.action == "Apply window"


def close(signal, first, last):
    """What the autoblanker does to a signal, between two times in seconds."""
    signal[int(first / STEP):int(last / STEP)] = np.nan


def test_a_standard_that_the_autoblanker_closed(sensitivity):
    """It has no mean until the time is left out, for its isotope alone."""
    window = sensitivity()
    slope = window.fits.results["197Au"]["zero"]["slope"]
    close(window.standards["5 ppb"].signals[:, 1], 10, 12)
    window.warnings.look()
    wait_for(window.warnings)
    (message,), visible = shown(window.warnings, window.warnings.closed)
    assert visible and message.isotope == "¹⁹⁷Au" and message.place == "in 5 ppb" and message.value == "5.0 % closed"
    assert message.fact == "10.0 to 12.0 s" and "Its mean cannot be used now" in message.advice
    message.show()
    assert window.count_vs_time_widget.viewRange()[0] == pytest.approx([8, 14], abs=0.2)
    message.act("")
    wait_for(window.warnings)
    (region,) = window.standards["5 ppb"].regions
    assert region["bounds"] == pytest.approx((10, 12), abs=0.01)
    assert (region["scope"], region["element_key"]) == ("element", "197Au")
    assert window.fits.results["197Au"]["zero"]["slope"] == pytest.approx(slope, rel=0.01)
    (solved,) = window.warnings.closed.messages()
    assert solved.solved and solved.action == "Take back"
    solved.act("")
    assert window.standards["5 ppb"].regions == []


def test_a_particle_sample_that_the_autoblanker_closed(transport):
    dialog, mass = transport
    calculated(dialog, mass)
    run = mass.samples["/80 nm"]
    before, run.signal = len(run.particles), run.signal.copy()
    close(run.signal, 4, 8)
    close(mass.standards["/2 ppb"].signal, 1, 2)
    mass.detect_particles_all_samples()
    assert not run.particles
    mass.signals_changed.emit()
    wait_for(dialog.warnings)
    of_sample, of_standard = dialog.warnings.closed.messages()
    assert of_sample.place == "in 80 nm" and of_standard.place == "in 2 ppb"
    of_sample.act("")
    assert [region["scope"] for region in run.regions] == ["sample"]
    assert len(run.particles) == pytest.approx(0.9 * before, abs=3)
    of_standard.act("")
    wait_for(dialog.warnings)
    assert all(message.solved for message in dialog.warnings.closed.messages())
    mass.ionic.calculate_calibration()
    assert np.isfinite(mass.ionic.fit["slope"])
