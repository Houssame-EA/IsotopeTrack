"""Opening the isobaric correction dialog from the main window."""
from __future__ import annotations

from PySide6.QtWidgets import QMessageBox


def open_dialog(window):
    """Open the isobaric correction dialog, reusing a single instance.

    The dialog is created once and kept on ``window._isobaric_dialog``, then
    refreshed on every later opening. Creating a new one each time crashed on
    close: Python garbage-collected the dialog inside the menu-action handler
    and the scene of its pyqtgraph plot was freed twice under PySide6.

    Args:
        window: The main window.
    """
    if not window.selected_isotopes or not window.data_by_sample:
        QMessageBox.warning(window, "Isobaric Correction", "Load data and select elements first.")
        return
    from widget.isobaric_correction_dialog import IsobaricCorrectionDialog
    dlg = getattr(window, '_isobaric_dialog', None)
    if dlg is None:
        dlg = IsobaricCorrectionDialog(window)
        window._isobaric_dialog = dlg
    else:
        dlg.reload()
    dlg.exec()
