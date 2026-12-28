"""Ignore clicks and keys while the app works, and show a "please wait" card.

Long work such as opening a project handles window events now and then, so
the window keeps drawing. Without a lock those events also bring the user's
clicks to the buttons underneath, and a second import can start inside the
first one. While a job is running, :class:`BusyLock` throws away mouse,
keyboard, wheel, touch and drag events for every window of the app, including
the clicks that waited in the system's queue during a frozen moment. Every
large window shows a card with the name of the job and how far it is.

Only a dialog that the job itself opens, such as a question, an error message
or a progress dialog with a Cancel button, still answers. A job that reads in
the background can also leave some windows free, see :data:`WHILE_LOADING`:
the card has a button for each of them and the user works there meanwhile.
What the user starts in a free window is a job as well, and while that one
runs nothing is free.

Typical use::

    with busy(window, "Opening project"):
        ...

    @busy_while("Importing samples")
    def process_folders(self, paths): ...

The bar and the text of the card follow the window's own ``progress_bar`` and
``status_label``, so the job reports its progress as it always did. Both bars
move at the same moment and show the same percentage.
"""

import functools
import inspect
import logging
import sys
import time
from contextlib import contextmanager

import shiboken6
from PySide6.QtCore import QEvent, QObject, Qt, QThread, QTimer
from PySide6.QtGui import QMouseEvent, QWindow
from PySide6.QtWidgets import QApplication, QMessageBox, QWidget

from ui.wait_card import CARD_WIDTH, Beside, WaitCover, WaitStrip
from widget.windows import widgets_of_app

_itk_log = logging.getLogger("IsotopeTrack.ui.busy_lock")

REFRESH_MS = 80

