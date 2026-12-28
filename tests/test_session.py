"""How main windows begin and end: closing one or all of them, and a session that crashed."""
from __future__ import annotations

import os
import shutil

import pytest
from nu_run import write_run
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from save_export import autosave
from save_export.autosave import AutosaveManager
from tools import welcome
from ui import session

SAVE, DISCARD, CANCEL = (getattr(QMessageBox.StandardButton, name) for name in ("Save", "Discard", "Cancel"))


@pytest.fixture
def make_window(monkeypatch, tmp_path):
    """Makes main windows whose recovery files are in a folder of the test."""
    from ui.main_window import MainWindow
    app = QApplication.instance() or QApplication([])
    folder = tmp_path / "recovery"
    folder.mkdir()
    monkeypatch.setattr(autosave, "recovery_dir", lambda: folder)
    monkeypatch.setattr(app, "main_windows", [], raising=False)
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


@pytest.fixture
def quits(monkeypatch):
    """How often the app was told to quit, which it does not do in a test."""
    calls = []
    monkeypatch.setattr(QApplication, "quit", staticmethod(lambda: calls.append(True)))
    return calls


@pytest.fixture
def answer(monkeypatch):
    """Answers the question about unsaved changes, and notes which windows asked it."""
    asked = []

    def give(button):
        monkeypatch.setattr(QMessageBox, "question",
                            staticmethod(lambda parent, *_: (asked.append(parent), button)[1]))
        return asked

    return give


def test_closing_all_windows_closes_every_one_of_them(make_window, quits):
    """Every second window was passed over, because the list became shorter on the way."""
    windows = [make_window() for _ in range(4)]
    session.close_all(windows[0])
    assert not any(window.isVisible() for window in windows)
    assert session.main_windows() == [] and quits


def test_one_window_that_stays_open_keeps_the_app_and_the_others(make_window, quits, answer):
    """The windows after it were asked as well, and it was asked a second time."""
    first, second, third = windows = [make_window() for _ in range(3)]
    for window in windows:
        window.unsaved_changes = True
    asked = answer(CANCEL)
    session.close_all(first)
    assert asked == [first] and session.main_windows() == windows and not quits
    first.unsaved_changes = False
    session.close_all(third)
    assert asked == [first, second]
    assert session.main_windows() == [second, third] and not quits


@pytest.mark.parametrize("button, saved, closes", [
    (SAVE, True, True), (SAVE, False, False), (DISCARD, None, True), (CANCEL, None, False)])
def test_unsaved_changes_are_offered_before_closing(
        make_window, quits, answer, monkeypatch, button, saved, closes):
    window = make_window()
    window.unsaved_changes = True
    asked, saves = answer(button), []
    monkeypatch.setattr(window.project_manager, "save_project",
                        lambda blocking: (saves.append(blocking), saved)[1])
    assert window.close() is closes
    assert asked == [window] and saves == ([True] if button == SAVE else [])
    assert (window in session.main_windows()) is not closes


def test_closing_a_window_again_does_nothing(make_window, quits, answer, no_errors):
    """It asked about the changes once more, and failed to stop what was stopped."""
    window = make_window()
    window.unsaved_changes = True
    asked = answer(DISCARD)
    assert window.close() and window.close()
    assert asked == [window] and quits == [True]


@pytest.fixture
def crashed(make_window, tmp_path):
    """The copy that autosave kept of a session that crashed."""
    window = make_window()
    window.import_samples([write_run(tmp_path, name, every=60) for name in "AB"])
    window.isotope_chooser.table.hide()
    window.handle_isotopes_selected({"Fe": [55.93494]})
    window._autosave._write(window._autosave._fingerprint())
    while window._autosave._writing:
        QApplication.processEvents()
    kept = autosave.recovery_dir() / "recovery_W9_999999999.itproj"
    for path in (window._autosave._heavy_path(), window._autosave._light_path()):
        shutil.move(path, kept.with_suffix(path.suffix))
    return kept


def copies():
    return sorted(path.name for path in autosave.recovery_dir().iterdir())


def test_a_recovered_session_is_saved_where_the_user_wants(make_window, crashed, tmp_path, monkeypatch):
    """It was saved in the folder of autosave without asking, and offered as a crashed session again."""
    assert [path for path, _ in AutosaveManager.find_recovery_files()] == [crashed]
    window = make_window()
    recent = []
    monkeypatch.setattr("ui.main_window.add_recent_project", recent.append)
    window.home_panel._do_recover()
    assert list(window.data_by_sample) == ["A", "B"]
    assert window.unsaved_changes and window._project_filepath is None
    assert "Unnamed" in window.windowTitle() and recent == []

    target = tmp_path / "mine.itproj"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(target), "")))
    assert window.project_manager.save_project(blocking=True)
    assert target.exists() and window._project_filepath == str(target) and recent == [str(target)]
    assert copies() == [] and AutosaveManager.find_recovery_files() == []


def test_the_copy_of_a_session_is_kept_until_it_is_saved(make_window, crashed):
    """It was deleted at once, so nothing was left when the app crashed again."""
    window = make_window()
    assert session.recover(window, crashed)
    own = f"recovery_{window.window_id}_{os.getpid()}"
    assert copies() == [f"{own}.itproj", f"{own}.light"]
    window.unsaved_changes = False
    window.close()
    assert copies() == []


@pytest.mark.parametrize("button, kept", [("No", True), ("Yes", False)])
def test_a_copy_that_cannot_be_read(make_window, answer, monkeypatch, button, kept):
    """The user was told that the session was recovered, and the copy was deleted."""
    broken = autosave.recovery_dir() / "recovery_W9_999999999.itproj"
    broken.write_bytes(b"no project")
    window, shown = make_window(), []
    assert window.home_panel._recover_btn.isVisible()
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a: shown.append(a[1])))
    asked = answer(getattr(QMessageBox.StandardButton, button))
    assert not session.recover(window, broken)
    assert shown == ["Load Error"] and asked == [window]
    assert broken.exists() is kept and window.home_panel._recover_btn.isVisible() is kept
    assert not window.unsaved_changes and window.data_by_sample == {}


def test_a_session_that_is_open_is_not_offered(make_window, crashed, monkeypatch):
    """On Windows a second window offered the session of the first one."""
    monkeypatch.setattr(autosave.os, "name", "nt")
    open_now = crashed.with_name(f"recovery_W1_{os.getpid()}.itproj")
    shutil.copy(crashed, open_now)
    assert [path for path, _ in AutosaveManager.find_recovery_files()] == [crashed]


def test_the_home_panel_is_only_there_without_samples(make_window, tmp_path, monkeypatch):
    window = make_window()
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a: QMessageBox.StandardButton.Yes))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a: None))
    assert window.home_panel.isVisible() and window.home_panel.size() == window.plot_widget.size()
    window.import_samples([write_run(tmp_path, "A")])
    window.isotope_chooser.table.hide()
    assert not window.home_panel.isVisible()
    window.sample_table.remove_all()
    assert window.home_panel.isVisible()


def test_the_welcome_window_only_shows_when_it_is_wanted(make_window, monkeypatch):
    window = make_window()
    monkeypatch.setattr(welcome, "should_show_on_startup", lambda: False)
    session._greet(window)
    assert not hasattr(window, "_welcome_dialog")
    monkeypatch.setattr(welcome, "should_show_on_startup", lambda: True)
    session._greet(window)
    assert window._welcome_dialog.isVisible()
    window._welcome_dialog.close()
