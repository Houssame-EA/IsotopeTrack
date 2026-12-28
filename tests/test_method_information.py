"""Attenuation and spray chamber temperature in the Method Information window of a Nu run."""

import copy

import numpy as np
import pytest
from nu_run import METHOD, add_settings, write_run
from PySide6.QtWidgets import QApplication, QLabel

from loading.nu_blanking import method_blanking, read_nu_blanking
from loading.nu_method import read_nu_method
from loading.nu_tuning import read_nu_tuning
from loading.vitesse_loading import read_run_info, run_attenuation
from tools.info_file import (
    FileInfoDialog,
    ParamRow,
    StatusRow,
    SummaryBar,
    attenuation_text,
)

def segments(*values):
    """Run information with one segment for each attenuation, None leaves it out."""
    period = {"AcquisitionPeriodNs": 25550.0, "AcquisitionTriggerDelayNs": 7650.0}
    return {"NumAccumulations1": 8, "NumAccumulations2": 1, "SegmentInfo": [
        {"Num": n, **period, **({} if value is None else {"Attenuation": value})}
        for n, value in enumerate(values, 1)]}


def show(run_info, tuning=None, method=None, blanking=None):
    """Open the window and return it with ``{label: value}`` of its rows."""
    QApplication.instance() or QApplication([])
    dialog = FileInfoDialog("run", run_info, method, np.arange(100) * 2e-4,
                            [55.9, 106.9], None, tuning, blanking)
    rows = {}
    for row in dialog.findChildren(ParamRow) + dialog.findChildren(StatusRow):
        label, *value = [part.text() for part in row.findChildren(QLabel)]
        rows[label.strip()] = " ".join(value)
    return dialog, rows


@pytest.mark.parametrize("run_info, values, text", [
    (segments(1), [1.0], "×1"),
    (segments(1000), [1000.0], "×1000"),
    (segments(35, 35), [35.0, 35.0], "×35"),
    (segments(1, 1000), [1.0, 1000.0], "×1 / ×1000"),
    (segments(None), [], ""),
    ({"DwellTimeMs": 0.1}, [], ""),
    (None, [], ""),
])
def test_attenuation_of_a_run(run_info, values, text):
    """One value per segment, shown once when they agree, nothing when it is unknown."""
    assert run_attenuation(run_info) == values
    assert attenuation_text(run_info) == text


def test_a_run_folder_shows_both(tmp_path):
    """Read from the files of a run: ``run.info`` and ``Snapshot.tuning``."""
    folder = write_run(tmp_path, "S1")
    add_settings(folder)
    info = read_run_info(folder)
    info["SegmentInfo"][0]["Attenuation"] = 1000
    dialog, rows = show(info, read_nu_tuning(folder))
    assert rows["Ion Beam Attenuation"] == "×1000"
    assert rows["Spray chamber temperature (set)"] == "4.96 °C"
    assert rows["Spray chamber cooling"] == "● Enabled"
    summary = [label.text() for label in dialog.findChild(SummaryBar).findChildren(QLabel)]
    assert "×1000" in summary and "Attenuation" in summary
    assert any(label.text().endswith("this run: ×1000") for label in dialog.findChildren(QLabel))


def test_a_run_without_them_shows_no_empty_rows():
    """Older runs and other instruments do not say, so there is no row for it."""
    dialog, rows = show(segments(None), {"peripump_speed": 48.0})
    assert rows["Peristaltic pump speed"] == "48"
    assert not [label for label in rows if "ttenuation" in label or "Spray" in label]
    summary = [label.text() for label in dialog.findChild(SummaryBar).findChildren(QLabel)]
    assert "Attenuation" not in summary


def test_each_segment_has_its_own():
    """A run that switches the attenuator lists it for every segment."""
    _dialog, rows = show(segments(1, 35))
    assert rows["Ion Beam Attenuation"] == "×1 / ×35"
    assert (rows["Seg 1 — Attenuation"], rows["Seg 2 — Attenuation"]) == ("×1", "×35")


def test_the_method_of_the_run_is_shown(tmp_path):
    """The method file gives the period in clock ticks; it is shown as a time."""
    folder = write_run(tmp_path, "S1")
    add_settings(folder)
    dialog, rows = show(read_run_info(folder), None, read_nu_method(folder),
                        read_nu_blanking(folder))
    assert "20.0 – 239.0" in [label.text() for label in dialog.findChildren(QLabel)]
    assert rows["Acquisition Count"] == "2,400,000"
    assert (rows["Acquisition Period"], rows["Clock Tick"]) == ("25.55 µs", "1.25 ns")
    assert (rows["Cell Entrance"], rows["Bias Voltage"]) == ("-30.0 V", "-25.0 V")
    assert (rows["Blanker"], rows["Status"]) == ("1", "● Enabled")
    assert rows["Range 1"] == "45.0 – 50.0 amu"


@pytest.mark.parametrize("missing", ["HexapoleConfig", "QuadrupoleConfig", "AutoBlankingConfig",
                                     "SkipMassRanges", "StartMass", "AcquisitionPeriod"])
def test_a_method_without_some_settings(missing):
    """They get no row, and the cards after the method are still there."""
    method = copy.deepcopy(METHOD)
    del method["Segments"][0][missing]
    dialog, rows = show(segments(1), {"peripump_speed": 48.0}, method)
    assert rows["Peristaltic pump speed"] == "48" and rows["Acquisition Count"] == "2,400,000"
    assert not [label for label in dialog.findChildren(QLabel) if label.text().startswith("Error")]


def test_autoblanking_that_was_not_saved(tmp_path):
    """An older project knows the windows of the method only, and says so."""
    folder = write_run(tmp_path, "S1")
    add_settings(folder)
    info = read_run_info(folder)
    _dialog, rows = show(info, None, None, method_blanking(info))
    assert rows["Events"] == "Not saved in this project"
    _dialog, rows = show(info, None, None, {**method_blanking(info), "auto": []})
    assert rows["Events"] == "No autoblanking"
