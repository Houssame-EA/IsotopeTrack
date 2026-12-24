"""Attenuation and spray chamber temperature in the Method Information window of a Nu run."""

import json

import numpy as np
import pytest
from nu_run import write_run
from PySide6.QtWidgets import QApplication, QLabel

from loading.nu_tuning import read_nu_tuning
from loading.vitesse_loading import run_attenuation
from tools.info_file import (
    FileInfoDialog,
    ParamRow,
    StatusRow,
    SummaryBar,
    attenuation_text,
)

TUNING = """<?xml version="1.0" encoding="utf-8"?>
<TuningSettings><RegisterValues>
<Register AliasOrName="peripump_speed" Value="48" />
<Register AliasOrName="peltier_targettemp" Value="4.9638671875" />
<Register AliasOrName="peltier_regulate" Value="1" />
<Register AliasOrName="attenuator_vlens3a1" Value="-1.13" />
</RegisterValues></TuningSettings>"""


def segments(*values):
    """Run information with one segment for each attenuation, None leaves it out."""
    period = {"AcquisitionPeriodNs": 25550.0, "AcquisitionTriggerDelayNs": 7650.0}
    return {"NumAccumulations1": 8, "NumAccumulations2": 1, "SegmentInfo": [
        {"Num": n, **period, **({} if value is None else {"Attenuation": value})}
        for n, value in enumerate(values, 1)]}


def show(run_info, tuning=None):
    """Open the window and return it with ``{label: value}`` of its rows."""
    QApplication.instance() or QApplication([])
    dialog = FileInfoDialog("run", run_info, None, np.arange(100) * 2e-4,
                            [55.9, 106.9], None, tuning)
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
    folder = tmp_path / "S1"
    write_run(tmp_path, "S1")
    info = json.loads((folder / "run.info").read_text())
    info["SegmentInfo"][0]["Attenuation"] = 1000
    (folder / "Snapshot.tuning").write_text(TUNING)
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
