"""The app ignores clicks and keys while it works, and shows a "please wait" card."""

from __future__ import annotations

import time

import pytest
from PySide6.QtCore import QEvent, QObject, QPointF, Qt, QThread
from PySide6.QtGui import QAction, QMouseEvent, QRegion
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QWidget,
)

from ui import busy_lock
from ui.busy_lock import (
    WaitCover,
    busy,
    busy_until_done,
    busy_while,
    finished,
    is_busy,
    unless_busy,
)


class Window(QMainWindow):
    """A small main window with the widgets the lock reads."""

    def __init__(self):
        super().__init__()
        self.resize(800, 500)
        body = QWidget()
        self.setCentralWidget(body)
        self.button = QPushButton("Import", body)
        self.button.setGeometry(20, 20, 100, 30)
        self.field = QLineEdit(body)
        self.field.setGeometry(20, 80, 200, 30)
        self.status_label = QLabel("Loading sample 3", body)
        self.progress_bar = QProgressBar(body)
        self.progress_bar.setValue(40)
        self.unsaved_changes = True
        self.clicks = 0
        self.button.clicked.connect(self._clicked)
        self.show()

    def _clicked(self):
        self.clicks += 1


@pytest.fixture
def window():
    """A window registered as a main window of the app, and never a lock left behind."""
    app = QApplication.instance() or QApplication([])
    before = getattr(app, 'main_windows', None)
    win = Window()
    app.main_windows = [win]
    app.processEvents()
    yield win
    assert not is_busy()
    app.main_windows = before or []
    if busy_lock._alive(win):
        win.deleteLater()


