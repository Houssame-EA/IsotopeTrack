"""The isobaric correction of the signals, as the user starts it: opening its dialog, applying and reverting it."""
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


def apply(window, samples=None, corrections=None):
    """Replace signals with corrected ones, see :meth:`app.isobaric.IsobaricCorrector.apply`.

    Args:
        window (MainWindow): The main window.
        samples (list[str] | None): Samples to correct, all of them when None.
        corrections (list | None): Corrections to use, all that apply when None.

    Returns:
        int: Number of signals that changed.
    """
    changed, cleared = window.isobaric_corrector.apply(samples, corrections)
    _show_cleared(window, cleared, "applied")
    return changed


def revert(window, samples=None):
    """Take back the measured signals, see :meth:`app.isobaric.IsobaricCorrector.revert`.

    Args:
        window (MainWindow): The main window.
        samples (list[str] | None): Samples to restore, all corrected ones when
            None.
    """
    _show_cleared(window, window.isobaric_corrector.revert(samples), "reverted")


def _show_cleared(window, samples, done):
    """Show that nothing is detected any more in samples whose signals changed.

    Args:
        window (MainWindow): The main window.
        samples (Collection[str]): Their names.
        done (str): What happened to the correction.
    """
    if not samples:
        return
    window.show_open_sample()
    window.results_canvas.mark(samples)
    window.set_status(f"Isobaric correction {done} — previous peak detection "
                      "results were cleared. Run Detect Peaks again.")
