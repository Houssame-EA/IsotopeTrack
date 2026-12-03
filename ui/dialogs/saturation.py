"""Button, menu and settings dialog of the detector non-linearity filter.

The filter itself is :class:`app.saturation.SaturationFilter`, reached as
``window.saturation_filter``. These functions take the main window, show or
change the filter's state, and refresh the window afterwards.
"""
from __future__ import annotations

from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QVBoxLayout,
)

from results.shared_plot_utils import release_window


def update_button_text(window):
    """Show the filter's state and FWHM threshold on its button.

    Args:
        window: The main window.
    """
    if not hasattr(window, 'saturation_filter_button'):
        return
    f = window.saturation_filter
    state = "ON" if f.enabled else "OFF"
    window.saturation_filter_button.setText(
        f"Non-linearity Filter: {state} (FWHM > {f.fwhm_ms:g} ms)")


def sync_button(window):
    """Match the button to the filter's state without triggering it, e.g. after loading a project.

    Args:
        window: The main window.
    """
    if not hasattr(window, 'saturation_filter_button'):
        return
    window.saturation_filter_button.blockSignals(True)
    window.saturation_filter_button.setChecked(bool(window.saturation_filter.enabled))
    window.saturation_filter_button.blockSignals(False)
    update_button_text(window)


def on_toggled(window, checked):
    """Switch the filter on or off from its button.

    Args:
        window: The main window.
        checked (bool): New button state.
    """
    f = window.saturation_filter
    f.enabled = bool(checked)
    if checked:
        n = f.apply()
        excl_ms = f.excluded_time() * 1000.0
        msg = (f"Non-linearity filter ON (FWHM > {f.fwhm_ms:g} ms): "
               f"{n} particle event(s) excluded, "
               f"{excl_ms:.1f} ms removed from the analysis time")
    else:
        n = f.restore()
        msg = f"Non-linearity filter OFF: {n} particle event(s) restored"
    window.status_label.setText(msg)
    window.user_action_logger.log_action(
        'ANALYSIS', 'Non-linearity filter toggled',
        {'enabled': f.enabled, 'threshold_ms': f.fwhm_ms, 'affected_particles': n})
    update_button_text(window)
    window.unsaved_changes = True
    window._refresh_after_saturation_change()


def show_menu(window, pos):
    """Show the right-click menu of the filter's button.

    Args:
        window: The main window.
        pos (QPoint): Local position of the context menu request.
    """
    f = window.saturation_filter
    menu = QMenu(window)

    configure_action = QAction("Configure filter…", window)
    configure_action.triggered.connect(window.configure_saturation_filter)
    menu.addAction(configure_action)

    highlight_action = QAction("Highlight filtered particles in plot", window)
    highlight_action.setCheckable(True)
    highlight_action.setChecked(f.highlight)

    def _set_highlight(state):
        f.highlight = bool(state)
        f.save_settings()
        window._refresh_after_saturation_change()

    highlight_action.toggled.connect(_set_highlight)
    menu.addAction(highlight_action)

    menu.addSeparator()
    n_filtered = sum(
        len(plist)
        for store in window.saturation_filtered_peaks.values()
        for plist in store.values())
    excl_ms = f.excluded_time() * 1000.0
    info_action = QAction(
        f"Excluded: {n_filtered} event(s), "
        f"{excl_ms:.1f} ms of analysis time (current sample)", window)
    info_action.setEnabled(False)
    menu.addAction(info_action)

    menu.exec(window.saturation_filter_button.mapToGlobal(pos))


def _spin_row(layout, label, spin):
    row = QHBoxLayout()
    row.addWidget(QLabel(label))
    row.addWidget(spin)
    row.addStretch()
    layout.addLayout(row)


