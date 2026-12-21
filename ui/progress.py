"""Keep the window responsive while a slow call runs.

:func:`run_in_background` runs a slow call (such as reading a Nu folder) in a
worker thread while the window keeps drawing and its Cancel button works.
"""

from PySide6.QtCore import QEventLoop, QThread, QTimer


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
