"""The panel with the detection settings of the open sample and Detect Peaks.

The settings belong to the samples, see :mod:`app.detection`. The table shows
those of the open sample, and what the user changes is stored at once.
"""
from __future__ import annotations

import logging
import weakref

import qtawesome as qta
from PySide6.QtCore import QEvent, QSignalBlocker, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QGuiApplication
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from app import detection
from app.window_attributes import forward_attributes
from core.detection.settings import DEFAULT_SIGMA, OFTEN_MISSING, default_settings
from tools.parameters_table import (
    COL_ALPHA,
    COL_METHOD,
    COL_SIGMA,
    COLUMN_OF,
    SIGMA_HIGHLIGHT_DARK,
    SIGMA_HIGHLIGHT_LIGHT,
    ParametersModel,
    ParametersTableView,
)
from tools.theme import (
    groupbox_qss,
    parameters_table_qss,
    primary_button_qss,
    secondary_action_button_qss,
    theme,
    tier_colors,
)
from ui import icons
from ui.attention import set_attention
from ui.busy_lock import busy
from ui.dialogs.batch_settings import BatchSettingsDialog
from ui.dialogs import saturation as saturation_ui
from ui.dialogs.multi_signal import MultiSignalDialog
from ui.panels.coincidence import CoincidenceChoice
from ui.widgets.foldable import FoldableBox
from ui.widgets.no_wheel import NoWheelSpinBox
from widget.windows import release_window
from widget.wrap_row import EqualButtonRow, WrapRow

_itk_log = logging.getLogger("IsotopeTrack.ui.panels.detection")

ATTENTION_MS = 1500
"""How often the panel looks whether an isotope waits for a detection."""

DETECT_TIP = ("Left-click: detect the isotopes whose settings changed.\n"
              "Right-click: detect the current sample or element again.")

install_window_attributes = forward_attributes("detection_panel", {
    "parameters_table": "table",
    "saturation_filter_button": "saturation_filter_button",
})
"""Class decorator: the widgets of the panel that the main window shows by name."""


def _close_to_noise(peaks):
    """Whether at least 90 % of 10 or more peaks are hardly above the threshold.

    Args:
        peaks (list[dict] | None): Peaks of an isotope.

    Returns:
        bool: True when the user should look at the settings of the isotope.
    """
    count = len(peaks or ())
    return count >= 10 and 10 * sum(peak.get("SNR", 0) <= 1.1 for peak in peaks) >= 9 * count


def _count(jobs):
    """How many isotopes some detection jobs have, over all their samples."""
    return sum(map(len, jobs.values()))


