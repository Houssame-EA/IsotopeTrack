"""IsotopeTrack application entry point.

Shows the start screen, loads the libraries and the app behind it, opens the
main window, and runs the Qt event loop.

Import order matters here. The environment variables below are read by Numba
and joblib the first time those packages are imported, so they are set before
anything pulls the scientific stack in — setting them later has no effect.
Nothing large is imported at the top of this file: the start screen would wait
for it, and so would the helper process of the clustering, which reads this
file again. :mod:`utils.early_imports` has to be imported before PySide6.
"""

import sys
import os
import time
import logging
import importlib
import multiprocessing

multiprocessing.freeze_support()

if __name__ == '__main__' and '--claude-bridge' in sys.argv[1:]:
    from tools.claude_bridge import main as claude_bridge
    claude_bridge()
    sys.exit(0)

os.environ['NUMBA_THREADING_LAYER'] = 'workqueue'
os.environ.setdefault('JOBLIB_MULTIPROCESSING', '0')
from utils import early_imports

_itk_log = logging.getLogger("IsotopeTrack.Run")


def resource_path(relative_path):
    """Get absolute path to resource — works for dev and PyInstaller."""
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.abspath("."), relative_path)


def check_options():
    """Answer ``--help`` and wrong options in the terminal, before any window opens."""
    if any(argument.startswith('-') for argument in sys.argv[1:]):
        from tools.cli_utils import get_argument_parser
        get_argument_parser().parse_args()


def show_start_screen():
    """Create the application and put the start screen on the screen, before anything large is loaded.

    Returns:
        tuple: The application and the start screen.
    """
    from PySide6.QtCore import QCoreApplication, Qt
    from PySide6.QtGui import QIcon

    from tools.splash_screen import SplashScreen
    from ui.application import IsotopeTrackApplication

    QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    app = IsotopeTrackApplication(sys.argv)
    app.setAttribute(Qt.AA_DontShowIconsInMenus, False)
    app.setQuitOnLastWindowClosed(True)
    app.main_windows = []
    app.setWindowIcon(QIcon(resource_path("images/isotrack_icon.ico")))

    splash = SplashScreen()
    splash.show()
    app.processEvents()
    return app, splash


def load_app(app, splash):
    """Load the libraries and the app behind the start screen.

    The libraries are loaded in a second thread, so the animation keeps moving.
    What uses Qt has to be loaded in this one; that is done in parts, with a new
    picture in between.

    Returns:
        type: The class of the main window.
    """
    from tools.splash_screen import wait_for

    loaded = []

    def show(progress, text):
        splash.update_progress(progress, text)
        app.processEvents()

    wait_for(lambda: early_imports.load(loaded.append),
             lambda: show(60 * len(loaded) / len(early_imports.PACKAGES), "Loading the libraries..."))
    show(60, "Loading the plots...")
    from utils.pyqtgraph_patches import apply_pyqtgraph_patches
    show(66, "Loading the figures...")
    importlib.import_module('results.figures.catalog')
    show(72, "Loading the windows...")
    from ui.main_window import MainWindow
    show(78, "Loading the windows...")
    from tools.crash_reporting import start_crash_reporting
    from ui.busy_lock import keep_window_when_busy
    from utils.dialog_chrome import install_dialog_chrome
    from utils.file_dialog_memory import install_file_dialog_memory
    from utils.native_menu import install_native_menus

    apply_pyqtgraph_patches()
    install_file_dialog_memory()
    install_dialog_chrome(app)
    install_native_menus(app)
    keep_window_when_busy()
    start_crash_reporting()
    return MainWindow


if __name__ == "__main__":
    """
    Main application entry point.

    Creates QApplication instance, initializes MainWindow, and starts event loop.
    """
    check_options()
    app, splash = show_start_screen()

    from tools.logging_utils import LOG_DIR
    from utils import crash_trace, freeze_trace
    crash_trace.start(LOG_DIR)

    main_window_class = load_app(app, splash)
    if not splash.isVisible():
        _itk_log.info("The app was quit while it was loading")
        crash_trace.stop()
        os._exit(0)

    from tools.cli_utils import get_argument_parser
    from tools.crash_reporting import shutdown_crash_reporting
    from tools.splash_screen import SplashCoordinator
    from utils.worker_pool import stop_worker_pool

    cli_parser = get_argument_parser()
    cli_parser.parse_args()
    coordinator = SplashCoordinator(main_window_class=main_window_class, cli_parser=cli_parser, splash=splash)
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
