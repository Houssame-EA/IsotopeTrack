"""How a main window begins and ends: its first steps, another window, a session that crashed, closing."""
from __future__ import annotations

import logging

import shiboken6
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from save_export.autosave import AutosaveManager
from tools import welcome
from tools.bug_report_dialog import ask_crash_consent_once
from tools.claude_desktop import ENABLED, SHOWN, chosen
from tools.theme import theme
from tools.update_checker import auto_check_enabled
from utils.unit import units
from widget.windows import release_window

_itk_log = logging.getLogger("IsotopeTrack.ui.session")

EXPORT_WAIT_MS = 10_000


def main_windows():
    """The main windows that are open.

    Returns:
        list[MainWindow]: The one that was opened first comes first. A new
        window adds itself, and :func:`end` takes it out.
    """
    app = QApplication.instance()
    if not hasattr(app, "main_windows"):
        app.main_windows = []
    return app.main_windows


def open_another(window):
    """Open another main window, for a project of its own.

    Args:
        window (MainWindow): Window that the user asked in.

    Returns:
        MainWindow: The new one.
    """
    window.user_action_logger.log_action("NEW_WINDOW", "Opened new analysis window")
    other = type(window)()
    other.showMaximized()
    other.raise_()
    other.activateWindow()
    window.set_status("Opened new analysis window")
    return other


def plan_first_steps(window):
    """Greet the user, ask about crash reports and look for an update, soon after the app was started.

    Args:
        window (MainWindow): The first window of the app.
    """
    QTimer.singleShot(1200, window, lambda: _greet(window))
    QTimer.singleShot(2500, window, lambda: _ask_about_crash_reports(window))
    if auto_check_enabled():
        window._update_checker.check_later(4000)
    if chosen(SHOWN) and chosen(ENABLED):
        QTimer.singleShot(3000, window, _open_link)


def _open_link():
    """Open the link with Claude Desktop that the user turned on before."""
    from results.ai.claude_link import start_if_wanted
    start_if_wanted()


def _greet(window):
    """Show the welcome window, unless the user does not want it or is at work already."""
    if welcome.should_show_on_startup() and not window.data_by_sample:
        show_welcome(window)


def show_welcome(window):
    """Show the welcome window.

    Args:
        window (MainWindow): Window that it opens projects in.
    """
    window._welcome_dialog = dialog = welcome.WelcomeDialog(window)
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()


def _ask_about_crash_reports(window):
    """Ask once whether crash reports may be sent, as soon as the window can be seen."""
    if not window.isVisible():
        QTimer.singleShot(1500, window, lambda: _ask_about_crash_reports(window))
        return
    if ask_crash_consent_once(window) is None:
        return
    settings = getattr(QApplication.instance(), "_settings_window", None)
    if settings is not None and shiboken6.isValid(settings):
        settings.refresh()


def recover(window, path):
    """Get back a session that ended unexpectedly, from the copy that autosave kept.

    It is like a new project after that: saving it asks where. The copy is kept
    until then. One that cannot be read is only deleted when the user wants that.

    Args:
        window (MainWindow): Window that the session opens in.
        path (str | Path): The copy.

    Returns:
        bool: Whether the session is open.
    """
    if not window.project_manager.load_project(str(path), recovered=True):
        if shiboken6.isValid(window):
            _offer_to_delete(window, path)
        return False
    AutosaveManager.apply_light_overlay(window, path)
    window._autosave.take_over(path)
    window.unsaved_changes = True
    window.set_status("Recovered unsaved session")
    window.notify("Recovered unsaved session", "success")
    window.warnings.look()
    return True


def _offer_to_delete(window, path):
    """Ask what to do with the copy of a session that cannot be read."""
    button = QMessageBox.StandardButton
    answer = QMessageBox.question(
        window, "Session not recovered",
        "The copy of your last session could not be read.\n\n"
        "Do you want to delete it? If you keep it, you can try again later.",
        button.Yes | button.No, button.No)
    if answer == button.Yes:
        AutosaveManager.discard_recovery_files([path])
        window.home_panel.refresh()


def may_close(window):
    """Offer to save what the user did not save yet.

    Args:
        window (MainWindow): Window that is about to close.

    Returns:
        bool: False when it has to stay open, because the user wants that or
        because the project could not be saved.
    """
    if window not in main_windows():
        return True
    if window.laser_window is not None and not window.laser_window.may_go():
        return False
    if not window.unsaved_changes:
        return True
    button = QMessageBox.StandardButton
    answer = QMessageBox.question(
        window, "Save Project?",
        "You have unsaved changes. Would you like to save your project before closing?",
        button.Save | button.Discard | button.Cancel, button.Save)
    if answer == button.Save:
        return bool(window.project_manager.save_project(blocking=True))
    return answer != button.Cancel


def end(window):
    """Stop what a window still does, close the windows that belong to it, and let go of its data.

    The app quits with its last window. Nothing happens to a window that ended
    before.

    Args:
        window (MainWindow): Window that closes for good.
    """
    windows = main_windows()
    if window not in windows:
        return
    window.logger.info("Window closing")
    export = getattr(window, "_export_thread", None)
    if export is not None and export.isRunning():
        export.cancel()
        if not export.wait(EXPORT_WAIT_MS):
            _itk_log.warning("The export did not stop after its window was closed")
    window._autosave.stop()
    window._autosave.clear()
    window._undo_manager.stop()
    for timer in window.findChildren(QTimer):
        timer.stop()
    theme.themeChanged.disconnect(window.apply_theme)
    units.unitsChanged.disconnect(window._units_changed)

    window.isotope_chooser.close()
    for name in ("transport_rate_window", "ionic_calibration_window"):
        calibration = getattr(window, name)
        if calibration is not None:
            calibration.close()
            setattr(window, name, None)
    if window.laser_window is not None:
        window.laser_window.close()
        release_window(window.laser_window)
        window.laser_window = None
    window.results_canvas.close()

    windows.remove(window)
    window.reset_data_structures()
    if not windows:
        QApplication.quit()


def close_all(window):
    """Close every main window and quit the app, until the user wants to keep a window open.

    Args:
        window (MainWindow): Window that the user asked in.
    """
    window.user_action_logger.log_action("CLICK", "Close all windows and quit")
    for other in list(main_windows()):
        if not other.close():
            return
    QApplication.quit()
