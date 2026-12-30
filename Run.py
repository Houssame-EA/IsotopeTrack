"""IsotopeTrack application entry point.

Creates the :class:`QApplication`, hands control to the splash coordinator
which builds the main window, and runs the Qt event loop.

Import order matters here. The environment variables below are read by Numba
and joblib the first time those packages are imported, so they are set before
anything pulls the scientific stack in — setting them later has no effect.
The scientific stack itself is loaded before PySide6, see
:mod:`utils.early_imports`.
"""

import sys
import os
import time
import multiprocessing

multiprocessing.freeze_support()

if __name__ == '__main__' and '--claude-bridge' in sys.argv[1:]:
    from tools.claude_bridge import main as claude_bridge
    claude_bridge()
    sys.exit(0)

os.environ['NUMBA_THREADING_LAYER'] = 'workqueue'
os.environ.setdefault('JOBLIB_MULTIPROCESSING', '0')
from utils import early_imports
early_imports.load()
from tools.cli_utils import get_argument_parser
import logging
_itk_log = logging.getLogger("IsotopeTrack.Run")

cli_parser = get_argument_parser()
if __name__ == '__main__':
    cli_parser.parse_args()


from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QIcon
from PySide6.QtCore import Qt, QEvent, QCoreApplication

QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)

from tools.splash_screen import SplashCoordinator
from utils.pyqtgraph_patches import apply_pyqtgraph_patches
from utils.dialog_chrome import install_dialog_chrome
from utils.file_dialog_memory import install_file_dialog_memory
from utils.native_menu import install_native_menus
from utils import crash_trace, freeze_trace
from ui.busy_lock import is_busy, keep_window_when_busy
from utils.worker_pool import stop_worker_pool
from ui.main_window import MainWindow

apply_pyqtgraph_patches()
install_file_dialog_memory()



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
        if is_busy():
            _itk_log.info("Not opening %s, the app is busy", path)
            return True
        windows = list(getattr(self, 'main_windows', []) or [])
        target = None
        for w in windows:
            try:
                if w.isVisible():
                    target = w
                    break
            except RuntimeError:
                continue
        if target is None and windows:
            target = windows[-1]
        if target is None:
            return False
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

def resource_path(relative_path):
    """Get absolute path to resource — works for dev and PyInstaller."""
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.abspath("."), relative_path)


if __name__ == "__main__":
    """
    Main application entry point.

    Creates QApplication instance, initializes MainWindow, and starts event loop.
    """
    from tools.logging_utils import LOG_DIR
    crash_trace.start(LOG_DIR)

    app = IsotopeTrackApplication(sys.argv)
    app.setAttribute(Qt.AA_DontShowIconsInMenus, False)
    app.setQuitOnLastWindowClosed(True)
    app.main_windows = []

    install_dialog_chrome(app)
    install_native_menus(app)
    keep_window_when_busy()

    from tools.crash_reporting import start_crash_reporting, shutdown_crash_reporting
    start_crash_reporting()

    app.setWindowIcon(QIcon(resource_path("images/isotrack_icon.ico")))

    coordinator = SplashCoordinator(main_window_class=MainWindow, cli_parser=cli_parser)
    coordinator.start()
    freeze_trace.start(LOG_DIR)

    exit_code = app.exec()
    closing_since = time.perf_counter()
    freeze_trace.stop()

    ai_servers = sys.modules.get('results.ai.servers')
    if ai_servers is not None:
        try:
            ai_servers.release_models()
        except Exception:
            _itk_log.exception("Could not release the AI models")

    for w in list(app.main_windows):
        try:
            w.close()
        except Exception:
            _itk_log.exception("Handled exception in <module>")
    app.main_windows.clear()

    try:
        stop_worker_pool()
    except Exception:
        _itk_log.exception("Could not stop the worker pool")

    shutdown_crash_reporting()
    _itk_log.info("App closed %.2f s after its last window", time.perf_counter() - closing_since)
    crash_trace.stop()
    logging.shutdown()
    if sys.stdout is not None:
        sys.stdout.flush()
    if sys.stderr is not None:
        sys.stderr.flush()
    os._exit(exit_code if isinstance(exit_code, int) else 0)
