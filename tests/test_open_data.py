"""The windows that ask what to import, and what to do when something is in the way."""
from __future__ import annotations

import pytest
from nu_run import write_run
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton, QRadioButton, QTextEdit, QWidget

from app.samples import other_masses
from ui import importing
from ui.dialogs import open_data


class Log:
    def __getattr__(self, name):
        return lambda *a, **k: None


class Window(QWidget):
    """The parts of the main window that these functions use."""

    user_action_logger = Log()

    def __init__(self):
        super().__init__()
        self.imported = []

    def import_samples(self, paths):
        self.imported.append(paths)


@pytest.fixture
def window():
    app = QApplication.instance() or QApplication([])
    win = Window()
    yield win
    win.deleteLater()
    app.processEvents()


def answer(button, look=lambda dialog: None):
    """Look at the next window that asks something, and click one of its buttons."""
    def click():
        dialog = QApplication.activeModalWidget()
        look(dialog)
        next(b for b in dialog.findChildren(QPushButton) if b.text() == button).click()

    QTimer.singleShot(0, click)


def test_what_kind_of_data(window):
    def choose(kind):
        def look(dialog):
            text = open_data.SOURCES[kind][0]
            next(b for b in dialog.findChildren(QRadioButton) if b.text() == text).setChecked(True)
        return look

    for kind in open_data.SOURCES:
        answer("Continue", choose(kind))
        assert open_data._choose_source(window) == kind
    answer("Cancel")
    assert open_data._choose_source(window) is None


def test_a_folder_with_runs_gives_all_of_them(window, tmp_path, monkeypatch):
    runs = [write_run(tmp_path, name) for name in "AB"]
    monkeypatch.setattr(open_data, "_choose_source", lambda window: "nu")
    monkeypatch.setattr(open_data, "_choose_folders", lambda window: [str(tmp_path)])
    assert open_data.choose_paths(window) == runs
    importing.choose_and_import(window)
    monkeypatch.setattr(open_data, "_choose_folders", lambda window: [])
    importing.choose_and_import(window)
    monkeypatch.setattr(open_data, "_choose_source", lambda window: None)
    importing.choose_and_import(window)
    assert window.imported == [runs]


def test_the_panel_of_macos(window, monkeypatch):
    """Everything that is not of the first kind opens in a new window."""
    def panel(parent, handlers, other_types):
        assert set(handlers) == {"nu", "csv", "tofwerk"}
        handlers["csv"](["a.csv"])
        other_types("nu", ["run"])
        return True

    elsewhere = []
    monkeypatch.setattr(importing, "run_native_import", panel)
    monkeypatch.setattr(importing, "_open_in_new_window", lambda window, paths: elsewhere.append(paths))
    importing.choose_and_import(window)
    assert window.imported == [["a.csv"]] and elsewhere == [["run"]]


@pytest.mark.parametrize("button, found", [
    ("Ignore and Add", "add"), ("Open in New Window", "window"), ("Cancel", None)])
def test_another_mass_range(window, button, found):
    texts = []
    answer(button, lambda box: texts.append(box.text()))
    assert open_data.ask_about_masses(window, other_masses([23.0, 197.0], [23.0, 60.0, 61.0])) == found
    assert "Loaded:  23.00 – 197.00 u  (2 masses)" in texts[0]
    assert "Common:  1/3 masses" in texts[0]


@pytest.mark.parametrize("button, found", [
    ("Retry", "retry"), ("Continue Without Them", "skip"), ("Cancel", None)])
def test_a_drive_is_gone(window, button, found):
    texts = []
    answer(button, lambda dialog: texts.append(dialog.findChild(QTextEdit).toPlainText()))
    assert open_data.ask_to_reconnect(window, {"Soil": "/Volumes/X/Soil"}) == found
    assert "Soil" in texts[0] and "/Volumes/X/Soil" in texts[0]


def test_what_was_not_read(window, monkeypatch):
    texts = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: texts.append(a[2]))
    open_data.show_not_read(window, [(f"/runs/{n}", ValueError("bad")) for n in range(14)])
    assert "• 11: bad\n… and 2 more" in texts[0] and "• 12" not in texts[0]
