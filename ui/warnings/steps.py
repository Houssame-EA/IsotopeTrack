"""Doing something long in small steps, between the events of a window."""
from __future__ import annotations

import logging
import time

import shiboken6
from PySide6.QtCore import QObject, QTimer

from app.linear_limits import WAITING
from ui.busy_lock import is_busy, when_free

_itk_log = logging.getLogger("IsotopeTrack.ui.warnings.steps")

STEP_S = 0.004
"""How long the work goes on before the window handles its events."""

REST_MS = 6
"""How long it leaves the window alone after that."""


class InSteps(QObject):
    """Runs a generator so that nobody notices.

    It waits while the app is busy, and begins again after that.

    Args:
        parent (QObject): Ends it.
        make_steps (callable): Gives a new generator. It yields None after a
            step, :data:`app.linear_limits.WAITING` while its threads work, and
            anything else for a result.
        take (callable): Called with each result.
        done (callable): Called at the end.
    """

    def __init__(self, parent, make_steps, take, done):
        super().__init__(parent)
        self._make_steps, self._take, self._done = make_steps, take, done
        self._steps = None
        self._timer = QTimer(self)
        self._timer.setInterval(REST_MS)
        self._timer.timeout.connect(self._work)

    @property
    def is_running(self):
        """bool: Whether it is at work."""
        return self._timer.isActive()

    def start(self):
        """Begin as soon as the app is not busy; what runs already ends."""
        when_free(f"steps of {id(self)}", self._begin)

    def stop(self):
        """End it, and let go of what the generator holds."""
        self._timer.stop()
        if self._steps is not None:
            self._steps.close()
            self._steps = None

    def _begin(self):
        """Begin, unless the window was closed while the app was busy."""
        if not shiboken6.isValid(self):
            return
        self.stop()
        self._steps = self._make_steps()
        self._timer.start()

    def _work(self):
        """Go on for a moment."""
        if is_busy():
            self.stop()
            self.start()
            return
        until = time.perf_counter() + STEP_S
        try:
            while time.perf_counter() < until:
                result = next(self._steps)
                if result is WAITING:
                    return
                if result is not None:
                    self._take(result)
        except StopIteration:
            self.stop()
            self._done()
        except Exception:
            self.stop()
            _itk_log.exception("Could not look for problems in the data")
