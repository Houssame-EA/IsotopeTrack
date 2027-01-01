"""The application object, which opens the projects that macOS hands over."""
import logging

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

_itk_log = logging.getLogger("IsotopeTrack.ui.application")


class IsotopeTrackApplication(QApplication):
    """QApplication that handles the macOS 'open document' event.

    When a .itproj file is double-clicked in Finder while IsotopeTrack is already
    running, macOS delivers a QFileOpenEvent rather than a command-line argument.
    This routes that file to an open window — or queues it until one exists. A
    cold launch is handled separately by ``argv_emulation`` plus the CLI parser.
    """

    def __init__(self, argv):
        super().__init__(argv)
        self._pending_open_files = []

    def event(self, e):
        if e.type() == QEvent.Type.FileOpen:
            try:
                path = e.file()
            except Exception:
                path = ""
            if path:
                if not self._dispatch_open(path):
                    self._pending_open_files.append(path)
            return True
        return super().event(e)

    def _dispatch_open(self, path):
        """Load ``path`` into a visible window. Returns False if none exists yet.

        The request is ignored while the app is busy, like every other click.
        """
        windows = list(getattr(self, 'main_windows', []) or [])
        if not windows:
            return False
        from ui.busy_lock import is_busy
        if is_busy():
            _itk_log.info("Not opening %s, the app is busy", path)
            return True
        target = None
        for w in windows:
            try:
                if w.isVisible():
                    target = w
                    break
            except RuntimeError:
                continue
        if target is None:
            target = windows[-1]
        try:
            target.load_project(filepath=path)
            target.raise_()
            target.activateWindow()
        except Exception:
            _itk_log.exception("Could not open project file %s", path)
        return True

    def flush_pending_opens(self):
        """Load any open requests that arrived before a window existed."""
        pending, self._pending_open_files = self._pending_open_files, []
        for path in pending:
            self._dispatch_open(path)
