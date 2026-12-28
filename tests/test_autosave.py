"""Automatic saving: what a session that ended unexpectedly gets back."""
from __future__ import annotations

import shutil

import numpy as np
import pytest
from nu_run import write_run
from PySide6.QtWidgets import QApplication

from save_export import autosave
from ui import session

FE, AU = {"Fe": [55.93494]}, {"Au": [196.96655]}


@pytest.fixture
def new_window(monkeypatch, tmp_path):
    """Makes main windows whose recovery files are in a folder of the test."""
    from ui.main_window import MainWindow
    app = QApplication.instance() or QApplication([])
    folder = tmp_path / "recovery"
    folder.mkdir()
    monkeypatch.setattr(autosave, "recovery_dir", lambda: folder)
    windows = []

    def make():
        windows.append(MainWindow())
        windows[-1].show()
        app.processEvents()
        return windows[-1]

    yield make
    for window in windows:
        window.unsaved_changes = False
        window.close()


def save(window):
    """Save the session now, and wait until that is done."""
    window._autosave._write(window._autosave._fingerprint())
    while window._autosave._writing:
        QApplication.processEvents()


def test_an_isotope_that_was_added_later_is_recovered(new_window, tmp_path):
    """It came back with its peaks, but without its signal and its settings."""
    window = new_window()
    window.import_samples([write_run(tmp_path, name, every=60) for name in "AB"])
    window.isotope_chooser.table.hide()
    window.handle_isotopes_selected(FE)
    save(window)
    window.handle_isotopes_selected({**FE, **AU})
    window.detect_particles()
    save(window)
    kept = tmp_path / "recovery_W9_1.itproj"
    for path in (window._autosave._heavy_path(), window._autosave._light_path()):
        shutil.copy(path, kept.with_suffix(path.suffix))

    again = new_window()
    assert session.recover(again, str(kept))
    assert {name: list(signals) for name, signals in again.data_by_sample.items()} == {
        name: ["56Fe", "197Au"] for name in "AB"}
    assert np.array_equal(again.data["197Au"], window.data["197Au"])
    assert again.parameters_table.row_of("197Au") == 1
    assert len(again.detected_peaks["197Au"]) == len(window.detected_peaks["197Au"]) > 10


def test_the_signals_are_only_written_again_when_they_change(new_window, tmp_path):
    window = new_window()
    window.import_samples([write_run(tmp_path, "A")])
    window.isotope_chooser.table.hide()
    window.handle_isotopes_selected(FE)
    save(window)
    written = window._autosave._heavy_path().stat().st_mtime_ns
    window.set_sample_dilution("A", 5.0)
    save(window)
    assert window._autosave._heavy_path().stat().st_mtime_ns == written
    window.data["56Fe"] = window.data["56Fe"] * 2
    save(window)
    assert window._autosave._heavy_path().stat().st_mtime_ns > written
