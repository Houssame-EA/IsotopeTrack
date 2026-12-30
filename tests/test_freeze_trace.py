"""A frozen app leaves a file or a line in the log that says why."""

import logging
import time

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QDialog, QMainWindow, QWidget

from utils import freeze_trace


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def watch(qapp, tmp_path):
    yield freeze_trace.start(tmp_path, limit=0.4, beat=50)
    freeze_trace.stop()


def _spin(app, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.005)


def _stuck_in_a_loop(seconds):
    time.sleep(seconds)


def test_code_that_is_stuck_is_written_down(qapp, watch, tmp_path, caplog):
    _spin(qapp, 0.2)
    with caplog.at_level(logging.INFO, "IsotopeTrack.freeze_trace"):
        _stuck_in_a_loop(1.0)
        _spin(qapp, 0.2)
    freeze_trace.stop()
    [path] = tmp_path.glob("isotope_track_freeze_*.txt")
    assert "_stuck_in_a_loop" in path.read_text(encoding="utf-8")
    assert "did not answer for 1 s" in caplog.text


def test_an_app_that_answers_leaves_nothing(qapp, watch, tmp_path):
    _spin(qapp, 1.0)
    freeze_trace.stop()
    assert not list(tmp_path.iterdir())


def test_the_window_that_locks_the_app_is_in_the_log(qapp, watch, caplog):
    dialog = QDialog()
    dialog.setWindowTitle("Hidden one")
    QTimer.singleShot(300, dialog.reject)
    with caplog.at_level(logging.INFO, "IsotopeTrack.freeze_trace"):
        dialog.exec()
        _spin(qapp, 0.2)
    lines = [r.getMessage() for r in caplog.records]
    assert sum("QDialog 'Hidden one' locks the other windows" in line for line in lines) == 1
    assert lines[-1] == "No window locks the app any more"


def test_a_middle_with_a_window_of_its_own_is_told_once(qapp, watch, caplog, monkeypatch):
    window = QMainWindow()
    window.setCentralWidget(QWidget())
    window.show()
    monkeypatch.setattr(qapp, "main_windows", [window], raising=False)
    with caplog.at_level(logging.INFO, "IsotopeTrack.freeze_trace"):
        _spin(qapp, 0.2)
        assert "window of its own" not in caplog.text
        window.centralWidget().winId()
        _spin(qapp, 0.3)
    assert caplog.text.count("window of its own") == 1
    window.close()


def test_a_folder_that_cannot_be_written_is_no_problem(qapp, tmp_path):
    assert freeze_trace.start(tmp_path / "missing") is None
