"""Ignore clicks and keys while the app works, and show a "please wait" card.

Long work such as opening a project handles window events now and then, so
the window keeps drawing. Without a lock those events also bring the user's
clicks to the buttons underneath, and a second import can start inside the
first one. While a job is running, :class:`BusyLock` throws away mouse,
keyboard, wheel, touch and drag events for every window of the app, including
the clicks that waited in the system's queue during a frozen moment. Every
large window shows a card with the name of the job and how far it is.

Only a dialog that the job itself opens, such as a question, an error message
or a progress dialog with a Cancel button, still answers.

Typical use::

    with busy(window, "Opening project"):
        ...

    @busy_while("Importing samples")
    def process_folders(self, paths): ...

The bar and the text of the card follow the window's own ``progress_bar`` and
``status_label``, so the job reports its progress as it always did.
"""

import functools
import inspect
import logging
import sys
import time
from contextlib import contextmanager

import shiboken6
from PySide6.QtCore import QEvent, QObject, Qt, QThread, QTimer
from PySide6.QtGui import QColor, QPainter, QWindow
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from tools.theme import theme

_itk_log = logging.getLogger("IsotopeTrack.ui.busy_lock")

NOTE = "Please wait. The window is locked until this is finished."
CARD_WIDTH = 480
REFRESH_MS = 80

INPUT_EVENTS = frozenset({
    QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease,
    QEvent.Type.MouseButtonDblClick, QEvent.Type.Wheel,
    QEvent.Type.KeyPress, QEvent.Type.KeyRelease,
    QEvent.Type.ShortcutOverride, QEvent.Type.Shortcut,
    QEvent.Type.ContextMenu, QEvent.Type.NativeGesture, QEvent.Type.Gesture,
    QEvent.Type.TouchBegin, QEvent.Type.TouchUpdate, QEvent.Type.TouchEnd,
    QEvent.Type.TabletPress, QEvent.Type.TabletRelease,
    QEvent.Type.DragEnter, QEvent.Type.DragMove, QEvent.Type.Drop,
})
"""Events that are thrown away while a job is running."""

DRAG_EVENTS = frozenset({QEvent.Type.DragEnter, QEvent.Type.DragMove, QEvent.Type.Drop})


def _alive(obj):
    """Whether a Qt object still exists on the C++ side."""
    return obj is not None and shiboken6.isValid(obj)


def _widget_of(obj):
    """The widget an event is meant for, or None.

    Args:
        obj (QObject): Receiver of the event: a native window, a widget, or
            the action or shortcut of a widget.
    """
    if isinstance(obj, QWindow):
        while isinstance(obj.parent(), QWindow):
            obj = obj.parent()
        return next((w for w in QApplication.topLevelWidgets()
                     if w.windowHandle() is obj), None)
    while obj is not None and not isinstance(obj, QWidget):
        obj = obj.parent()
    return obj


def _belongs_to(widget, dialog):
    """Whether *widget* is *dialog*, lies in it, or was opened by it."""
    while widget is not None:
        if widget is dialog:
            return True
        widget = widget.parentWidget()
    return False


class Job:
    """One piece of work that keeps the app locked.

    Args:
        window (QWidget): Window the work belongs to.
        title (str): Name of the work, such as ``"Opening project"``.
        can_close (bool): The user may close *window* to stop the work.
        delay (float): Seconds before the card shows; the lock starts at once.
        own_progress (bool): *window* shows a progress dialog itself, so only
            the other windows get a card.
        thread (QThread | None): The job ends by itself when this thread does.
    """

    def __init__(self, window, title, can_close=False, delay=0.0,
                 own_progress=False, thread=None):
        self.window = window
        self.title = title
        self.can_close = can_close
        self.own_progress = own_progress
        self.thread = thread
        self.show_from = time.monotonic() + delay
        self._left_over = self._read()

    def _read(self):
        """Text and percent the window shows now."""
        if self.own_progress or not _alive(self.window):
            name = self.window.windowTitle() if _alive(self.window) else ""
            return name, None
        label = getattr(self.window, 'status_label', None)
        bar = getattr(self.window, 'progress_bar', None)
        text = label.text() if _alive(label) else ""
        if not _alive(bar) or bar.maximum() <= bar.minimum():
            return text, None
        share = (bar.value() - bar.minimum()) / (bar.maximum() - bar.minimum())
        return text, max(0, min(100, round(100 * share)))

    def progress(self):
        """How far the job is.

        What the window still shows from the work before this job is left out.

        Returns:
            tuple[str, int | None]: Text, and percent or None when unknown.
        """
        text, percent = self._read()
        if self.own_progress or self._left_over is None:
            return text, percent
        old_text, old_percent = self._left_over
        if text != old_text:
            self._left_over = None
            return text, percent
        return "", 0 if percent == old_percent and percent is not None else percent

    def thread_ended(self):
        """Whether the job waits for a thread that is not running any more."""
        return self.thread is not None and not (
            _alive(self.thread) and self.thread.isRunning())


