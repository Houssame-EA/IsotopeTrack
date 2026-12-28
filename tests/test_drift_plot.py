"""The drift of a standard that was measured several times, on its signals, and what follows from it."""
from __future__ import annotations

import numpy as np
import pytest
from nu_run import write_run
from test_sensitivity_window import window  # noqa: F401

from calibration_methods.drift_plot import VIEW, repeated_runs, running_mean
from calibration_methods.ionic_CAL import CPS
from core.model import Isotope

pytestmark = pytest.mark.usefixtures("no_errors")

IRON = Isotope.named("56Fe")
RUNS = {"blank": 0.1, "Fe 1 ppb": 10.0, "Fe 5 ppb": 50.0, "Fe 10 ppb": 95.0, "Fe 5 ppb again": 45.0,
        "Fe 20 ppb": 176.0, "Fe 5 ppb last": 42.0}


@pytest.fixture
def drifted(window, tmp_path):  # noqa: F811
    """Standards that lose a sixth of their signal during the day, calibrated."""
    window.add_standards([write_run(tmp_path, name, mean=mean, seed=n) for n, (name, mean) in enumerate(RUNS.items())])
    window.use_isotopes({"Fe": [55.9349]})
    window.auto_fill_concentrations()
    window.calculate_calibration()
    return window


def lines(window):  # noqa: F811
    """The lines of the plot, by their name."""
    return {item.name(): item for item in window.count_vs_time_widget.getPlotItem().listDataItems()} or {
        item.opts.get("name"): item for item in window.count_vs_time_widget.getPlotItem().items if hasattr(item, "opts")}


def names_below(window):  # noqa: F811
    return [text for _, text in window.count_vs_time_widget.getPlotItem().getAxis("bottom")._tickLevels[0]]


def test_the_runs_that_show_the_drift(drifted):
    concentration, runs = repeated_runs(drifted.fits, drifted.standards, IRON)
    assert concentration == 5 and [run.name for run in runs] == ["Fe 5 ppb", "Fe 5 ppb again", "Fe 5 ppb last"]
    assert [run.factor for run in runs] == pytest.approx([1, 0.9, 0.84], abs=0.01)


def test_show_in_the_message_goes_to_the_signals(drifted):
    """It went to the line of the calibration, where a drift cannot be seen."""
    (message,) = [message for message in drifted.warnings.drift.messages() if message.key == "repeats"]
    message.show()
    assert drifted.tab_widget.currentIndex() == 0 and drifted.normalize_check.currentText() == VIEW
    title = drifted.count_vs_time_widget.getPlotItem().titleLabel.text
    assert "measured 3 times: −16 %, not corrected yet" in title
    assert names_below(drifted) == ["Fe 5 ppb", "Fe 5 ppb again  (−9 %)", "Fe 5 ppb last  (−16 %)"]


def test_the_correction_takes_the_drift_away(drifted):
    drifted.drift_action.toggle()
    assert drifted.normalize_check.currentText() == VIEW
    assert drifted.count_vs_time_widget.getPlotItem().titleLabel.text.endswith("corrected")
    shown = lines(drifted)
    level = {name: [np.nanmean(part) for part in np.array_split(shown[name].getData()[1], 3)]
             for name in ("Its mean", "After the correction")}
    assert level["Its mean"][2] / level["Its mean"][0] == pytest.approx(0.84, abs=0.02)
    assert level["After the correction"][2] / level["After the correction"][0] == pytest.approx(1, abs=0.02)


def test_another_view_brings_the_signal_back(drifted):
    drifted.show_drift("56Fe")
    drifted.count_vs_time_widget.exclusionRegionsChanged.emit()
    assert not any(standard.regions for standard in drifted.standards.values())
    drifted.normalize_check.setCurrentText(CPS)
    assert drifted.count_vs_time_widget.getPlotItem().getAxis("bottom")._tickLevels is None
    drifted.show_drift("56Fe")
    drifted.show_standard(next(iter(drifted.standards)), "56Fe")
    assert drifted.normalize_check.currentText() != VIEW


def test_without_a_repeated_standard(drifted):
    for path in list(drifted.standards)[4::2]:
        drifted.fits.toggle("56Fe", list(drifted.standards).index(path))
    drifted.show_drift("56Fe")
    assert "no standard was measured more than once" in drifted.count_vs_time_widget.getPlotItem().titleLabel.text


def test_a_mean_in_steps():
    time, mean = running_mean(np.arange(10.0), np.arange(10.0), 5)
    assert time.tolist() == mean.tolist() == [0.5, 2.5, 4.5, 6.5, 8.5]
    assert len(running_mean(np.arange(3.0), np.arange(3.0), 40)[0]) == 3


def test_the_checks_say_the_same_as_the_message(drifted):
    """A standard that is left out in the message changes the number of warnings on the button."""
    drifted.drift_action.toggle()
    path = next(path for path, standard in drifted.standards.items() if standard.name == "Fe 10 ppb")
    drifted.standards[path].signals = drifted.standards[path].signals * 0.6
    drifted.calculate_calibration()
    (row,) = drifted._check()
    assert row["linearity"]["flag"] and row["linearity"]["at_x"] == 10
    before = drifted.checks_action.text()
    drifted.leave_out(["56Fe"], path, True)
    (row,) = drifted._check()
    assert not row["linearity"]["flag"] and drifted.checks_action.text() != before
