"""Opening the calibration windows from the main window.

The transport rate and the sensitivity windows are created the first time they
are asked for and kept after that. A new one is filled with the calibration
of the open project, if it has one. What the user calibrates goes to
:mod:`app.calibration`.
"""
from __future__ import annotations

import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from calibration_methods import calibration_registry
from calibration_methods.ionic_CAL import IonicCalibrationWindow
from calibration_methods.TE import TransportRateCalibrationWindow
from core.calibration.sensitivity import SENSITIVITY
from results.shared_plot_utils import release_window
from save_export.calibration_store import ionic_fingerprint, read_ionic_data
from ui.busy_lock import busy_while
from widget.calibration_info import CalibrationInfoDialog

_itk_log = logging.getLogger("IsotopeTrack.ui.dialogs.calibration")


def open_transport_rate(window):
    """Open the transport rate window.

    Args:
        window (MainWindow): The main window.
    """
    window.user_action_logger.log_dialog_open('Transport Rate Calibration', 'Calibration Window')
    if window.transport_rate_window is None:
        window.transport_rate_window = TransportRateCalibrationWindow(
            selected_methods=calibration_registry.default_transport_labels(), parent=window)
        window.transport_rate_window.calibration_completed.connect(window.handle_calibration_result)
        _restore_transport_rate(window)
    dialog = window.transport_rate_window
    dialog._load_flow_rate()
    dialog.showMaximized()
    dialog.raise_()


@busy_while("Opening the transport rate calibration", delay=0.25)
def _restore_transport_rate(window):
    """Fill the new transport rate window from the open project.

    Args:
        window (MainWindow): The main window.
    """
    state = getattr(window, '_te_saved_state', None)
    if not state:
        return
    dialog = window.transport_rate_window
    dialog.hide()
    bar, label = window.progress_bar, window.status_label
    work_before = (bar.value(), label.text()) if bar.isVisible() else None
    label.setText("Opening transport efficiency calibration from the project…")
    bar.setValue(0)
    bar.setVisible(True)
    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    QApplication.processEvents()
    try:
        _restore_methods(window, dialog, state)
        window._te_saved_state = None
    except Exception:
        _itk_log.exception("Could not restore the transport efficiency calibration from the project")
    finally:
        QApplication.restoreOverrideCursor()
        if work_before is not None:
            bar.setValue(work_before[0])
            label.setText(work_before[1])
        else:
            bar.setValue(100)
            bar.setVisible(False)
            label.setText("Transport efficiency calibration restored from the project")


def _restore_methods(window, dialog, state):
    """Give each transport rate method what the project holds for it.

    Args:
        window (MainWindow): The main window.
        dialog (TransportRateCalibrationWindow): The new window.
        state (dict): The saved session: ``liquid``, ``number`` and ``mass``,
            and the ``method`` that was shown.
    """
    project = window._project_filepath
    index = getattr(window, '_te_saved_index', None) or {}
    methods = dialog._method_widgets
    if state.get('liquid'):
        methods["Liquid weight"].restore_project_state(state['liquid'])
    window.progress_bar.setValue(5)

    slow = [name for name in ('number', 'mass') if state.get(name)]

    def share_of(name):
        """Progress callback that maps one method's 0–1 onto its share of the bar."""
        share = 95.0 / len(slow)
        start = 5.0 + share * slow.index(name)

        def report(fraction, message):
            window.progress_bar.setValue(int(start + share * max(0.0, min(1.0, fraction))))
            window.status_label.setText(message)
            QApplication.processEvents()
        return report

    if 'number' in slow:
        methods["Number based"].restore_project_state(
            state['number'], project, index.get('number') or {}, progress=share_of('number'))
    if 'mass' in slow:
        methods["Mass based"].restore_project_state(
            state['mass'], project, index.get('mass') or {}, index.get('mass_ionic') or {},
            progress=share_of('mass'))
    shown = dialog.method_combo.findText(state.get('method') or "")
    if shown >= 0:
        dialog.method_combo.setCurrentIndex(shown)


def open_sensitivity(window):
    """Open the sensitivity window, with the isotopes and results of the project.

    Args:
        window (MainWindow): The main window.
    """
    window.user_action_logger.log_dialog_open('Ionic Calibration', 'Calibration Window')
    if window.ionic_calibration_window is None:
        window.ionic_calibration_window = IonicCalibrationWindow(window)
        window.ionic_calibration_window.calibration_completed.connect(window.handle_calibration_result)
        window.ionic_calibration_window.method_preference_changed.connect(window.update_method_preferences)
        window.ionic_calibration_window.isotopes_selection_changed.connect(
            window._isotopes_chosen_in_calibration)
        _restore_sensitivity(window)

    dialog = window.ionic_calibration_window
    chosen = window.selected_isotopes if window._isotopes_waiting is None else window._isotopes_waiting
    dialog.selected_isotopes = chosen.copy()
    if window.all_masses is not None:
        dialog.all_masses = window.all_masses
        dialog.update_periodic_table()
    dialog.update_table_columns()
    dialog.update_plot_isotope_combo()
    if SENSITIVITY in window.calibration.results:
        dialog.calibration_results = window.calibration.results[SENSITIVITY]
        dialog.update_element_isotope_combo()
        if dialog.element_isotope_combo.count() > 0:
            dialog.element_isotope_combo.setCurrentIndex(0)
            dialog.display_selected_calibration(dialog.element_isotope_combo.currentText())
    dialog.showMaximized()
    dialog.raise_()


@busy_while("Opening the sensitivity calibration", delay=0.25)
def _restore_sensitivity(window):
    """Fill the new sensitivity window from the open project.

    Args:
        window (MainWindow): The main window.
    """
    state = getattr(window, '_ionic_saved_state', None)
    if not state:
        return
    dialog = window.ionic_calibration_window
    try:
        data = read_ionic_data(
            window._project_filepath, getattr(window, '_ionic_saved_entries', None) or {}, state)
        dialog.restore_project_state(state, data)
        window._ionic_saved_fingerprint = ionic_fingerprint(dialog.data, dialog.folder_paths)
        window._ionic_saved_state = None
    except Exception:
        _itk_log.exception("Could not restore the sensitivity calibration from the project")


def show_information(window):
    """Show the results of every calibration.

    The transport rate methods to average are chosen there as well.

    Args:
        window (MainWindow): The main window.

    Returns:
        bool: True when the user chose other transport rate methods.
    """
    calibration = window.calibration
    before = calibration.methods_in_use(), calibration.transport_rate
    dialog = CalibrationInfoDialog(
        calibration.results, calibration.transport_methods, calibration.chosen_fits, window)
    dialog.exec()
    release_window(dialog)
    return before != (calibration.methods_in_use(), calibration.transport_rate)


def open_mass_fractions(window):
    """Open the mass fraction calculator for the selected isotopes.

    Args:
        window (MainWindow): The main window.
    """
    window.user_action_logger.log_dialog_open('Mass Fraction Calculator', 'Calculator')
    if not window.selected_isotopes:
        QMessageBox.warning(window, "No Elements Selected",
                            "Please select elements from the periodic table first.")
        return
    if not window.compound_db.is_loaded:
        window.compound_db.auto_load_csv()
    from tools.mass_fraction_calculator import MassFractionCalculator
    calculator = MassFractionCalculator(
        window.selected_isotopes, window.periodic_table_info, window.compound_db, window)
    calculator.mass_fractions_updated.connect(window.handle_mass_fractions_updated)
    calculator.exec()