def configure(window):
    """Open the filter's settings dialog and apply the new settings.

    The criteria are the maximum peak FWHM, the minimum SNR, the minimum
    flat-top width ratio and the level at which the top width is measured.
    When the filter is on, it is re-evaluated immediately.

    Args:
        window: The main window.
    """
    f = window.saturation_filter
    dialog = QDialog(window)
    dialog.setWindowTitle("Detector Non-linearity Filter Settings")
    layout = QVBoxLayout(dialog)

    info = QLabel(
        "Events recorded under non-linear detector response are\n"
        "identified from the peak shape: the response stays wide at\n"
        "the top instead of narrowing like a normal particle\n"
        "transient. When any isotope shows such a peak, the whole\n"
        "time window of the event is excluded for ALL isotopes, and\n"
        "the excluded time is subtracted from the analysis time used\n"
        "for particle number concentrations.")
    info.setWordWrap(True)
    layout.addWidget(info)

    spin = QDoubleSpinBox()
    spin.setRange(0.001, 100000.0)
    spin.setDecimals(3)
    spin.setSuffix(" ms")
    spin.setValue(f.fwhm_ms)
    _spin_row(layout, "Maximum peak FWHM:", spin)

    snr_spin = QDoubleSpinBox()
    snr_spin.setRange(1.0, 100000.0)
    snr_spin.setDecimals(1)
    snr_spin.setToolTip(
        "Non-linearity events are large by definition. Peaks below\n"
        "this signal-to-threshold ratio are never flagged, even if\n"
        "their width estimate is noisy.")
    snr_spin.setValue(f.min_snr)
    _spin_row(layout, "Minimum peak SNR to flag:", snr_spin)

    flat_spin = QDoubleSpinBox()
    flat_spin.setRange(0.0, 1.0)
    flat_spin.setSingleStep(0.05)
    flat_spin.setDecimals(2)
    flat_spin.setToolTip(
        "Healthy transients narrow sharply toward the apex (Gaussian\n"
        "at the 90 percent level: 0.39); a non-linear response stays\n"
        "wide at the top (ratio toward 1). Set to 0 to disable.")
    flat_spin.setValue(f.flat_ratio)
    _spin_row(layout, "Minimum flat-top ratio (W_top/FWHM):", flat_spin)

    frac_spin = QDoubleSpinBox()
    frac_spin.setRange(50.0, 99.0)
    frac_spin.setSingleStep(5.0)
    frac_spin.setDecimals(0)
    frac_spin.setSuffix(" %")
    frac_spin.setToolTip(
        "Level at which the top width is measured. 90 percent gives\n"
        "the best shape discrimination at short dwell times; lower\n"
        "levels make the ratio larger and noisier for narrow peaks\n"
        "(Gaussian reference: 0.39 at 90, 0.57 at 80). Adjust the\n"
        "flat-top ratio threshold accordingly if you change this.")
    frac_spin.setValue(f.top_frac * 100.0)
    _spin_row(layout, "Top width measured at (% of max):", frac_spin)

    highlight_cb = QCheckBox("Highlight filtered particles in the plot")
    highlight_cb.setChecked(f.highlight)
    layout.addWidget(highlight_cb)

    buttons = QHBoxLayout()
    buttons.addStretch()
    ok_btn = QPushButton("OK")
    cancel_btn = QPushButton("Cancel")
    ok_btn.clicked.connect(dialog.accept)
    cancel_btn.clicked.connect(dialog.reject)
    buttons.addWidget(ok_btn)
    buttons.addWidget(cancel_btn)
    layout.addLayout(buttons)

    result = dialog.exec()
    release_window(dialog)
    if result != QDialog.DialogCode.Accepted:
        return

    f.fwhm_ms = float(spin.value())
    f.min_snr = float(snr_spin.value())
    f.flat_ratio = float(flat_spin.value())
    f.top_frac = float(frac_spin.value()) / 100.0
    f.highlight = highlight_cb.isChecked()
    f.save_settings()

    window.user_action_logger.log_action(
        'ANALYSIS', 'Non-linearity filter configured',
        {'threshold_ms': f.fwhm_ms, 'min_snr': f.min_snr, 'flat_ratio': f.flat_ratio,
         'top_frac': f.top_frac, 'highlight': f.highlight})

    if f.enabled:
        n = f.apply()
        window.status_label.setText(
            f"Non-linearity filter updated (FWHM > {f.fwhm_ms:g} ms): "
            f"{n} particle event(s) excluded")
        window.unsaved_changes = True
    update_button_text(window)
    window._refresh_after_saturation_change()