def click(win):
    """Click the button the way a mouse does, through the native window."""
    QTest.mouseClick(win.windowHandle(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     win.button.mapTo(win, win.button.rect().center()))


def press_event(kind, button):
    """A mouse event for the middle of a button."""
    middle = QPointF(button.rect().center())
    held = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else Qt.MouseButton.LeftButton
    return QMouseEvent(kind, middle, button.mapToGlobal(middle), Qt.MouseButton.LeftButton,
                       held, Qt.KeyboardModifier.NoModifier)


def cards(win):
    """The covers on a window."""
    return [c for c in win.findChildren(WaitCover) if c.isVisible()]


def wait_until(condition, seconds=5.0):
    """Handle events until *condition* holds."""
    end = time.monotonic() + seconds
    while not condition() and time.monotonic() < end:
        QTest.qWait(10)
    assert condition()


def test_clicks_and_keys_do_nothing_while_busy(window):
    """Mouse and keyboard are ignored during the work and work again after it."""
    window.field.setFocus()
    with busy(window, "Opening project"):
        click(window)
        QTest.mouseClick(window.button, Qt.MouseButton.LeftButton)
        QTest.keyClicks(window.field, "abc")
        window.button.setFocus()
        QTest.keyClick(window.windowHandle(), Qt.Key.Key_Space)
    assert window.clicks == 0 and window.field.text() == ""
    click(window)
    QTest.keyClicks(window.field, "abc")
    assert window.clicks == 1 and window.field.text() == "abc"


def test_clicks_made_in_a_frozen_moment_are_dropped(window):
    """Clicks that waited in the queue until the work ended do not run afterwards."""
    with busy(window, "Opening project"):
        for kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
            QApplication.postEvent(window.button, press_event(kind, window.button))
    QApplication.processEvents()
    assert window.clicks == 0


def test_shortcuts_and_menu_commands_do_nothing_while_busy(window):
    """A shortcut is dropped, and so is a command of the system menu bar."""
    runs = []
    action = QAction("Import", window)
    action.setShortcut("Ctrl+I")
    action.triggered.connect(unless_busy(lambda: runs.append(1)))
    window.addAction(action)
    window.activateWindow()
    with busy(window, "Opening project"):
        QTest.keyClick(window.windowHandle(), Qt.Key.Key_I, Qt.KeyboardModifier.ControlModifier)
        action.trigger()
    assert runs == []
    QTest.keyClick(window.windowHandle(), Qt.Key.Key_I, Qt.KeyboardModifier.ControlModifier)
    action.trigger()
    assert runs == [1, 1]


def test_a_question_of_the_job_still_answers(window):
    """A dialog the work opens takes clicks, the window behind it does not."""
    with busy(window, "Importing samples"):
        box = QMessageBox(QMessageBox.Icon.Question, "Files", "Replace?",
                          QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, window)
        box.setWindowModality(Qt.WindowModality.WindowModal)
        box.show()
        QApplication.processEvents()
        QTest.mouseClick(window.button, Qt.MouseButton.LeftButton)
        QTest.mouseClick(box.button(QMessageBox.StandardButton.Yes), Qt.MouseButton.LeftButton)
        assert box.result() == QMessageBox.StandardButton.Yes
    assert window.clicks == 0


def test_the_card_follows_the_window(window):
    """Title, text, percent and size come from the window that works.

    What the status bar still says from the work before is not shown.
    """
    with busy(window, "Opening project"):
        card, = cards(window)
        assert (card.title.text(), card.bar.text(), card.bar.value()) == ("Opening project", "0%", 0)
        assert card.detail.text() == ""
        window.progress_bar.setValue(75)
        window.status_label.setText("Loading\nparticles")
        window.resize(900, 640)
        wait_until(lambda: card.detail.text() != "")
        assert card.bar.text() == "75%"
        assert card.detail.text() == "Loading particles"
        assert card.size() == window.size()
        assert card.geometry().contains(card.card.geometry())
    assert cards(window) == []


class _FirstPaint(QObject):
    """Notes which part of each widget is painted the first time."""

    def __init__(self):
        super().__init__()
        self.regions = {}
        QApplication.instance().installEventFilter(self)

    def eventFilter(self, obj, event):
        """Look at the paint events."""
        if event.type() == QEvent.Type.Paint:
            self.regions.setdefault(obj, event.region())
        return False


@pytest.mark.parametrize("delay", [0, 0.05])
def test_the_card_is_painted_as_a_whole(window, delay):
    """The title and the bar never show up alone, without the card around them."""
    first = _FirstPaint()
    with busy(window, "Detecting particles", delay=delay):
        time.sleep(delay)
        busy_lock.busy_lock()._refresh()
        window.progress_bar.setValue(30)
        QApplication.processEvents()
        cover, = cards(window)
        for part in (cover, cover.card, cover.title, cover.bar):
            assert first.regions[part] == QRegion(part.rect())


def test_the_first_text_of_a_job(window):
    """The card says what the job does from the start, until the window says more."""
    with busy(window, "Detecting particles", text="Processing 3 elements"):
        card, = cards(window)
        assert card.detail.text() == "Processing 3 elements"
        window.status_label.setText("Processed 1 of 3 elements")
        wait_until(lambda: card.detail.text() == "Processed 1 of 3 elements")


def test_a_job_that_cannot_say_how_far_it_is_has_no_bar(window):
    """Also when the bar of the window moves for something else."""
    with busy(window, "Reading the spectrum", percent=False):
        card, = cards(window)
        assert not card.bar.isVisible() and window.progress_bar.value() == 40
        window.progress_bar.setValue(60)
        busy_lock.busy_lock()._refresh()
        assert not card.bar.isVisible()


def test_both_bars_always_show_the_same(window):
    """The card moves with the bar of the window at once, also when a second job starts."""
    window.progress_bar.setValue(100)
    with busy(window, "Importing samples"):
        card, = cards(window)
        shown = []
        for value in (0, 7, 33, 100, 20):
            window.progress_bar.setValue(value)
            shown.append(card.bar.value())
        assert shown == [0, 7, 33, 100, 20]
        with busy(window, "Loading elements"):
            assert card.bar.value() == window.progress_bar.value() == 20
        assert (card.bar.height(), card.bar.isTextVisible()) == (16, True)
    with busy(window, "Loading elements"):
        assert cards(window)[0].bar.value() == window.progress_bar.value() == 0
    window.progress_bar.setValue(50)
    assert cards(window) == []


def test_a_short_job_shows_no_card(window):
    """The lock is there at once, the card only after the delay."""
    with busy(window, "Saving project", delay=0.2):
        assert is_busy() and cards(window) == []
        wait_until(lambda: len(cards(window)) == 1)
    with busy(window, "Saving project", delay=10):
        QTest.qWait(150)
        assert cards(window) == []


def test_jobs_inside_jobs_unlock_once(window):
    """The first job gives the title, and the lock opens with the last job."""
    with busy(window, "Importing samples"):
        with busy(window, "Loading elements"):
            assert cards(window)[0].title.text() == "Importing samples"
        assert is_busy() and len(cards(window)) == 1
    assert not is_busy()


def test_an_error_unlocks(window):
    """A job that fails does not leave the app locked."""
    with pytest.raises(ValueError), busy(window, "Opening project"):
        raise ValueError
    click(window)
    assert window.clicks == 1 and cards(window) == []


class _Sleeper(QThread):
    def __init__(self, seconds):
        super().__init__()
        self.seconds = seconds

    def run(self):
        """Take some time."""
        time.sleep(self.seconds)


def test_a_thread_job_unlocks_when_the_thread_ends(window):
    """No signal is needed, so a thread that fails cannot leave the app locked."""
    thread = _Sleeper(0.3)
    thread.start()
    busy_until_done(window, "Importing samples", thread)
    click(window)
    assert is_busy() and window.clicks == 0
    wait_until(lambda: not is_busy())
    assert not thread.isRunning() and cards(window) == []


def test_a_thread_job_can_end_early(window):
    """The caller can unlock as soon as it has the result."""
    thread = _Sleeper(0.2)
    thread.start()
    job = busy_until_done(window, "Saving project", thread)
    finished(job)
    assert not is_busy()
    finished(job)
    finished(None)
    thread.wait()


def test_other_windows_are_locked_too(window):
    """A second window is covered, and with its own progress dialog the owner is not."""
    other = Window()
    QApplication.processEvents()
    try:
        with busy(window, "Opening project"):
            click(other)
            assert len(cards(window)) == len(cards(other)) == 1
        with busy(window, "Reading calibration files", own_progress=True):
            assert cards(window) == [] and len(cards(other)) == 1
            assert not cards(other)[0].bar.isVisible()
        assert other.clicks == 0
    finally:
        other.close()
        other.deleteLater()


def test_a_busy_window_does_not_close(window):
    """The close button does nothing when the work cannot be stopped."""
    with busy(window, "Saving project"):
        window.windowHandle().close()
        QTest.qWait(50)
        assert window.isVisible()
    window.close()
    assert not window.isVisible()


@pytest.mark.parametrize("answer, stays", [("Keep Waiting", True), ("Close Window", False)])
def test_closing_while_a_project_opens_asks_first(window, monkeypatch, answer, stays):
    """The user can stop the work by closing the window, after a question."""
    asked = []

    def choose(box):
        asked.append(box.text())
        button, = [b for b in box.buttons() if b.text() == answer]
        button.click()

    monkeypatch.setattr(QMessageBox, "exec", choose)
    with busy(window, "Opening project", can_close=True):
        window.windowHandle().close()
        QTest.qWait(50)
        assert len(asked) == 1 and "Opening project" in asked[0]
        assert window.isVisible() is stays
        assert window.unsaved_changes is stays


def test_the_decorator_keeps_the_arguments(window):
    """A clicked signal with its extra value still fits a method without arguments."""

    class Panel(QWidget):
        """Two slots, as in the calibration windows."""

        def __init__(self):
            super().__init__()
            self.seen = []

        @busy_while("Calculating")
        def plain(self):
            """No argument."""
            self.seen.append(is_busy())
            return "done"

        @busy_while("Calculating")
        def with_one(self, value=None):
            """One optional argument."""
            self.seen.append(value)

    panel = Panel()
    button = QPushButton()
    button.clicked.connect(panel.plain)
    button.click()
    panel.with_one(3)
    panel.with_one(value=4)
    assert panel.seen == [True, 3, 4] and panel.plain() == "done"
    assert Panel.plain.__doc__ == "No argument."
    panel.deleteLater()


def test_work_without_a_window_is_not_locked():
    """Scripts and tests that pass no real window run as before."""
    with busy(None, "Opening project"):
        assert not is_busy()
    with busy(object(), "Opening project") as job:
        assert job is None


def test_windows_is_asked_not_to_ghost_the_window(monkeypatch):
    """The call is made on Windows only."""
    import ctypes
    import sys
    from types import SimpleNamespace
    calls = []
    user32 = SimpleNamespace(DisableProcessWindowsGhosting=lambda: calls.append(1))
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(user32=user32), raising=False)
    monkeypatch.setattr(sys, "platform", "darwin")
    busy_lock.keep_window_when_busy()
    assert calls == []
    monkeypatch.setattr(sys, "platform", "win32")
    busy_lock.keep_window_when_busy()
    assert calls == [1]