WHILE_LOADING = (
    Beside("Sensitivity", "open_ionic_calibration", "ionic_calibration_window"),
    Beside("Transport Rate", "open_transport_rate_calibration", "transport_rate_window"),
)
"""The calibration windows, which stay free while the isotopes of samples load."""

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
        return next((w for w in widgets_of_app()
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
        beside (tuple[Beside]): Windows the user may use meanwhile.
        text (str): What the card says until *window* shows a text of this job.
        percent (bool): The bar of *window* shows how far the job is. Without
            it the card has no bar.
    """

    def __init__(self, window, title, can_close=False, delay=0.0,
                 own_progress=False, thread=None, beside=(), text="", percent=True):
        self.window = window
        self.title = title
        self.text = text
        self.percent = percent
        self.can_close = can_close
        self.own_progress = own_progress
        self.thread = thread
        self.beside = beside
        self.modal_before = None
        self.followed = None
        self.show_from = time.monotonic() + delay
        self._left_over = self._read()[0]

    def _read(self):
        """Text and percent the window shows now."""
        if self.own_progress or not _alive(self.window):
            name = self.window.windowTitle() if _alive(self.window) else ""
            return name, None
        label = getattr(self.window, 'status_label', None)
        bar = getattr(self.window, 'progress_bar', None)
        text = label.text() if _alive(label) else ""
        if not self.percent or not _alive(bar) or bar.maximum() <= bar.minimum():
            return text, None
        share = (bar.value() - bar.minimum()) / (bar.maximum() - bar.minimum())
        return text, max(0, min(100, round(100 * share)))

    def progress(self):
        """How far the job is.

        The text the window still shows from the work before this job is left
        out, the card shows the first text of the job until then.

        Returns:
            tuple[str, int | None]: Text, and percent or None when unknown.
        """
        text, percent = self._read()
        if self.own_progress or self._left_over is None:
            return text, percent
        if text == self._left_over:
            return self.text, percent
        self._left_over = None
        return text, percent

    def bar(self):
        """The bar of the window that shows how far the job is, or None."""
        bar = None if self.own_progress or not self.percent or not _alive(self.window) else getattr(
            self.window, 'progress_bar', None)
        return bar if _alive(bar) else None

    def free_windows(self):
        """The windows on screen that the user may use during the job.

        Returns:
            list[QWidget]: Empty for most jobs.
        """
        windows = [getattr(self.window, entry.window, None) for entry in self.beside]
        return [w for w in windows if _alive(w) and w.isVisible()]

    def thread_ended(self):
        """Whether the job waits for a thread that is not running any more."""
        return self.thread is not None and not (
            _alive(self.thread) and self.thread.isRunning())


class BusyLock(QObject):
    """Drops the user's input while at least one :class:`Job` is running."""

    def __init__(self):
        super().__init__()
        self._jobs = []
        self._covers = []
        self._strips = []
        self._opened = []
        self._later = {}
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
        outer = next((j for j in reversed(self._jobs) if j.window is job.window), None)
        first = not self._jobs
        self._jobs.append(job)
        if first:
            self._close_menus()
        job.modal_before = outer.modal_before if outer else QApplication.activeModalWidget()
        if first:
            app.installEventFilter(self)
            self._timer.start()
        bar = job.bar()
        if outer is None and bar is not None:
            bar.setValue(bar.minimum())
            bar.valueChanged.connect(self._follow_bar)
            job.followed = bar
        covered = bool(self._covers)
        self._refresh()
        if self._covers and not covered:
            QApplication.processEvents()
        return job

    def finish(self, job):
        """End a job; the last one unlocks the app.

        Clicks that are still in the system's queue were made while the app
        was busy, so they are taken out and dropped before a window opens up.

        Args:
            job (Job | None): What :meth:`start` returned.
        """
        if job not in self._jobs:
            return
        others = [j for j in self._jobs if j is not job]
        if all(j.free_windows() for j in others) and not self._emptying:
            self._emptying = True
            try:
                QApplication.processEvents()
            finally:
                self._emptying = False
        if job in self._jobs:
            self._jobs.remove(job)
            if _alive(job.followed):
                job.followed.valueChanged.disconnect(self._follow_bar)
        if self._jobs:
            self._refresh()
            return
        self._timer.stop()
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        self._closing = None
        self._opened.clear()
        covers, self._covers = self._covers, []
        for cover in covers:
            if _alive(cover):
                cover.remove()
        self._update_strips(None)
        later, self._later = self._later, {}
        for slot in later.values():
            QTimer.singleShot(0, slot)

    def when_free(self, name, slot):
        """Call *slot* once no job is running any more, now if that is so.

        Args:
            name (str): A later call with the same name replaces the slot.
            slot (callable): Called without arguments.
        """
        if self._jobs:
            self._later[name] = slot
        else:
            slot()

    def eventFilter(self, obj, event):
        """Drop input for locked windows, and attempts to close or quit."""
        kind = event.type()
        if kind in INPUT_EVENTS:
            if self._answers(obj, event):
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
        if kind == QEvent.Type.Show and isinstance(obj, QWidget) and obj.isWindow():
            self._note_opened(obj)
        return False

    def _answers(self, obj, event):
        """Whether every running job lets this input through."""
        widget = _widget_of(obj)
        modal = QApplication.activeModalWidget()
        for job in self._jobs:
            if modal is not None and modal is not job.modal_before:
                if not _belongs_to(widget, modal):
                    return False
            elif not (self._is_free(job, widget) or self._on_card(job, widget, event)):
                return False
        return True

    def _is_free(self, job, widget):
        """Whether *widget* is in a window the job leaves free, or one opened from there."""
        free = job.free_windows()
        if not free:
            return False
        opened = [w for w in self._opened if _alive(w)]
        return any(_belongs_to(widget, window) for window in free + opened)

    def _on_card(self, job, widget, event):
        """Whether the user clicks on one of the buttons of the job's card.

        The native window gets a click before the button does, so its position
        is looked up. A button that is held down also gets the release.
        """
        if not job.beside:
            return False
        buttons = [b for cover in self._covers if _alive(cover) for b in cover.buttons]
        if widget in buttons:
            return True
        if widget is not job.window or not isinstance(event, QMouseEvent):
            return False
        return (any(b.isDown() for b in buttons)
                or widget.childAt(event.position().toPoint()) in buttons)

    def _note_opened(self, window):
        """Remember a window without a parent that was opened from a free one."""
        self._opened = [w for w in self._opened if _alive(w)]
        if window.parentWidget() is None and window not in self._opened:
            active = QApplication.activeWindow()
            if active is not None and any(self._is_free(j, active) for j in self._jobs):
                self._opened.append(window)
        job = next((j for j in self._jobs if window in j.free_windows()), None)
        if job is not None:
            self._update_strips(job, (job.title, *job.progress()))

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
        job = shown[0]
        state = (job.title, *job.progress())
        for cover in self._covers:
            if _alive(cover):
                cover.set_state(*state)
        if not self._covers:
            self._covers = [WaitCover(w, state, job.beside if w is job.window else ())
                            for w in self._windows_to_cover()]
        self._update_strips(job, state)

    def _follow_bar(self, _value):
        """Move the bars of the cards together with the bar of the window."""
        now = time.monotonic()
        job = next((j for j in self._jobs if now >= j.show_from), None)
        if job is None:
            return
        _text, percent = job.progress()
        for shown in self._covers + [s for s in self._strips if _alive(s) and s.running]:
            if _alive(shown):
                shown.set_percent(percent)

    def _update_strips(self, job, state=None):
        """Show the progress at the bottom of the free windows too.

        Args:
            job (Job | None): The job the user waits for, None when all ended.
            state (tuple | None): Title, text and percent of the job.
        """
        self._strips = [s for s in self._strips if _alive(s) and not s.isHidden()]
        for window in job.free_windows() if job is not None else ():
            if not any(s.window() is window for s in self._strips):
                self._strips.append(WaitStrip(window))
        for strip in self._strips:
            if job is not None and job.beside:
                strip.set_state(*state)
            elif strip.window().isVisible():
                strip.set_done()
            else:
                strip.remove()

    def _windows_to_cover(self):
        """The window of the first job, and every other large window that is locked."""
        owner = self._jobs[0]
        windows = [] if owner.own_progress or not _alive(owner.window) else [owner.window]
        free = owner.free_windows()
        for window in widgets_of_app():
            if (window is not owner.window and window not in free
                    and window.isVisible() and not window.isModal()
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


def when_free(name, slot):
    """Call *slot* once the app is not busy any more, now if it is not.

    Args:
        name (str): A later call with the same name replaces the slot.
        slot (callable): Called without arguments.
    """
    if is_busy():
        busy_lock().when_free(name, slot)
    else:
        slot()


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