class WaitCover(QWidget):
    """Dims one window and shows the "please wait" card in the middle of it.

    Args:
        window (QWidget): Window to cover.
    """

    def __init__(self, window):
        super().__init__(window)
        p = theme.palette
        self._shade = QColor(0, 0, 0, 110 if theme.is_dark else 80)
        self.card = QFrame(self)
        self.card.setObjectName("waitCard")
        self.card.setFixedWidth(CARD_WIDTH)
        self.card.setStyleSheet(f"""
            QFrame#waitCard {{ background: {p.bg_secondary};
                border: 1px solid {p.border_strong}; border-radius: 12px; }}
            QLabel {{ background: transparent; color: {p.text_primary}; }}
            QProgressBar {{ background: {p.bg_tertiary};
                border: 1px solid {p.border}; border-radius: 5px; }}
            QProgressBar::chunk {{ background: {p.accent}; border-radius: 4px; }}""")

        self.title = QLabel()
        self.title.setStyleSheet("font-size: 17px; font-weight: 600;")
        self.percent = QLabel()
        self.percent.setStyleSheet(
            f"font-size: 15px; font-weight: 600; color: {p.accent};")
        self.detail = QLabel()
        self.detail.setStyleSheet(f"font-size: 13px; color: {p.text_secondary};")
        self.detail.setMinimumHeight(18)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(10)
        note = QLabel(NOTE)
        note.setStyleSheet(f"font-size: 12px; color: {p.text_muted};")

        head = QHBoxLayout()
        head.addWidget(self.title)
        head.addStretch()
        head.addWidget(self.percent)
        rows = QVBoxLayout(self.card)
        rows.setContentsMargins(28, 22, 28, 22)
        rows.setSpacing(10)
        rows.addLayout(head)
        rows.addWidget(self.detail)
        rows.addWidget(self.bar)
        rows.addWidget(note)

        self._place()
        window.installEventFilter(self)
        self.show()
        self.raise_()

    def set_state(self, title, text, percent):
        """Update the card.

        Args:
            title (str): Name of the job.
            text (str): What it is doing now.
            percent (int | None): How far it is, None hides the bar.
        """
        self.title.setText(title)
        room = CARD_WIDTH - 60
        line = " ".join(text.split())
        self.detail.setText(self.detail.fontMetrics().elidedText(
            line, Qt.TextElideMode.ElideMiddle, room))
        known = percent is not None
        self.percent.setVisible(known)
        self.bar.setVisible(known)
        if known:
            self.percent.setText(f"{percent}%")
            self.bar.setValue(percent)
        self._center()

    def remove(self):
        """Take the cover off its window."""
        self.parentWidget().removeEventFilter(self)
        self.hide()
        self.deleteLater()

    def _place(self):
        self.setGeometry(self.parentWidget().rect())
        self._center()

    def _center(self):
        self.card.adjustSize()
        self.card.move((self.width() - self.card.width()) // 2,
                       (self.height() - self.card.height()) // 2)
        self.card.setVisible(self.width() > self.card.width()
                             and self.height() > self.card.height())

    def eventFilter(self, obj, event):
        """Follow the size of the window."""
        if event.type() == QEvent.Type.Resize and obj is self.parentWidget():
            self._place()
        return False

    def paintEvent(self, event):
        """Darken the window."""
        painter = QPainter(self)
        painter.fillRect(event.rect(), self._shade)


class BusyLock(QObject):
    """Drops the user's input while at least one :class:`Job` is running."""

    def __init__(self):
        super().__init__()
        self._jobs = []
        self._covers = []
        self._modal_before = None
        self._asking = False
        self._emptying = False
        self._closing = None
        self._timer = QTimer(self)
        self._timer.setInterval(REFRESH_MS)
        self._timer.timeout.connect(self._refresh)

    def is_busy(self):
        """Whether a job is running."""
        return bool(self._jobs)

    def start(self, window, title, **options):
        """Lock the app for a new job.

        Args:
            window (QWidget): Window the job belongs to.
            title (str): Name of the job.
            **options: See :class:`Job`.

        Returns:
            Job | None: The job, to give to :meth:`finish`. None when there is
            no window to lock, as in a script.
        """
        app = QApplication.instance()
        if (app is None or not isinstance(window, QWidget) or not _alive(window)
                or QThread.currentThread() is not app.thread()):
            return None
        job = Job(window.window(), title, **options)
        first = not self._jobs
        self._jobs.append(job)
        if first:
            self._close_menus()
            self._modal_before = QApplication.activeModalWidget()
            app.installEventFilter(self)
            self._timer.start()
        covered = bool(self._covers)
        self._refresh()
        if self._covers and not covered:
            QApplication.processEvents()
        return job

    def finish(self, job):
        """End a job; the last one unlocks the app.

        Clicks that are still in the system's queue were made while the app
        was busy, so they are taken out and dropped before the lock opens.

        Args:
            job (Job | None): What :meth:`start` returned.
        """
        if job not in self._jobs:
            return
        if len(self._jobs) == 1 and not self._emptying:
            self._emptying = True
            try:
                QApplication.processEvents()
            finally:
                self._emptying = False
        if job in self._jobs:
            self._jobs.remove(job)
        if self._jobs:
            self._refresh()
            return
        self._timer.stop()
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        self._modal_before = None
        self._closing = None
        covers, self._covers = self._covers, []
        for cover in covers:
            if _alive(cover):
                cover.remove()

    def eventFilter(self, obj, event):
        """Drop input for locked windows, and attempts to close or quit."""
        kind = event.type()
        if kind in INPUT_EVENTS:
            if self._answers(_widget_of(obj)):
                return False
            if kind in DRAG_EVENTS:
                event.ignore()
            else:
                event.accept()
            return True
        if kind == QEvent.Type.Close and isinstance(obj, QWindow):
            window = _widget_of(obj)
            if window is self._closing or window not in _main_windows():
                return False
            event.ignore()
            self._ask_to_close(window)
            return True
        if kind == QEvent.Type.Quit and obj is QApplication.instance():
            event.ignore()
            return True
        return False

    def _answers(self, widget):
        """Whether *widget* is part of a dialog the job itself opened."""
        modal = QApplication.activeModalWidget()
        if modal is None or modal is self._modal_before:
            return False
        return _belongs_to(widget, modal)

    def _close_menus(self):
        """Close menus that are still open, they could not be used any more."""
        for _ in range(10):
            popup = QApplication.activePopupWidget()
            if popup is None:
                return
            popup.close()

    def _refresh(self):
        """End the jobs whose thread ended, then update or show the cards."""
        for job in [j for j in self._jobs if j.thread_ended()]:
            self.finish(job)
        if not self._jobs:
            return
        now = time.monotonic()
        shown = [j for j in self._jobs if now >= j.show_from]
        if not shown:
            return
        if not self._covers:
            self._covers = [WaitCover(w) for w in self._windows_to_cover()]
        job = shown[0]
        text, percent = job.progress()
        for cover in self._covers:
            if _alive(cover):
                cover.set_state(job.title, text, percent)

    def _windows_to_cover(self):
        """The window of the first job, and every other large window on screen."""
        owner = self._jobs[0]
        windows = [] if owner.own_progress or not _alive(owner.window) else [owner.window]
        for window in QApplication.topLevelWidgets():
            if (window is not owner.window and window.isVisible() and not window.isModal()
                    and window.windowType() in (Qt.WindowType.Window, Qt.WindowType.Dialog)
                    and window.width() > CARD_WIDTH and window.height() > 200):
                windows.append(window)
        return windows

    def _ask_to_close(self, window):
        """Ask whether to stop the job and close its window, when that is possible."""
        job = self._jobs[-1]
        if self._asking or not job.can_close or job.window is not window:
            return
        self._asking = True

        def ask():
            try:
                box = QMessageBox(
                    QMessageBox.Icon.Question, "Close the window?",
                    f"{job.title} is not finished yet.\n\n"
                    "If you close the window now, this stops and your unsaved "
                    "changes are lost.", parent=window)
                close = box.addButton("Close Window", QMessageBox.ButtonRole.DestructiveRole)
                keep = box.addButton("Keep Waiting", QMessageBox.ButtonRole.RejectRole)
                box.setDefaultButton(keep)
                box.exec()
                if box.clickedButton() is close and job in self._jobs and _alive(window):
                    window.unsaved_changes = False
                    self._closing = window
                    window.close()
            finally:
                self._asking = False

        QTimer.singleShot(0, ask)


def _main_windows():
    """The open main windows."""
    return getattr(QApplication.instance(), 'main_windows', None) or []


_locks = []


def busy_lock():
    """The one lock of the app."""
    if not _locks or not _alive(_locks[0]):
        _locks[:] = [BusyLock()]
    return _locks[0]


def is_busy():
    """Whether the app is locked because it is working."""
    return bool(_locks) and _alive(_locks[0]) and _locks[0].is_busy()


@contextmanager
def busy(window, title, **options):
    """Lock the app while the ``with`` block runs.

    Args:
        window (QWidget): Window the work belongs to.
        title (str): Name of the work, shown on the card.
        **options: See :class:`Job`.
    """
    lock = busy_lock() if QApplication.instance() is not None else None
    job = lock.start(window, title, **options) if lock is not None else None
    try:
        yield job
    finally:
        if job is not None:
            lock.finish(job)


def busy_while(title, **options):
    """Decorator: lock the app while a method of a window runs.

    The method keeps the number of arguments it takes, so a ``clicked`` signal
    connected to it behaves as without the decorator.

    Args:
        title (str): Name of the work, shown on the card.
        **options: See :class:`Job`.
    """
    def decorator(func):
        kinds = [p.kind for p in inspect.signature(func).parameters.values()]
        limit = None
        if inspect.Parameter.VAR_POSITIONAL not in kinds:
            limit = sum(k in (inspect.Parameter.POSITIONAL_ONLY,
                              inspect.Parameter.POSITIONAL_OR_KEYWORD) for k in kinds) - 1

        @functools.wraps(func)
        def wrapper(self, *args, **kwargs):
            with busy(self, title, **options):
                return func(self, *args[:limit], **kwargs)
        return wrapper
    return decorator


def busy_until_done(window, title, thread, **options):
    """Lock the app until a running thread ends.

    Args:
        window (QWidget): Window the work belongs to.
        title (str): Name of the work, shown on the card.
        thread (QThread): Thread that was just started.
        **options: See :class:`Job`.

    Returns:
        Job | None: The job; :func:`finished` can end it before the thread does.
    """
    return busy_lock().start(window, title, thread=thread, **options)


def finished(job):
    """End a job of :func:`busy_until_done` now.

    Args:
        job (Job | None): The job, nothing happens for None or an ended one.
    """
    if job is not None:
        busy_lock().finish(job)


def unless_busy(slot):
    """Make a menu command do nothing while the app is locked.

    The system menu bar of macOS runs a command without sending any event to
    a window, so the lock cannot see it.

    Args:
        slot (callable): Command without arguments.

    Returns:
        callable: The command to connect to the menu.
    """
    def run():
        if is_busy():
            _itk_log.info("Menu command ignored, the app is busy")
            return
        slot()
    return run


def keep_window_when_busy():
    """Stop Windows from replacing a busy window with a "Not responding" one.

    After five seconds without an answer Windows puts a copy over the window,
    and a click on that copy offers to end the app. Nothing happens on the
    other systems.
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.user32.DisableProcessWindowsGhosting()
    except Exception:
        _itk_log.exception("Could not turn off the Not responding window")
