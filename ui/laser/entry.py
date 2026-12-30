"""How the user gets to the laser images: a part of the sidebar that is hidden until its keys are pressed."""
from __future__ import annotations

from PySide6.QtCore import QSettings
from PySide6.QtGui import QKeySequence, QShortcut

from ui import session
from ui.busy_lock import unless_busy

KEYS = "Ctrl+Alt+Shift+L"
"""Show or hide the part; Command, Option and Shift on a Mac."""


def _settings():
    return QSettings("IsotopeTrack", "IsotopeTrack")


def is_wanted():
    """Whether the user has shown the part, now or the last time."""
    return _settings().value("laser/shown", False, type=bool)


def show_or_hide(window):
    """Show the part in every main window, or hide it, and keep it so for the next start.

    Args:
        window (MainWindow): The window that tells the user.
    """
    wanted = not is_wanted()
    _settings().setValue("laser/shown", wanted)
    for other in session.main_windows():
        other.sidebar.laser.setVisible(wanted)
    keys = QKeySequence(KEYS).toString(QKeySequence.SequenceFormat.NativeText)
    window.notify(f"Laser is in the sidebar. {keys} hides it." if wanted else f"Laser is hidden. {keys} shows it.")


def listen(window):
    """Let the keys work in a main window.

    Args:
        window (MainWindow): The window, already built.
    """
    window.sidebar.laser.setVisible(is_wanted())
    QShortcut(QKeySequence(KEYS), window).activated.connect(unless_busy(lambda: show_or_hide(window)))


def open_images(window):
    """Show the laser window of a main window, with the images that are still in it.

    Args:
        window (MainWindow): The window that it belongs to.
    """
    from ui.laser.window import LaserWindow

    if window.laser_window is None:
        window.laser_window = LaserWindow(window)
    window.laser_window.show()
    window.laser_window.raise_()
    window.laser_window.activateWindow()