class DetectionPanel(FoldableBox):
    """The detection settings of the open sample, and the buttons of the detection."""

    gets_room = True

    def __init__(self, window):
        """Build the panel, still without isotopes.

        Args:
            window (MainWindow): Window that the panel is part of; held weakly.
        """
        super().__init__("Particle peak detection parameters", "detection")
        self._window = weakref.ref(window)
        self._together = None
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(10, 15, 10, 10)
        layout.addWidget(WrapRow([self._build_search(), self._build_sigma(),
                                  self._build_single_ion(window), self._build_coincidence(window)],
                                 spacing=20))
        layout.addWidget(self._build_table(window))
        layout.addWidget(self._build_buttons())

        self._timer = QTimer(self)
        self._timer.setInterval(ATTENTION_MS)
        self._timer.timeout.connect(self.update_attention)
        self._timer.start()
        self.restore_fold()

    @staticmethod
    def _group():
        """A part of the row above the table, which stays on one line."""
        group = QWidget()
        group.setObjectName("paramToolbarGroup")
        group.setStyleSheet("QWidget#paramToolbarGroup { background: transparent; }")
        layout = QHBoxLayout(group)
        layout.setContentsMargins(0, 0, 0, 0)
        return group, layout

    def _build_search(self):
        group, layout = self._group()
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText("Filter elements...")
        self.search_box.setMinimumWidth(160)
        self.search_box.textChanged.connect(self._filter_rows)
        layout.addWidget(QLabel("Search:"))
        layout.addWidget(self.search_box)
        return group

    def _build_sigma(self):
        group, layout = self._group()
        self.sigma_spinbox = NoWheelSpinBox()
        self.sigma_spinbox.setRange(0.01, 2.0)
        self.sigma_spinbox.setDecimals(3)
        self.sigma_spinbox.setValue(DEFAULT_SIGMA)
        self.sigma_spinbox.setSingleStep(0.01)
        self.sigma_spinbox.setToolTip(
            "Global sigma value for the Compound Poisson LogNormal calculation.\n"
            "In 'Global' mode this applies to every isotope.\n"
            "In 'Per-Isotope' mode it is used as fallback for isotopes without SIA data.")
        self.sigma_spinbox.setFixedWidth(80)
        self.sigma_spinbox.valueChanged.connect(self._sigma_changed)

        self.sigma_global_radio = QRadioButton("Global")
        self.sigma_global_radio.setToolTip("Apply one sigma value to every isotope.")
        self.sigma_global_radio.setChecked(True)
        self.sigma_global_radio.toggled.connect(self._sigma_mode_changed)
        self.sigma_per_isotope_radio = QRadioButton("Per-Isotope")
        self.sigma_per_isotope_radio.setToolTip(
            "Use per-isotope sigma from the SIA (falls back to global for unmatched isotopes).\n"
            "You can also edit each isotope's sigma directly in the table.")
        for widget in (QLabel("Sigma:"), self.sigma_spinbox, self.sigma_global_radio,
                       self.sigma_per_isotope_radio):
            layout.addWidget(widget)
        return group

    def _build_single_ion(self, window):
        group, layout = self._group()
        layout.addWidget(QLabel("Single-Ion Distribution:"))
        window.sia_manager.create_sia_buttons(layout)
        return group

    def _build_coincidence(self, window):
        self.coincidence = CoincidenceChoice(window)
        return self.coincidence

    def _build_table(self, window):
        self.table = ParametersTableView()
        self.table.setMinimumHeight(180)
        self.table.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.table.installEventFilter(self)
        self.table.cellClicked.connect(window.parameters_table_clicked)
        self.table.cellChanged.connect(self._setting_edited)
        return self.table

    def _build_buttons(self):
        self.batch_edit_button = QPushButton("Batch Edit Parameters")
        self.batch_edit_button.clicked.connect(self.edit_several)

        self.show_all_signals_button = QPushButton("Multi-Signal View")
        self.show_all_signals_button.setToolTip("Open multi-signal display with particle detection")
        self.show_all_signals_button.clicked.connect(self.show_all_signals)

        self.detect_button = QPushButton("Detect Peaks")
        self.detect_button.setToolTip(DETECT_TIP)
        self.detect_button.clicked.connect(self.detect)
        self.detect_button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.detect_button.customContextMenuRequested.connect(self._show_detect_menu)

        self.saturation_filter_button = QPushButton()
        self.saturation_filter_button.setCheckable(True)
        self.saturation_filter_button.setToolTip(
            "Exclude particles above the detector's linear range.\n"
            "When one point of a particle is higher than its isotope's limit\n"
            "(counts per point, from the peak width in the spectrum), the\n"
            "event is excluded for ALL isotopes (results, summary, exports),\n"
            "and its time is subtracted from the analysis time used for\n"
            "concentrations.\n\n"
            "Left-click: toggle the filter on/off.\n"
            "Right-click: limits per isotope and highlighting.")
        self.saturation_filter_button.toggled.connect(
            lambda on: saturation_ui.on_toggled(self._window(), on))
        self.saturation_filter_button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.saturation_filter_button.customContextMenuRequested.connect(
            lambda position: saturation_ui.show_menu(self._window(), position))

        self._icons = {
            self.batch_edit_button: "fa6s.list-check",
            self.show_all_signals_button: "fa6s.chart-column",
            self.detect_button: icons.DETECT,
            self.saturation_filter_button: "fa6s.filter",
        }
        return EqualButtonRow(list(self._icons))

    def apply_theme(self):
        """Use the colours of the current theme."""
        p = theme.palette
        self.setStyleSheet(groupbox_qss(p))
        self.table.setStyleSheet(parameters_table_qss(p))
        for button, icon in self._icons.items():
            main = button is self.detect_button
            button.setStyleSheet(primary_button_qss(p) if main else secondary_action_button_qss(p))
            button.setIcon(qta.icon(icon, color=p.text_inverse if main else p.text_primary))
        self.coincidence.apply_theme()
        ParametersModel.sigma_hl_color = (
            SIGMA_HIGHLIGHT_DARK if theme.is_dark else SIGMA_HIGHLIGHT_LIGHT)
        self._color_rows()
        self.table.viewport().update()

    def refresh(self):
        """Show the settings of the open sample, after they or its isotopes changed."""
        window = self._window()
        sample = window.current_sample
        if sample in window.data_by_sample:
            detection.add_settings(window, sample)
            detection.choose_alphas(window, sample, window.isotopes)
        self._show_rows()

    def _show_rows(self):
        """Show the settings as they are stored."""
        window = self._window()
        stored = window.sample_parameters.get(window.current_sample) or {}
        rows = []
        for isotope in detection.measured(window, window.current_sample):
            row = {**default_settings(window._global_sigma), **OFTEN_MISSING,
                   **stored.get(isotope.name, {})}
            rows.append({**row, "element_key": isotope.name, "element_label": isotope.name,
                         "_sigma_highlighted": detection.is_own_sigma(window, row["sigma"])})
        self.table.show_rows(rows)
        self._color_rows()
        self._filter_rows()
        self.coincidence.refresh()

        names = [row["element_key"] for row in rows]
        window.element_picker.set_elements([(name, name) for name in names])
        if window.open_isotope is not None:
            window.element_picker.set_current_key(window.open_isotope.name, emit=False)

    def _color_rows(self):
        """Mark the isotopes whose peaks are nearly all close to the noise."""
        window = self._window()
        peaks = window.sample_detected_peaks.get(window.current_sample) or {}
        tiers = tier_colors(theme.palette)
        marked = QBrush(QColor(tiers["critical"])), QBrush(QColor(tiers["text"]))
        for row in range(self.table.rowCount()):
            name = self.table.item(row, 0).text()
            background, text = marked if _close_to_noise(peaks.get(name)) else (QBrush(), QBrush())
            self.table.set_row_colors(row, bg=background, fg=text)

    def _filter_rows(self):
        """Show only the isotopes that have the text of the search box in their name."""
        wanted = self.search_box.text().strip().lower()
        for row in range(self.table.rowCount()):
            self.table.setRowHidden(row, wanted not in self.table.item(row, 0).text().lower())

    def _setting_edited(self, row, column):
        """Keep a setting that the user changed in the table.

        Args:
            row (int): Row of the isotope.
            column (int): Column of the setting.
        """
        window = self._window()
        sample = window.current_sample
        shown = self.table.get_row_params(row)
        name = shown["element_key"]
        values = {setting: shown[setting] for setting, place in COLUMN_OF.items() if place == column}
        if column == COL_ALPHA:
            values["alpha_user_set"] = True
        if column == COL_SIGMA:
            values["_sigma_from_sia"] = detection.is_own_sigma(window, shown["sigma"])
        if sample in window.data_by_sample and detection.change_settings(
                window, sample, name, values):
            window.user_action_logger.log_action(
                "PARAMETER_CHANGE", f"Changed parameters for {name}",
                {"element": name, "sample": sample, "new_parameters": values})
            if column == COL_SIGMA:
                window.status_label.setText(f"Sigma for {name} updated to {shown['sigma']:.3f}")
            if column == COL_METHOD:
                detection.choose_alphas(window, sample, [window.isotope_named(name)])
        self._show_rows()
        self.update_attention()
        window.warnings.refresh()

    def show_choices(self):
        """Show the sigma, its mode, the coincidence method and the linear-range filter.

        To be called when they changed elsewhere, such as in a project that was
        opened.
        """
        window = self._window()
        own = window._sigma_mode == "per_isotope"
        with QSignalBlocker(self.sigma_spinbox), QSignalBlocker(self.sigma_global_radio):
            self.sigma_spinbox.setValue(window._global_sigma)
            (self.sigma_per_isotope_radio if own else self.sigma_global_radio).setChecked(True)
        window.sia_manager.refresh_source_label()
        self.coincidence.refresh()
        saturation_ui.sync_button(window)

    def use_sigma(self, sigma):
        """Use a sigma for the samples, as if the user had typed it.

        Args:
            sigma (float): Spread of the counts of a single ion.
        """
        with QSignalBlocker(self.sigma_spinbox):
            self.sigma_spinbox.setValue(sigma)
        self._sigma_changed(self.sigma_spinbox.value())

    def _sigma_changed(self, sigma):
        """Use the sigma of the box, except for isotopes that may have and have their own."""
        window = self._window()
        detection.use_sigma(window, sigma, keep_own=window._sigma_mode == "per_isotope")
        self._show_rows()
        window.sia_manager.refresh_source_label()
        samples = window.sample_parameters
        window.status_label.setText(
            f"Updated sigma to {sigma:.3f} for {sum(map(len, samples.values()))} elements "
            f"across {len(samples)} samples")

    def _sigma_mode_changed(self, same_for_all):
        """Give all isotopes the same sigma, or let each one have its own."""
        window = self._window()
        manager = window.sia_manager
        window._sigma_mode = "global" if same_for_all else "per_isotope"
        window.unsaved_changes = True
        if same_for_all:
            detection.use_sigma(window, window._global_sigma)
            text = f"Sigma mode: Global ({window._global_sigma:.3f} applied to all isotopes)"
        elif manager.is_sia_loaded() and manager.per_mass_distributions:
            manager._assign_per_mass_sigma()
            text = "Sigma mode: Per-Isotope (SIA sigmas applied; edit cells to override)"
        else:
            text = ("Sigma mode: Per-Isotope (edit sigma cells directly; "
                    "load SIA for auto-assignment)")
        self._show_rows()
        self.update_attention()
        window.status_label.setText(text)

    def edit_several(self):
        """Let the user change the settings of several isotopes in several samples."""
        window = self._window()
        window.user_action_logger.log_dialog_open("Batch Parameters", "Batch Parameters Dialog")
        if not window.selected_isotopes:
            QMessageBox.warning(window, "No Elements", "Please select elements first.")
            return
        dialog = BatchSettingsDialog(
            window, sorted(window.isotopes), window.samples.names(), window.sample_parameters,
            window.current_sample, window.open_isotope and window.open_isotope.name)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        (samples, isotopes), values = dialog.chosen(), dialog.values()
        release_window(dialog)
        if not accepted:
            return
        window.user_action_logger.log_action(
            "PARAMETER_CHANGE", "Batch parameters applied",
            {"elements": isotopes, "sample_count": len(samples), "settings": sorted(values)})
        changed = sum(detection.change_settings(window, sample, name, values)
                      for sample in samples for name in isotopes)
        self.refresh()
        self.update_attention()
        window.warnings.refresh()
        window.set_status(f"Changed {len(isotopes)} isotopes in {len(samples)} samples. Run Detect Peaks."
                          if changed else "The chosen isotopes have these settings already.")

    def show_all_signals(self):
        """Let the user choose signals of several isotopes and samples to look at together."""
        window = self._window()
        window.user_action_logger.log_dialog_open("Multi-Signal Display", "Multi-Signal View")
        if not window.selected_isotopes:
            QMessageBox.warning(window, "No Elements", "Please select elements first.")
        elif not window.data:
            QMessageBox.warning(window, "No Data", "Please load data first.")
        else:
            dialog = MultiSignalDialog(window, self._together)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self._together = dialog.choice()
                window.plot_panel.show_together(dialog.signals())
            release_window(dialog)

    def eventFilter(self, table, event):
        """Open the isotope above or below with the arrow keys, and go back to the samples with Shift+Tab.

        Args:
            table (ParametersTableView): The table of the settings.
            event (QEvent): Any of its events.

        Returns:
            bool: True when the table has nothing more to do.
        """
        if event.type() == QEvent.Type.KeyPress:
            step = {Qt.Key.Key_Up: -1, Qt.Key.Key_Down: 1}.get(event.key(), 0)
            row = table.currentRow() + step
            if step and 0 <= row < table.rowCount():
                table.setCurrentCell(row, 0)
                self._window().parameters_table_clicked(row, 0)
                return True
            if event.key() == Qt.Key.Key_Backtab:
                self._window().sample_table.setFocus()
                return True
        return super().eventFilter(table, event)

    def _show_detect_menu(self, position):
        """Show the right-click menu of the Detect Peaks button.

        Args:
            position (QPoint): Where the user clicked, in the button.
        """
        window = self._window()
        sample, isotope = window.current_sample, window.open_isotope
        menu = QMenu(self)
        whole = menu.addAction(
            f"Detect this sample again: {sample}" if sample else "Detect this sample again")
        whole.setEnabled(sample in window.data_by_sample)
        whole.triggered.connect(lambda: self.detect_again(sample))
        one = menu.addAction(f"Detect {isotope.name} again in this sample" if sample and isotope
                             else "Detect this element again in this sample")
        one.setEnabled(sample in window.data_by_sample and isotope is not None)
        one.triggered.connect(lambda: self.detect_again(sample, [isotope.name]))
        menu.exec(self.detect_button.mapToGlobal(position))
        menu.deleteLater()

    def detect_again(self, sample, isotopes=None):
        """Detect isotopes of a sample although their settings did not change.

        Args:
            sample (str): Its name.
            isotopes (list[str] | None): Their names; every selected isotope
                when None.
        """
        window = self._window()
        if isotopes is None:
            isotopes = [isotope.name for isotope in window.isotopes]
        detection.mark(window, sample, isotopes)
        window.user_action_logger.log_action(
            "ANALYSIS", "Detect again", {"sample": sample, "isotopes": len(isotopes)})
        self.detect()

    def detect(self):
        """Detect the isotopes that wait, and show what was found."""
        window = self._window()
        window.user_action_logger.log_click("detect peaks button")
        jobs = detection.waiting(window)
        total = _count(jobs)
        window.user_action_logger.log_analysis_step(
            "Peak Detection Started",
            parameters={"sample": window.current_sample, "elements": list(window.selected_isotopes)})
        if not jobs:
            window.status_label.setText("No changes detected - skipping detection")
            return

        def show_progress(done):
            window.set_progress(100 * done // total)
            window.set_status(f"Processed {done} of {total} elements")
            QApplication.processEvents()

        def show_percent(percent):
            window.set_progress(percent)
            QApplication.processEvents()

        text = f"Processing {total} changed elements across {len(jobs)} samples"
        with busy(window, "Detecting particles", text=text):
            window.set_progress(0, visible=True)
            window.set_status(text)
            QApplication.processEvents()
            changed, removed = detection.detect(window, jobs, show_progress)
            window.unsaved_changes = True
            self.refresh()
            window.show_open_sample()
            window.results_canvas.mark(changed)
            window.set_status("Updating the results")
            QApplication.processEvents()
            window.results_canvas.update(show_percent)
            window.set_progress(visible=False)
        failed = _count(detection.waiting(window))
        if failed:
            text = f"{failed} of {total} elements could not be detected, see the application log"
        elif removed:
            text = saturation_ui.status_text(window, removed)
        else:
            text = f"Incremental detection complete! Processed {total} changed elements"
        window.status_label.setText(text)
        saturation_ui.update_button_text(window)
        self.update_attention()
        window.warnings.look()

    def update_attention(self):
        """Let Detect Peaks blink while an isotope waits for a detection.

        Nothing changes while the window cannot be seen, or while another
        application is in front; the timer catches up within one tick.
        """
        window = self._window()
        if (not window.isVisible() or window.isMinimized()
                or QGuiApplication.applicationState() != Qt.ApplicationState.ApplicationActive):
            return
        count = _count(detection.waiting(window))
        set_attention(self.detect_button, count > 0)
        tip = f"{count} isotope(s) waiting for detection.\n\n{DETECT_TIP}" if count else DETECT_TIP
        if self.detect_button.toolTip() != tip:
            self.detect_button.setToolTip(tip)
