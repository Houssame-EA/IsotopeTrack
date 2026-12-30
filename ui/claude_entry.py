"""How the user gets to the link with Claude Desktop: hidden, and off, until its keys are pressed."""
from __future__ import annotations

from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication

from tools.claude_desktop import SHOWN, choose, chosen
from ui.busy_lock import unless_busy
from widget.windows import is_alive

KEYS = "Ctrl+Alt+Shift+K"
"""Show or hide it; Command, Option and Shift on a Mac. Three of them, so that nobody presses it by accident."""


def show_or_hide(window):
    """Show the page in the Settings, or hide it, and keep it so for the next start.

    Hidden, the link is closed. It opens again with the page when it was on before.

    Args:
        window (MainWindow): The window that tells the user.
    """
    from results.ai.claude_link import link, start_if_wanted
    wanted = not chosen(SHOWN)
    choose(SHOWN, wanted)
    if wanted:
        start_if_wanted()
    else:
        link().stop()
    settings = getattr(QApplication.instance(), "_settings_window", None)
    if is_alive(settings):
        settings.show_claude(wanted)
    keys = QKeySequence(KEYS).toString(QKeySequence.SequenceFormat.NativeText)
    window.notify(f"Claude Desktop is in the Settings. {keys} hides it." if wanted else
                  f"Claude Desktop is hidden, and the link is off. {keys} shows it.")


def listen(window):
    """Let the keys work in a main window.

    Args:
        window (MainWindow): The window, already built.
    """
    QShortcut(QKeySequence(KEYS), window).activated.connect(unless_busy(lambda: show_or_hide(window)))
