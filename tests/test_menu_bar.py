"""The menus of the main window: every command does something, and nothing while the app is busy."""
from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QMessageBox

from ui import session
from ui.busy_lock import busy
from ui.menu_bar import MENUS

OPENS = {
    "Import Data": "Select Data Source", "Save Project": "Save Project",
    "Save Project As…": "Save Project As", "Load Project": "Load Project", "Export": "Warning",
    "Isobaric Correction": "Isobaric Correction", "Add/Edit Element PT": "No Data Loaded",
    "Isotope Masses": "Isotope Masses",
    "Mass Fraction Calculator": "No Elements Selected", "Sensitivity": "Ionic Calibration Analysis",
    "Dilution Factor": "No Samples", "Settings…": "Settings", "Results": "No Data",
    "Show Application Log": "IsotopeTrack — ", "Welcome Screen": "Welcome",
    "User Guide": "IsotopeTrack — User Guide", "Detection Methods": "Detection Methods - IsotopeTrack",
    "Equations": "Equations – IsotopeTrack", "Report a Bug…": "Report a Bug",
    "About IsotopeTrack": "About IsotopeTrack",
}
"""The window or message that each command opens while there is no data."""


@pytest.fixture
def window():
    from ui.main_window import MainWindow
    QApplication.instance() or QApplication([])
    window = MainWindow()
    window.show()
    QApplication.processEvents()
    yield window
    window.unsaved_changes = False
    window.close()


@pytest.fixture
def opened(monkeypatch):
    """Notes the titles of the dialogs and messages that a command opens, and closes them."""
    titles = []
    for name in ("warning", "information", "question", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: titles.append(a[1])))
    for name in ("getOpenFileName", "getSaveFileName"):
        monkeypatch.setattr(QFileDialog, name,
                            staticmethod(lambda *a, **k: (titles.append(a[1]), ("", ""))[1]))
    monkeypatch.setattr(QDialog, "exec", lambda dialog: (titles.append(dialog.windowTitle()), 0)[1])
    return titles


def new_windows(before):
    return [w for w in QApplication.topLevelWidgets() if w.isVisible() and w not in before]


@pytest.mark.parametrize("name", OPENS)
def test_every_command_opens_what_it_says(window, opened, name, no_errors):
    before = [w for w in QApplication.topLevelWidgets() if w.isVisible()]
    window.menus.commands[name].trigger()
    QApplication.processEvents()
    for shown in new_windows(before):
        opened.append(shown.windowTitle())
        shown.close()
    assert [title for title in opened if title.startswith(OPENS[name])]


def test_no_command_is_left_out_of_the_test():
    names = [entry[0] for _icon, entries in MENUS.values() for entry in entries if entry]
    tested_elsewhere = {"New Window", "Exit", "Undo", "Redo", "Toggle Sidebar", "Check for Updates…",
                        "Check the Signals"}
    assert len(names) == len(set(names)) and set(names) == set(OPENS) | tested_elsewhere


def test_new_window_and_toggle_sidebar(window):
    window.menus.commands["Toggle Sidebar"].trigger()
    assert not window.sidebar.is_open
    window.menus.commands["Toggle Sidebar"].trigger()
    window.menus.commands["New Window"].trigger()
    other = session.main_windows()[-1]
    assert other is not window and other.isVisible()
    other.close()


def test_check_for_updates(window, monkeypatch):
    asked = []
    monkeypatch.setattr(window._update_checker, "check", lambda silent: asked.append(silent))
    window.menus.commands["Check for Updates…"].trigger()
    assert asked == [False]


def test_undo_and_redo_can_be_chosen_when_there_is_something(window):
    undo, redo = (window.menus.commands[name] for name in ("Undo", "Redo"))
    assert not undo.isEnabled() and not redo.isEnabled()
    window._undo_manager.stop()
    window.data_by_sample["A"] = {}
    for dilution in (1.0, 5.0):
        window.set_sample_dilution("A", dilution)
        window._undo_manager._maybe_record()
    assert undo.isEnabled() and not redo.isEnabled()
    undo.trigger()
    assert window.get_sample_dilution("A") == 1.0
    assert not undo.isEnabled() and redo.isEnabled()
    redo.trigger()
    assert window.get_sample_dilution("A") == 5.0


def test_nothing_happens_while_the_app_is_busy(window, opened):
    with busy(window, "Working"):
        for name in ("Settings…", "Load Project", "Toggle Sidebar", "Exit"):
            window.menus.commands[name].trigger()
    assert opened == [] and window.sidebar.is_open and window.isVisible()


def test_escape_and_f11_leave_the_full_screen(window):
    for key in (Qt.Key.Key_Escape, Qt.Key.Key_F11):
        window.showFullScreen()
        QTest.keyClick(window, key)
        assert not window.isFullScreen() and "fullscreen" in window.status_label.text()
        window.set_status("")
