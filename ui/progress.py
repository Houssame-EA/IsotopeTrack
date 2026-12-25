"""Keep the window responsive while slow work runs.

:func:`run_in_background` runs one slow call (such as reading a Nu folder) in a
worker thread while the window keeps drawing and its Cancel button works.
:func:`each_in_background` does the same for many items, such as all the
samples of an import.
"""

from collections import deque

from PySide6.QtCore import (QCoreApplication, QEventLoop, QObject, Qt, QThread, QTimer,
                            Signal, Slot)


class _Worker(QThread):
    def __init__(self, fn, args, kwargs):
        super().__init__()
        self._fn, self._args, self._kwargs = fn, args, kwargs
        self.result = None
        self.error = None

    def run(self):
        try:
            self.result = self._fn(*self._args, **self._kwargs)
        except BaseException as exc:
            self.error = exc


def run_in_background(fn, *args, **kwargs):
    """Call ``fn(*args, **kwargs)`` in a worker thread, keeping the GUI responsive.

    The caller waits for the result as with a normal call, but the window
    keeps drawing meanwhile. Only use it for work that does not touch any
    widget, such as reading files.

    Returns:
        The value returned by *fn*.

    Raises:
        Exception: Whatever *fn* raised.
    """
    worker = _Worker(fn, args, kwargs)
    loop = QEventLoop()
    poll = QTimer()
    poll.setInterval(30)
    poll.timeout.connect(lambda: worker.isFinished() and loop.quit())
    worker.finished.connect(loop.quit)
    worker.start()
    poll.start()
    if not worker.isFinished():
        loop.exec()
    poll.stop()
    worker.wait()
    error, result = worker.error, worker.result
    worker.deleteLater()
    if error is not None:
        raise error
    return result


class _Stopped(BaseException):
    """Ends the reading of an item nobody waits for any more."""


class _Feed(QThread):
    """Goes through the items of a generator in its own thread."""

    item = Signal(object)
    step = Signal(object)

    def __init__(self, make_items):
        super().__init__()
        self._make_items = make_items
        self.stop = False
        self.complete = False
        self.error = None

    def _report(self, step):
        if self.stop:
            raise _Stopped
        self.step.emit(step)

    def run(self):
        """Hand over every item, then close the generator in this same thread."""
        items = None
        try:
            items = iter(self._make_items(self._report))
            while not self.stop:
                try:
                    self.item.emit(next(items))
                except StopIteration:
                    self.complete = True
                    break
        except _Stopped:
            pass
        except BaseException as exc:
            self.error = exc
        finally:
            if hasattr(items, 'close'):
                items.close()


class _Taker(QObject):
    """Receives the items on the thread of the window, one at a time and in order."""

    def __init__(self, feed, on_item, on_step):
        super().__init__()
        self._feed, self._on_item, self._on_step = feed, on_item, on_step
        self._waiting = deque()
        self._handling = False
        self.stopped = False
        self.error = None

    def _stop(self):
        self.stopped = self._feed.stop = True

    @Slot(object)
    def take(self, item):
        """Give the item to the caller, after the one it is still busy with."""
        self._waiting.append(item)
        if self._handling:
            return
        self._handling = True
        try:
            while self._waiting and not self.stopped:
                if self._on_item(self._waiting.popleft()) is False:
                    self._stop()
        except Exception as exc:
            self.error = exc
            self._stop()
        finally:
            self._handling = False

    @Slot(object)
    def note(self, step):
        """Give a progress step to the caller."""
        if self.stopped or self._on_step is None:
            return
        try:
            self._on_step(step)
        except Exception as exc:
            self.error = exc
            self._stop()


def each_in_background(make_items, on_item, on_step=None):
    """Make items in a worker thread and handle each one in the window's thread.

    Like ``for item in items: on_item(item)``, but the slow part, making the
    next item, does not hold up the window. The items keep arriving while
    another call waits for its own work further up, such as a calibration
    window that reads its files, so the two run side by side.

    Args:
        make_items (callable): Called in the worker thread with a function
            that reports a progress step. Returns an iterable, usually a
            generator that reads one file per item and touches no widget.
        on_item (callable): Called with each item in the window's thread.
            Returning False stops the rest.
        on_step (callable | None): Called with each progress step in the
            window's thread. It must not handle events itself.

    Returns:
        bool: True when every item was handled, False when *on_item* or the
        end of the app stopped it.

    Raises:
        Exception: What *make_items* raised, after the items made before it
            were handled, or what *on_item* or *on_step* raised.
    """
    if QCoreApplication.instance() is None:
        return all(on_item(item) is not False
                   for item in make_items(on_step or (lambda step: None)))
    feed = _Feed(make_items)
    taker = _Taker(feed, on_item, on_step)
    feed.item.connect(taker.take, Qt.ConnectionType.QueuedConnection)
    feed.step.connect(taker.note, Qt.ConnectionType.QueuedConnection)
    loop = QEventLoop()
    poll = QTimer()
    poll.setInterval(30)
    poll.timeout.connect(lambda: feed.isFinished() and loop.quit())
    feed.finished.connect(loop.quit)
    feed.start()
    poll.start()
    loop.exec()
    poll.stop()
    ended = feed.isFinished()
    feed.stop = True
    feed.wait()
    if ended:
        QCoreApplication.sendPostedEvents(taker)
    error = taker.error or feed.error
    complete = ended and feed.complete and not taker.stopped
    feed.deleteLater()
    if error is not None:
        raise error
    return complete
