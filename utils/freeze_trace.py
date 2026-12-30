"""Write down what the app was doing when it stopped answering.

A frozen app leaves no error. Two things can be behind it. The code can be
busy or stuck; then Qt's timers stop too, and ``faulthandler`` writes where
every thread is, from a thread of its own that needs nothing from Python. Or a
window that locks the others is open where the user does not see it; then the
timers go on, and the log says which window it is and where.
"""

import faulthandler
import logging
import os
import time

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QApplication, QMainWindow

_itk_log = logging.getLogger("IsotopeTrack.freeze_trace")

BEAT_MS = 1000
"""How often the app shows that it still answers."""

LIMIT_S = 8.0
"""Seconds without an answer after which the threads are written down."""

KEEP = 20
"""Number of files kept."""

HEADER = ("IsotopeTrack did not answer for a while. Below is where each thread was, the main one last.\n"
          "This can also be a long calculation, or a computer that was asleep.\n\n")

_state = {"watch": None}


class FreezeWatch(QObject):
    """Notices when the app stops answering, and which window locks it.

    Attributes:
        path (str): The file for the threads.
    """

    def __init__(self, path, limit=LIMIT_S, beat=BEAT_MS, parent=None):
        """Begin to watch.

        Args:
            path (str | os.PathLike): The file for the threads.
            limit (float): Seconds without an answer that count as frozen.
            beat (int): Milliseconds between two looks.
            parent (QObject | None): What this object belongs to.
        """
        super().__init__(parent)
        self.path, self._limit = str(path), limit
        self._file = open(path, "w", encoding="utf-8")
        self._file.write(HEADER)
        self._file.flush()
        self._empty = os.path.getsize(path)
        self._last, self._lock, self._native = time.monotonic(), "", set()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._beat)
        self._timer.start(beat)
        self._arm()

    def _arm(self):
        faulthandler.dump_traceback_later(self._limit, file=self._file)

    def _beat(self):
        """The app answers: say how long it did not, and look at the windows."""
        now = time.monotonic()
        silent, self._last = now - self._last, now
        self._arm()
        if silent > self._limit:
            _itk_log.warning("The app did not answer for %.0f s; see %s", silent, os.path.basename(self.path))
        self._look_at_locking_window()
        self._look_at_main_windows()

    def _look_at_locking_window(self):
        """Log the window that locks the others, once when it opens and once when it is gone."""
        window = QApplication.activeModalWidget()
        name = f"{type(window).__name__} {window.windowTitle()!r}" if window is not None else ""
        if name == self._lock:
            return
        self._lock = name
        if window is None:
            _itk_log.info("No window locks the app any more")
            return
        frame, handle = window.frameGeometry(), window.windowHandle()
        _itk_log.info(
            "%s locks the other windows: visible=%s, exposed=%s, at %d, %d, size %d x %d, on a screen=%s, over a window=%s",
            name, window.isVisible(), bool(handle and handle.isExposed()), frame.x(), frame.y(), frame.width(),
            frame.height(), any(s.availableGeometry().intersects(frame) for s in QApplication.screens()),
            bool(handle and handle.transientParent()))

    def _look_at_main_windows(self):
        """Log once when the middle of a main window became a window of the system."""
        app = QApplication.instance()
        for window in list(getattr(app, "main_windows", None) or []):
            try:
                middle = window.centralWidget() if isinstance(window, QMainWindow) else None
                if middle is None or id(window) in self._native or not middle.internalWinId():
                    continue
            except RuntimeError:
                continue
            self._native.add(id(window))
            _itk_log.warning("The middle of the main window became a window of its own")

    def end(self):
        """Stop, and delete the file when the app always answered."""
        self._timer.stop()
        faulthandler.cancel_dump_traceback_later()
        self._file.close()
        try:
            if os.path.getsize(self.path) == self._empty:
                os.unlink(self.path)
        except OSError:
            _itk_log.debug("Could not delete %s", self.path)


def start(folder, limit=LIMIT_S, beat=BEAT_MS):
    """Watch the app until :func:`stop`.

    Args:
        folder (pathlib.Path): Folder of the log files.
        limit (float): Seconds without an answer that count as frozen.
        beat (int): Milliseconds between two looks.

    Returns:
        FreezeWatch | None: What watches, or None when it cannot.
    """
    stop()
    try:
        old = sorted(folder.glob("isotope_track_freeze_*.txt"), key=os.path.getmtime)
        for path in old[:-KEEP]:
            path.unlink(missing_ok=True)
        name = f"isotope_track_freeze_{time.strftime('%Y-%m-%d_%H-%M-%S')}_{os.getpid()}.txt"
        _state["watch"] = FreezeWatch(folder / name, limit, beat)
    except Exception:
        _itk_log.warning("A frozen app cannot be recorded", exc_info=True)
    return _state["watch"]


def stop():
    """Stop watching: the app closes."""
    watch, _state["watch"] = _state["watch"], None
    if watch is not None:
        watch.end()
