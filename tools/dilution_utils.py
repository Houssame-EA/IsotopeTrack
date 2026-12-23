"""Dilution factor UI: the per-sample editor dialog and the one-time prompt.

The underlying calculations (dilution detection, effective volume,
particles/mL, etc.) live in ``utils/dilution.py``. This module only builds
the Qt dialogs and menu hints.
"""
from PySide6.QtCore import QPropertyAnimation, QSettings
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QDialogButtonBox, QGraphicsOpacityEffect, QLabel,
    QMessageBox, QVBoxLayout,
)
from results.shared_plot_utils import release_window
from tools.theme import dialog_qss, theme
import logging

from utils.dilution import has_transport_rate, normalize_factor
from widget.dilution_fields import DilutionList

_itk_log = logging.getLogger("IsotopeTrack.tools.dilution_utils")


def open_dilution_factor_dialog(window):
    """Open the per sample dilution factor editor for a window."""
    samples = list(getattr(window, 'data_by_sample', {}).keys())
    if not samples:
        QMessageBox.information(window, "No Samples",
                                "Import data before setting dilution factors.")
        return
    dialog = DilutionFactorDialog(window, samples)
    dialog.exec()
    release_window(dialog)


def dilutions_changed(window, samples):
    """Update the open canvases after the dilution of some samples was changed.

    Args:
        window: The main window owning the samples.
        samples (set[str]): The changed samples. Batch nodes in the other
            windows' canvases update too, since they may hold them.
    """
    if not samples:
        return
    windows = {w for w in QApplication.topLevelWidgets() if hasattr(w, 'canvas_results_dialog')}
    for shown in windows | {window}:
        canvas = getattr(shown, 'canvas_results_dialog', None)
        if canvas is not None:
            canvas.refresh_data(set(samples) if shown is window else set())


def maybe_prompt_dilution(window):
    """Show a one time prompt inviting dilution correction of particles per mL.

    The prompt appears when a transport rate is available, no sample has a
    dilution factor set, and the user has not chosen to hide it. When declined,
    the Tools menu is highlighted to indicate where the factor is entered.
    """
    if not has_transport_rate(window):
        return
    settings = QSettings("IsotopeTrack", "IsotopeTrack")
    if settings.value("hide_dilution_prompt", False, type=bool):
        return
    dilutions = getattr(window, 'sample_dilutions', {}) or {}
    if any(normalize_factor(v) > 1.0 for v in dilutions.values()):
        return
    box = QMessageBox(window)
    box.setIcon(QMessageBox.Information)
    box.setWindowTitle("Correct Particles per mL?")
    box.setText("A transport rate is available, so particle concentrations "
        "(particles/mL) can be reported.\n\n"
        "If your samples were diluted, enter the dilution of each one under "
        "Tools → Dilution Factor. The figures then update by themselves.")
    dont_show = QCheckBox("Don't show this message again")
    box.setCheckBox(dont_show)
    open_btn = box.addButton("Open Dilution Factor", QMessageBox.AcceptRole)
    box.addButton("Later", QMessageBox.RejectRole)
    box.exec()
    release_window(box)
    if dont_show.isChecked():
        settings.setValue("hide_dilution_prompt", True)
    if box.clickedButton() is open_btn:
        open_dilution_factor_dialog(window)
    else:
        highlight_tools_menu(window)


def highlight_tools_menu(window):
    """Briefly animate the Tools menu to indicate where dilution is entered."""
    from PySide6.QtWidgets import QMenuBar
    menu_bar = window.menuBar()
    if not isinstance(menu_bar, QMenuBar):
        # Defensive: PySide6 can return a stale QWidgetItem wrapper; skip the
        # cosmetic animation rather than crash.
        return
    tools_action = None
    for action in menu_bar.actions():
        if action.text() == "Tools":
            tools_action = action
            break
    if tools_action is None:
        return
    rect = menu_bar.actionGeometry(tools_action)
    indicator = QLabel(menu_bar)
    indicator.setText("▲ Dilution Factor here")
    indicator.setStyleSheet(
        "color: #B45309; font-weight: bold; background: transparent;")
    indicator.adjustSize()
    indicator.move(rect.left(), rect.bottom())
    indicator.show()
    effect = QGraphicsOpacityEffect(indicator)
    indicator.setGraphicsEffect(effect)
    anim = QPropertyAnimation(effect, b"opacity", window)
    anim.setDuration(2400)
    anim.setKeyValueAt(0.0, 0.0)
    anim.setKeyValueAt(0.2, 1.0)
    anim.setKeyValueAt(0.8, 1.0)
    anim.setKeyValueAt(1.0, 0.0)
    anim.setLoopCount(2)
    anim.finished.connect(indicator.deleteLater)
    anim.start(QPropertyAnimation.DeleteWhenStopped)
    window._dilution_hint_anim = anim


class DilutionFactorDialog(QDialog):
    """The dilution of every sample of a main window."""

    def __init__(self, main_window, sample_names):
        """Build the dialog.

        Args:
            main_window (Any): Window owning the samples.
            sample_names (list): The samples.
        """
        super().__init__(main_window)
        self.main_window = main_window
        self.setWindowTitle("Dilution Factor")
        self.resize(640, 560)
        lay = QVBoxLayout(self)
        info = QLabel(
            "Particles/mL is multiplied by the dilution of its sample, in the figures and in the "
            "export. Click rows to highlight them (Shift for a range, ⌘/Ctrl to add), type a "
            "dilution and apply it to all of them.")
        info.setWordWrap(True)
        lay.addWidget(info)
        self.list = DilutionList(main_window, sample_names)
        lay.addWidget(self.list, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self.setStyleSheet(dialog_qss(theme.palette))

    def _save(self):
        """Store the dilutions and update the open canvases."""
        changed = self.list.save()
        _itk_log.info("Dilution Factor saved: %d of %d samples changed",
                      len(changed), len(self.list.samples))
        self.accept()
        dilutions_changed(self.main_window, changed)
