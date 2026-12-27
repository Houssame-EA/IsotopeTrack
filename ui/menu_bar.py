"""The menus of the main window, and what each of their commands starts."""
from __future__ import annotations

import weakref

import qtawesome as qta
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QMenuBar

from tools.bug_report_dialog import show_bug_report_dialog
from tools.dilution_utils import open_dilution_factor_dialog
from tools.logging_utils import logging_manager
from tools.theme import theme
from ui import session
from ui.busy_lock import unless_busy
from ui.dialogs import calibration, isobaric, isotope_masses
from ui.dialogs.settings_dialog import open_settings

_KEYS = QKeySequence.StandardKey

MENUS = {
    "File": ("fa6s.scale-balanced", (
        ("New Window", "fa6s.window-restore", _KEYS.New, session.open_another),
        None,
        ("Import Data", "fa6s.folder-open", "Ctrl+I", lambda window: window.select_folder()),
        ("Save Project", "fa6s.floppy-disk", _KEYS.Save, lambda window: window.save_project()),
        ("Save Project As…", "fa6s.floppy-disk", _KEYS.SaveAs, lambda window: window.save_project_as()),
        ("Load Project", "fa6s.folder-open", _KEYS.Open, lambda window: window.load_project()),
        ("Export", "fa6s.file-export", "Ctrl+E", lambda window: window.export_data()),
        None,
        ("Exit", "fa6s.right-from-bracket", _KEYS.Quit, session.close_all),
    )),
    "Edit": ("fa6s.pen", (
        ("Undo", "fa6s.rotate-left", _KEYS.Undo, lambda window: window._undo_manager.undo()),
        ("Redo", "fa6s.rotate-right", _KEYS.Redo, lambda window: window._undo_manager.redo()),
    )),
    "Tools": ("fa6s.wrench", (
        ("Isobaric Correction", "fa6s.eraser", "Ctrl+Shift+B", isobaric.open_dialog),
        ("Isotope Masses", "fa6s.crosshairs", None, isotope_masses.open_isotope_masses),
        ("Add/Edit Element PT", "fa6s.atom", "Ctrl+T", lambda window: window.show_periodic_table()),
        ("Mass Fraction Calculator", "fa6s.calculator", "Ctrl+Shift+M", calibration.open_mass_fractions),
        ("Sensitivity", "fa6s.gear", "Ctrl+Shift+I", calibration.open_sensitivity),
        ("Dilution Factor", "fa6s.flask", "Ctrl+Shift+D", open_dilution_factor_dialog),
        ("Check the Signals", "fa6s.chart-line", None,
         lambda window: window.warnings.look_again()),
        None,
        ("Settings…", "fa6s.gear", "Ctrl+,", open_settings),
    )),
    "View": ("fa6s.eye", (
        ("Toggle Sidebar", "fa6s.bars", "Ctrl+\\", lambda window: window.sidebar.toggle()),
        ("Results", "fa6s.table-list", "Ctrl+R", lambda window: window.show_results()),
        None,
        ("Show Application Log", "fa6s.file-lines", "Ctrl+Shift+L", logging_manager.show_log_window),
    )),
    "Help": ("fa6s.circle-question", (
        ("Welcome Screen", "fa6s.house", None, session.show_welcome),
        None,
        ("User Guide", "fa6s.book", None, lambda window: window.help_manager.show_user_guide()),
        ("Detection Methods", "fa6s.magnifying-glass", None,
         lambda window: window.help_manager.show_detection_methods()),
        ("Equations", "fa6s.sliders", None, lambda window: window.help_manager.show_calibration_methods()),
        None,
        ("Check for Updates…", "fa6s.cloud-arrow-down", None,
         lambda window: window._update_checker.check(silent=False)),
        None,
        ("Report a Bug…", "fa6s.bug", None, show_bug_report_dialog),
        None,
        ("About IsotopeTrack", "fa6s.circle-info", None, lambda window: window.help_manager.show_about()),
    )),
}
"""The icon of each menu and its commands: name, icon, shortcut, and what is called with
the window. None is a line between two commands."""


class MenuBar(QMenuBar):
    """The menus of a main window. Their commands do nothing while the app is busy.

    Attributes:
        commands (dict[str, QAction]): The commands, by name.
    """

    def __init__(self, window):
        """Build the menus.

        Args:
            window (MainWindow): Window that the commands work on; held weakly.
        """
        super().__init__(window)
        self._window = weakref.ref(window)
        self.commands = {}
        self._icons = []
        for title, (icon, entries) in MENUS.items():
            menu = self.addMenu(title)
            self._icons.append((menu, icon))
            if title == "Edit":
                menu.aboutToShow.connect(self._look_for_a_step)
            for entry in entries:
                if entry is None:
                    menu.addSeparator()
                else:
                    menu.addAction(self._command(*entry))
        self.commands["Settings…"].setMenuRole(QAction.MenuRole.PreferencesRole)
        self.allow_undo(False, False)

    def _look_for_a_step(self):
        """See whether something changed a moment ago, which can be undone too."""
        self._window()._undo_manager.look_now()

    def _command(self, name, icon, shortcut, start):
        action = QAction(name, self)
        if shortcut is not None:
            action.setShortcut(QKeySequence(shortcut))
        action.triggered.connect(unless_busy(lambda: start(self._window())))
        self.commands[name] = action
        self._icons.append((action, icon))
        return action

    def allow_undo(self, undo, redo):
        """Say whether there is something to undo and to redo.

        Args:
            undo (bool): There is an earlier state.
            redo (bool): There is a later one.
        """
        self.commands["Undo"].setEnabled(undo)
        self.commands["Redo"].setEnabled(redo)

    def apply_theme(self):
        """Use the colours of the current theme."""
        for item, icon in self._icons:
            item.setIcon(qta.icon(icon, color=theme.palette.text_primary))
