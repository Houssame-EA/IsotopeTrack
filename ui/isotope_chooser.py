"""The periodic table of a main window, in which the isotopes are chosen."""
from __future__ import annotations

import weakref

import shiboken6
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QMessageBox

from app import sample_info
from ui.dialogs import isotope_masses as isotope_masses_window
from widget.periodic_table_widget import PeriodicTableWidget


def mark_isotopes(table, chosen):
    """Mark isotopes in a periodic table: those of a selection and no others.

    Args:
        table (PeriodicTableWidget): The table.
        chosen (dict[str, list[float]]): Masses by element symbol.
    """
    for symbol, button in table.buttons.items():
        display = button.isotope_display
        if not display:
            continue
        first, *others = chosen.get(symbol) or [None]
        if first is None:
            if display.selected_isotopes:
                display.clear_selection()
            continue
        display.select_preferred_isotope(first)
        for mass in others:
            if (symbol, mass) not in display.selected_isotopes and mass in display.mass_labels:
                display.on_isotope_clicked(display.mass_labels[mass], mass)


class IsotopeChooser:
    """Keeps the periodic table in step with the samples and their isotopes.

    Attributes:
        table (PeriodicTableWidget | None): The table, None until it is needed.
        waiting (bool): The table shows as soon as the user comes back from a
            calibration window.
    """

    def __init__(self, window):
        """Make the chooser, still without a table.

        Args:
            window (MainWindow): Window that the isotopes are chosen for; held
                weakly.
        """
        self._window = weakref.ref(window)
        self.table = None
        self.waiting = False

    def prepare(self):
        """Make the table if there is none, and tell it what was measured.

        Returns:
            PeriodicTableWidget: The table.
        """
        window = self._window()
        if self.table is None:
            self.table = PeriodicTableWidget()
            self.table.selection_confirmed.connect(window.handle_isotopes_selected)
            self.table.offer_masses(self._open_masses)
        self.table.mass_rules = window.mass_rules
        if window.all_masses:
            self.table.update_available_masses(window.all_masses)
        return self.table

    def follow_masses(self):
        """Offer the isotopes that have a signal with other mass rules, and only those."""
        if self.table is not None:
            self.prepare()
            self.mark_selection()

    def _open_masses(self):
        """Open the window with the masses of the isotopes, on top of the table."""
        isotope_masses_window.open_isotope_masses(self._window(), self.table)

    def mark_selection(self):
        """Mark the chosen isotopes in the table, and no others."""
        if self.table is not None:
            mark_isotopes(self.table, self._window().selected_isotopes)

    def follow_sample(self):
        """Tell the table which sample is open, and what was measured in it.

        This takes a while, so it is only done for a table that is on screen
        or about to be shown.
        """
        window = self._window()
        sample = window.samples.get(window.current_sample) or next(iter(window.samples.values()), None)
        if sample is not None:
            sample_info.complete(sample)
        self.table.set_sample_context(
            sample.name if sample is not None else None, sample_info.masses(sample),
            sample_info.blanking(sample), acquisition=sample_info.acquisition(sample))

    def follow_sample_on_screen(self):
        """The same after another sample was opened, for a table that is on screen."""
        if self.table is not None and self.table.isVisible():
            self.follow_sample()

    def show(self):
        """Show the table to a user who wants to choose other isotopes."""
        window = self._window()
        window.user_action_logger.log_dialog_open("Periodic Table", "Element Selection")
        if not window.all_masses:
            QMessageBox.warning(window, "No Data Loaded",
                                "Please load data files first before opening the periodic table.")
            return
        if self.table is None:
            self.prepare()
            self.mark_selection()
        self._open()

    def _open(self):
        self.waiting = False
        self.follow_sample()
        self.table.show()
        self.table.raise_()

    def show_after_import(self):
        """Show the table for new samples.

        Someone who works in a calibration window sees it on coming back to
        the main window, and not at all after choosing the isotopes there.
        """
        window = self._window()
        if self.table is None:
            self.prepare()
            self.mark_selection()
        else:
            self.prepare().validate_selections_against_new_range()
        sensitivity = window.ionic_calibration_window
        if sensitivity is not None:
            sensitivity.update_periodic_table()
        if window._isotopes_waiting is not None:
            return
        self.waiting = True
        if not self._works_in_calibration():
            self.show_waiting()

    def _works_in_calibration(self):
        """Whether a calibration window is open and the main window is not in front."""
        window = self._window()
        return not window.isActiveWindow() and any(
            other is not None and other.isVisible() and not other.isMinimized()
            for other in (window.ionic_calibration_window, window.transport_rate_window))

    def show_soon(self):
        """Show the table that waits, once the present event is handled."""
        window = self._window()
        if window is not None and shiboken6.isValid(window):
            QTimer.singleShot(0, window, self.show_waiting)

    def show_waiting(self):
        """Show the table when it waits for the user."""
        window = self._window()
        if window is not None and shiboken6.isValid(window) and self.waiting and self.table:
            self._open()

    def close(self):
        """Close the table for good, with its window."""
        self.waiting = False
        if self.table is not None:
            self.table.close()
            self.table = None
