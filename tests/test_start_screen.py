"""The start screen stays only as long as the main window needs to get ready."""
from __future__ import annotations

import threading
import time

import pytest
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtGui import QFileOpenEvent
from PySide6.QtWidgets import QApplication, QWidget

from tools import progressive_main_window, splash_screen
from tools.cli_utils import get_argument_parser
from tools.mass_fraction_utils import CompoundDatabase
from tools.splash_screen import SplashCoordinator, SplashScreen, wait_for
from ui.application import IsotopeTrackApplication


class Window(QWidget):
    """Stands in for the main window."""

    def __init__(self):
        super().__init__()
        self.compound_db = self
        self.asked, self.go_on = threading.Event(), threading.Event()

    def auto_load_csv(self):
        self.asked.set()
        self.go_on.wait(20)


@pytest.fixture
def started(monkeypatch):
    """Starts the app with a main window of a class, and waits until the start screen is gone."""
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(progressive_main_window.sys, "argv", ["Run.py"])
    made = []

    def start(window_class):
        monkeypatch.setattr(progressive_main_window, "MainWindow", window_class)
        coordinator = SplashCoordinator(main_window_class=window_class, cli_parser=get_argument_parser())
        made.append(coordinator)
        loop = QEventLoop()
        coordinator.splash.finished.connect(lambda: QTimer.singleShot(0, loop.quit))
        QTimer.singleShot(10_000, loop.quit)
        begin = time.perf_counter()
        coordinator.start()
        loop.exec()
        return coordinator, time.perf_counter() - begin

    yield start
    for coordinator in made:
        coordinator.splash.close()
        if coordinator.main_window is not None:
            coordinator.main_window.go_on.set()
            coordinator.main_window.close()


def test_it_keeps_moving_while_the_libraries_load():
    drawn, there = [], threading.Event()

    def draw():
        drawn.append(threading.current_thread())
        if len(drawn) == 5:
            there.set()

    assert wait_for(lambda: there.wait(20) and threading.current_thread(), draw) is not drawn[0]
    assert len(drawn) >= 5 and set(drawn) == {threading.current_thread()}


def test_an_error_while_loading_is_not_lost():
    with pytest.raises(ZeroDivisionError):
        wait_for(lambda: 1 / 0, lambda: None)


def test_a_project_from_the_finder_waits_for_the_first_window():
    """macOS can send it while the libraries are loading."""
    QApplication.instance() or QApplication([])

    class App:
        """Only what the methods read."""

        _dispatch_open = IsotopeTrackApplication._dispatch_open

        def __init__(self):
            self.main_windows, self._pending_open_files = [], []

    app, opened = App(), []
    assert IsotopeTrackApplication.event(app, QFileOpenEvent("a.itproj"))
    assert app._pending_open_files == ["a.itproj"]
    window = Window()
    window.load_project = lambda filepath: opened.append(filepath)
    app.main_windows = [window]
    IsotopeTrackApplication.flush_pending_opens(app)
    assert opened == ["a.itproj"] and app._pending_open_files == []


def test_it_does_not_wait_when_everything_is_ready(started):
    """The mass fractions are still loading when the main window is there."""
    coordinator, seconds = started(Window)
    window = coordinator.main_window
    assert window.isVisible() and not coordinator.splash.isVisible()
    assert window.asked.wait(20) and not window.go_on.is_set()
    assert seconds < 1


def test_a_dialog_waits_for_mass_fractions_that_are_still_loading(monkeypatch):
    database, read = CompoundDatabase(), []

    def slow(path):
        read.append(path)
        time.sleep(0.1)
        database.is_loaded = True
        return True

    monkeypatch.setattr(database, "_read_csv", slow)
    first = threading.Thread(target=database.load_csv, args=("a",))
    first.start()
    while not read:
        time.sleep(0.001)
    assert database.load_csv("b") and database.is_loaded
    first.join()
    assert read == ["a"]


def test_there_is_always_a_window_on_the_screen(started, monkeypatch):
    """Without one, Qt may think that the user closed the last window, and end the app."""
    seen, whole = [], SplashScreen.closeEvent

    def closing(self, event):
        seen.append(any(isinstance(window, Window) and window.isVisible() for window in QApplication.topLevelWidgets()))
        whole(self, event)

    monkeypatch.setattr(SplashScreen, "closeEvent", closing)
    started(Window)
    assert seen and all(seen)


def test_the_name_is_there_from_the_first_moment():
    QApplication.instance() or QApplication([])
    splash = SplashScreen()
    splash.show()
    shown = [label.text() for label in (splash.app_label, splash.version_label)
             if label.isVisible() and label.graphicsEffect() is None]
    splash.close()
    assert shown[0] == "IsotopeTrack" and shown[1].startswith("Version")


def test_the_app_ends_when_the_main_window_cannot_be_built(started, monkeypatch):
    class Broken(Window):
        def __init__(self):
            raise RuntimeError("no")

    ended = []
    monkeypatch.setattr(splash_screen.QApplication, "quit", lambda *_: ended.append(True))
    coordinator, _ = started(Broken)
    assert ended and coordinator.main_window is None
