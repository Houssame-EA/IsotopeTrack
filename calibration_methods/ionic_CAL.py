"""The Sensitivity window: how much signal 1 ppb of each isotope gives, from ionic standards.

It has three tabs: the standards with their concentrations, the slopes that are
typed by hand (:mod:`calibration_methods.ionic_manual`) and the fits
(:mod:`calibration_methods.ionic_results`). What is worked out from the
standards is in :class:`core.calibration.sensitivity_fits.SensitivityFits`.
"""
from __future__ import annotations

import logging

import numpy as np
import qtawesome as qta
from PySide6.QtCore import QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from calibration_methods.drift_plot import VIEW, draw_drift, repeated_runs
from calibration_methods.ionic_checks import show_checks
from calibration_methods.ionic_manual import ManualTab
from calibration_methods.ionic_results import ResultsTab, separator
from calibration_methods.ionic_runs import add_standards
from calibration_methods.ionic_table import LEFT_OUT, ConcentrationTable
from calibration_methods.ionic_warnings import SensitivityWarnings
from ui import icons
from ui.widgets.amounts import UnitFollower
from calibration_methods.te_common import (
    action_button,
    base_stylesheet,
    color_icons,
    confirm_remove_samples,
    make_remove_button,
    mark_project_unsaved,
    return_button_icon_color,
    return_button_style,
    style_remove_button,
)
from calibration_methods.te_runs import choose_runs, each_with_progress
from core.calibration.sensitivity import SENSITIVITY
from core.calibration.sensitivity_checks import SensitivityHistory
from core.calibration.sensitivity_fits import SensitivityFits
from core.detection.exclusions import after_editing, regions_of
from core.io.isotopes import (
    ranges_by_scope,
    session_from_file,
    session_to_file,
    standard_ranges_from_project,
)
from core.model import MassRules, isotopes_of
from save_export.ionic_session import load_session_from_csv, save_session_to_csv
from tools.logging_utils import logging_manager
from tools.theme import theme
from ui.busy_lock import busy_while
from ui.isotope_chooser import mark_isotopes
from ui.widgets.closed_bands import show_closed
from ui.widgets.signal_curves import add_line
from widget.custom_plot_widget import EnhancedPlotWidget
from widget.periodic_table_widget import PeriodicTableWidget
from widget.windows import release_window

_itk_log = logging.getLogger("IsotopeTrack.calibration_methods.ionic_CAL")

CPS = "Normalized (CPS)"
"""How the signal of a standard is shown: in counts per second instead of counts."""


def _log(kind, text, **details):
    """Write what the user did to the log."""
    logging_manager.get_user_action_logger().log_action(kind, text, details)


class IonicCalibrationWindow(QMainWindow):
    """Calibrates the sensitivity of the chosen isotopes.

    Attributes:
        standards (dict[str, core.calibration.standards.Standard]): The
            standards by the path of their run.
        selected_isotopes (dict[str, list[float]]): The chosen isotopes, masses
            by element symbol.
        fits (SensitivityFits): What was worked out from the standards.
        data_modified (bool): There are changes that a session file misses.
    """

    calibration_completed = Signal(str, dict)
    """:data:`SENSITIVITY`, and the ``results`` with the ``method_preferences``."""

    isotopes_selection_changed = Signal(dict)
    """The user chose other isotopes here."""

    def __init__(self, parent=None):
        """Build the window, still without standards.

        Args:
            parent (MainWindow | None): The main window.
        """
        super().__init__(parent)
        self.setWindowTitle("Ionic Calibration Analysis")
        self.parent_window = parent
        self.standards = {}
        self.selected_isotopes = {}
        self.fits = SensitivityFits()
        self.history = None
        self.data_modified = False
        self._shown = None
        self._chooser = None
        self._icons = []
        self.periodic_table = PeriodicTableWidget()
        self.periodic_table.selection_confirmed.connect(self.on_selection_confirmed)
        self.destroyed.connect(self.periodic_table.deleteLater)

        self.table = ConcentrationTable(self.standards)
        self.table.changed.connect(self._mark_changed)
        self.table.chosen.connect(self.show_signal)
        self.table.remove_asked.connect(self.remove_selected_samples)
        self.manual_tab = ManualTab(self.fits)
        self.results_tab = ResultsTab(self.fits, self.manual_tab.first_slope)
        self.manual_tab.changed.connect(self._slope_typed)
        self.results_tab.changed.connect(self._fit_changed)
        for tab in (self.manual_tab, self.results_tab):
            tab.told.connect(self.statusBar().showMessage)

        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 8, 8, 4)
        layout.setSpacing(6)
        toolbar = self._build_toolbar()
        layout.addWidget(toolbar)
        self.tab_widget = QTabWidget()
        self.tab_widget.setDocumentMode(True)
        self.tab_widget.tabBar().setDrawBase(False)
        self.tab_widget.addTab(self._build_data_tab(), "Data Management")
        self.tab_widget.addTab(self.manual_tab, "Manual Sensitivity")
        self.tab_widget.addTab(self.results_tab, "Calibration Results")
        self.tab_widget.currentChanged.connect(
            lambda index: _log("CLICK", f"Ionic Calibration tab: {self.tab_widget.tabText(index)}"))
        layout.addWidget(self.tab_widget)
        self.setCentralWidget(page)
        self.warnings = SensitivityWarnings(self, toolbar, lambda button: toolbar.layout().insertWidget(
            toolbar.layout().count() - 1, button))
        UnitFollower(self, self.warnings.refresh)
        self.statusBar().showMessage("Ready")
        self.resize(1280, 900)
        for keys, step in (("Ctrl+Tab", 1), ("Ctrl+Shift+Tab", -1)):
            QShortcut(QKeySequence(keys), self).activated.connect(lambda step=step: self._go_to_tab(step))

        self.apply_theme()
        self._theme_cleanup = theme.connect_theme(self.apply_theme)
        self.destroyed.connect(lambda *_: self._theme_cleanup())
        _log("DIALOG_OPEN", "Opened Ionic Calibration window")

    def _build_toolbar(self):
        """Build the card at the top, which ends with the one accent button, Calculate."""
        card = QFrame()
        card.setObjectName("fbToolbar")
        bar = QHBoxLayout(card)
        bar.setContentsMargins(6, 4, 6, 4)
        bar.setSpacing(2)
        self.return_button = QPushButton(" Back to Main")
        self.return_button.setObjectName("returnButton")
        self.return_button.setToolTip("Hide this window and return to the main window")
        self.return_button.clicked.connect(self._back_to_main)
        title = QLabel("Ionic Calibration")
        title.setObjectName("appTitle")
        self.save_action = self._action("Save", "Save the session", self.save_session, "Ctrl+S")
        self.calculate_action = self._action(
            "Calculate", "Fit every isotope", self.calculate_calibration, "F5")
        self.checks_action = self._action(
            "Checks", "Calibration checks: uncertainty, linearity, abundance, drift, blank, history", self.show_checks)
        self.drift_action = self._action(
            "Drift correction", "Correct the standards for drift using a standard measured more than once\n"
            "(interpolated between its repeats, in the order of the data table)")
        self.drift_action.setCheckable(True)
        self.drift_action.toggled.connect(self._correct_drift)
        for group in (
                (self.return_button,), (title,),
                (self._tool(self._action("Load Folders", "Load calibration data folders", self.load_folders,
                                         "Ctrl+O"), icons.IMPORT),
                 self._tool(self._action("Elements", "Choose elements and isotopes from the periodic table",
                                         self.show_periodic_table, "Ctrl+E"), icons.ELEMENTS)),
                (self._tool(self._action("Open", "Open a saved session", self.load_session, "Ctrl+L"),
                            icons.OPEN),
                 self._tool(self.save_action, icons.SAVE)),
                (self._tool(self.checks_action, icons.CHECK),
                 self._tool(self.drift_action, "fa6s.wave-square"))):
            for widget in group:
                bar.addWidget(widget)
            bar.addWidget(separator())
        bar.addStretch()
        self.calculate_button = action_button(
            " Calculate", self.calculate_action.trigger, main=True, tip=self.calculate_action.toolTip())
        self._icons.append((self.calculate_button, icons.CALCULATE, True))
        bar.addWidget(self.calculate_button)
        return card

    def _action(self, text, tip, slot=None, keys=None):
        """Something the user can do with a button or its keys."""
        action = QAction(text, self)
        action.setToolTip(f"{tip} ({keys})" if keys else tip)
        if slot:
            action.triggered.connect(lambda _checked=False: slot())
        if keys:
            action.setShortcut(QKeySequence(keys))
            self.addAction(action)
        return action

    def _tool(self, action, icon):
        """A flat button of the toolbar."""
        button = QToolButton()
        button.setDefaultAction(action)
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        button.setAutoRaise(True)
        button.setIconSize(QSize(20, 16))
        self._icons.append((action, icon, False))
        return button

    def _build_data_tab(self):
        """Build the tab with the standards, and the signal of one of them."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)
        hint = QLabel(
            "Load folders containing calibration data, then set concentration values for each sample. "
            "Select elements from the periodic table to add columns. Use right-click for additional options.")
        hint.setWordWrap(True)
        hint.setObjectName("helpInfo")
        layout.addWidget(hint)
        splitter = QSplitter(Qt.Orientation.Vertical)
        for title, fill in (("Calibration Samples", self._build_samples), ("Count vs Time", self._build_signal)):
            group = QGroupBox(title)
            inside = QVBoxLayout(group)
            inside.setContentsMargins(10, 15, 10, 10)
            fill(inside)
            splitter.addWidget(group)
        splitter.setSizes([400, 300])
        layout.addWidget(splitter)
        return page

    def _build_samples(self, layout):
        layout.addWidget(self.table)
        self.remove_samples_btn = make_remove_button(
            self.remove_selected_samples,
            "Remove every sample that has a selected cell: its data, its concentrations and its points in the fits")
        row = QHBoxLayout()
        row.addWidget(action_button("Fill Selected with -1", lambda: self.table.set_selected(LEFT_OUT),
                                    tip="Fill selected cells with -1 (exclude from calibration)"))
        row.addWidget(action_button("Auto-Fill Concentrations", self.auto_fill_concentrations,
                                    tip="Attempt to auto-detect concentrations from sample names"))
        row.addStretch()
        row.addWidget(self.remove_samples_btn)
        layout.addLayout(row)

    def _build_signal(self, layout):
        self.normalize_check = QComboBox()
        self.normalize_check.addItems(["Raw Counts", CPS, VIEW])
        self.normalize_check.setToolTip(
            f"{VIEW}: the standard that was measured several times, before and after the drift correction")
        self.normalize_check.currentIndexChanged.connect(lambda _index: self._draw_signal())
        row = QHBoxLayout()
        row.addWidget(self.normalize_check)
        row.addStretch()
        layout.addLayout(row)
        self.count_vs_time_widget = EnhancedPlotWidget()
        self.count_vs_time_widget.setMinimumHeight(250)
        self.count_vs_time_widget.exclusionRegionsChanged.connect(self._keep_regions)
        layout.addWidget(self.count_vs_time_widget)
        self._draw_signal()

    def apply_theme(self, *_):
        """Use the colours of the present theme."""
        p = theme.palette
        self.setStyleSheet(base_stylesheet(p))
        for owner, name, on_accent in (*self._icons, *self.results_tab.icons):
            owner.setIcon(qta.icon(name, color=p.text_inverse if on_accent else p.text_secondary))
        self.return_button.setStyleSheet(return_button_style(p))
        self.return_button.setIcon(qta.icon("fa6s.house", color=return_button_icon_color(p)))
        color_icons(self)
        style_remove_button(self.remove_samples_btn, p)
        self.results_tab.apply_theme()

    def _back_to_main(self):
        _log("CLICK", "Ionic Calibration — Back to Main")
        self.hide()

    def _go_to_tab(self, step):
        self.tab_widget.setCurrentIndex((self.tab_widget.currentIndex() + step) % self.tab_widget.count())

    def _mark_changed(self):
        """Remember that the session was changed."""
        self.data_modified = True
        self.save_action.setEnabled(True)

    def _slope_typed(self, _to_save):
        """Show and use the fits after a slope was typed by hand in its tab."""
        if self.fits.results:
            self.results_tab.refresh()
        self._fit_changed(True)

    def _fit_changed(self, to_save):
        """Use the fits after the user changed them.

        Args:
            to_save (bool): A session file misses the change.
        """
        self.manual_tab.refresh()
        if to_save:
            self._mark_changed()
        if self.fits.results:
            self._check()
        self._share_results()
        self.warnings.refresh()

    def _share_results(self):
        """Give the fits to the main window, which uses them from then on, and show their drift again."""
        if self.fits.results:
            self.calibration_completed.emit(SENSITIVITY, {
                "results": self.fits.results, "method_preferences": self.fits.chosen})
        if self.normalize_check.currentText() == VIEW:
            self._draw_signal()

    def use_fits(self, results, chosen):
        """Work with the fits that the main window uses.

        Args:
            results (dict): The fits of each isotope.
            chosen (dict[str, str]): Which of them is used, by isotope.
        """
        self.fits.use(results, chosen)
        self.manual_tab.refresh()
        self.results_tab.set_isotopes(self._isotopes())
        self.warnings.refresh()

    def _isotopes(self):
        """list[Isotope]: The chosen isotopes, by mass."""
        return sorted(isotopes_of(self.selected_isotopes))

    def use_isotopes(self, selection):
        """Calibrate these isotopes.

        Args:
            selection (dict[str, list[float]]): Masses by element symbol.
        """
        self.selected_isotopes = {element: list(masses) for element, masses in selection.items()}
        isotopes = self._isotopes()
        self.table.set_isotopes(isotopes)
        self.manual_tab.set_isotopes(isotopes)
        self.results_tab.set_isotopes(isotopes)
        self._draw_signal()
        self.warnings.look()

    def on_selection_confirmed(self, selection):
        """Calibrate the isotopes that the user chose in the periodic table, and tell the main window.

        Args:
            selection (dict[str, list[float]]): Masses by element symbol.
        """
        _log("SAMPLE_SELECT", "Ionic Calibration — isotopes confirmed", elements=list(selection))
        if self._chooser is not None:
            self._chooser.accept()
        self.use_isotopes(selection)
        if self.table.rowCount():
            self._mark_changed()
        self.isotopes_selection_changed.emit(self.selected_isotopes)

    def show_periodic_table(self):
        """Let the user choose the isotopes."""
        _log("DIALOG_OPEN", "Ionic Calibration — Select Elements")
        if self._chooser is None:
            self._chooser = QDialog(self)
            self._chooser.setWindowTitle("Select Elements")
            self._chooser.setMinimumSize(800, 600)
            QVBoxLayout(self._chooser).addWidget(self.periodic_table)
        mark_isotopes(self.periodic_table, self.selected_isotopes)
        self._chooser.show()
        self._chooser.raise_()

    def update_periodic_table(self):
        """Tell the periodic table what was measured, in the standards and in the samples of the main window."""
        masses = {float(mass) for standard in self.standards.values() for mass in standard.masses}
        masses.update(float(mass) for mass in self._masses_of_samples())
        self.periodic_table.update_available_masses(sorted(masses))

    def _masses_of_samples(self):
        masses = getattr(self.parent_window, "all_masses", None)
        return () if masses is None else masses

    def load_folders(self):
        """Let the user choose runs, and add them to the standards."""
        choose_runs(self, "Load Calibration Data", self.add_standards)

    def add_standards(self, paths):
        """Read runs and add them to the standards.

        Args:
            paths (list[str]): Run folders, TOFWERK files or data files, all of
                the same kind.
        """
        new = add_standards(self, self.standards, paths, self._masses_of_samples())
        if not new:
            return
        self._use_mass_rules()
        self.table.add(new)
        self.update_periodic_table()
        self._draw_signal()
        self.warnings.look()
        self._mark_changed()
        mark_project_unsaved(self)
        self.statusBar().showMessage(f"Added {len(new)} sample(s)", 5000)

    def remove_selected_samples(self):
        """Remove the standards that have a selected cell, after the user agreed. The fits are cleared."""
        rows = self.table.selected_rows()
        if not rows:
            QMessageBox.information(self, "Remove Samples",
                                    "Select at least one cell in the rows of the samples you want to remove.")
            return
        names = [self.table.item(row, 0).text() for row in rows]
        if not confirm_remove_samples(self, names, "Fits are cleared — click Calculate again."):
            return
        paths = [self.table.path_of(row) for row in rows]
        for row in reversed(rows):
            self.table.removeRow(row)
        for path in paths:
            self.standards.pop(path, None)
        self.fits.forget_standards(paths)
        self.table.clearSelection()
        self.update_periodic_table()
        self.manual_tab.refresh()
        self.results_tab.refresh()
        self._draw_signal()
        self.warnings.look()
        self._mark_changed()
        mark_project_unsaved(self)
        _log("DATA_REMOVE", "Removed calibration samples", samples=names)
        self.statusBar().showMessage(f"Removed {len(names)} sample(s). Click Calculate to refit.", 5000)

    def auto_fill_concentrations(self):
        """Take the concentrations from the names of the standards, where none was typed."""
        filled, named = self.table.fill_from_names()
        _log("DATA_OP", f"Auto-fill concentrations: {filled} cells filled", element_matched_samples=named)
        only = f" ({named} sample(s) filled only for the elements in their name)" if named else ""
        self.statusBar().showMessage(f"Auto-filled {filled} concentration values{only}" if filled else
                                     "No concentration patterns detected in sample names", 6000)

    def show_signal(self, path, isotope):
        """Show the signal of an isotope in a standard. The user can leave out time ranges there.

        Args:
            path (str): Path of the standard.
            isotope (str): Name of the isotope.
        """
        self._shown = path, isotope
        self._draw_signal()

    def show_standard(self, path, isotope):
        """Go to the tab with the signals, and show an isotope of a standard.

        Args:
            path (str): Path of the standard.
            isotope (str): Name of the isotope.
        """
        self.tab_widget.setCurrentIndex(0)
        if self.normalize_check.currentText() == VIEW:
            with QSignalBlocker(self.normalize_check):
                self.normalize_check.setCurrentIndex(0)
        self.show_signal(path, isotope)

    def show_fit(self, isotope):
        """Go to the tab with the results, and show the fit of an isotope.

        Args:
            isotope (str): Its name.
        """
        self.tab_widget.setCurrentWidget(self.results_tab)
        self.results_tab.show_isotope(isotope)

    def leave_out(self, isotopes, path, out):
        """Leave a standard out of the fits of isotopes, or take it back.

        Args:
            isotopes (list[str]): Their names.
            path (str): Path of the standard.
            out (bool): False to take it back.
        """
        for isotope in isotopes:
            paths = self.fits.results.get(isotope, {}).get("folders", [])
            if path in paths and (path in self.fits.left_out.get(isotope, ())) != out:
                self.fits.toggle(isotope, paths.index(path))
        _log("DATA_OP", f"Standard {'left out' if out else 'taken back'} from a warning", isotopes=len(isotopes))
        self.results_tab.refresh()
        self._fit_changed(True)

    def _signal(self):
        """What is on the plot: the cell that was clicked last, or else the first one.

        Returns:
            tuple[Standard | None, Isotope | None, np.ndarray | None]: The
            standard, the isotope and its signal. The signal is None when there
            is nothing to show, or when the isotope was not measured.
        """
        path, name = self._shown or (None, None)
        isotopes = {isotope.name: isotope for isotope in self._isotopes()}
        standard, isotope = self.standards.get(path), isotopes.get(name)
        if standard is None or isotope is None:
            standard, isotope = next(iter(self.standards.values()), None), next(iter(isotopes.values()), None)
        return standard, isotope, standard.signal_of(isotope) if standard and isotope else None

    def _draw_signal(self):
        """Draw the signal of a standard, and the time ranges of it that are left out."""
        plot, (standard, isotope, signal) = self.count_vs_time_widget, self._signal()
        in_cps = self.normalize_check.currentText() == CPS
        plot.clear()
        plot.getPlotItem().getAxis("bottom").setTicks(None)
        in_a_row = self.normalize_check.currentText() == VIEW
        plot.legend.setColumnCount(4 if in_a_row else 1)
        plot.legend.setOffset((-30, 2 if in_a_row else 30))
        if in_a_row:
            self._draw_drift(isotope)
            return
        plot.setLabel("bottom", "Time [s]")
        plot.setLabel("left", "Count Rate [cps]" if in_cps else "Counts")
        with QSignalBlocker(plot):
            plot.set_exclusion_regions([] if signal is None else regions_of(standard.regions, isotope.name))
        if signal is None:
            plot.setTitle(f"{isotope.superscript} was not measured in {standard.name}" if standard and isotope
                          else "Count vs Time - No cell selected")
            return
        add_line(plot, standard.time, signal / standard.dwell if in_cps else signal, isotope.name)
        show_closed(plot, standard.time, signal)
        plot.setTitle(f"{isotope.superscript} in {standard.name}")
        plot.wear_look()
        plot.enableAutoRange()

    def _draw_drift(self, isotope):
        """Draw the runs of the standard that was measured several times, with the drift and its correction.

        Args:
            isotope (Isotope | None): The isotope.
        """
        plot = self.count_vs_time_widget
        with QSignalBlocker(plot):
            plot.set_exclusion_regions([])
        plot.setLabel("bottom", "Runs in the order of the table")
        plot.setLabel("left", "Count Rate [cps]")
        if isotope is None or not self.fits.results:
            plot.setTitle("Click Calculate to see the drift between the standards")
            return
        concentration, runs = repeated_runs(self.fits, self.standards, isotope)
        if runs:
            draw_drift(plot, isotope, concentration, runs, self.fits.corrects_drift)
        else:
            plot.setTitle(f"{isotope.superscript}: no standard was measured more than once")
        plot.wear_look()

    def show_drift(self, isotope):
        """Go to the tab with the signals, and show the drift of an isotope with its correction.

        Args:
            isotope (str): Its name.
        """
        self.tab_widget.setCurrentIndex(0)
        self._shown = (self._shown or (next(iter(self.standards), None), None))[0], isotope
        with QSignalBlocker(self.normalize_check):
            self.normalize_check.setCurrentText(VIEW)
        self._draw_signal()

    def _keep_regions(self):
        """Keep the time ranges that the user left out on the plot, for the next calculation."""
        if self.normalize_check.currentText() == VIEW:
            return
        standard, isotope, signal = self._signal()
        if signal is not None:
            standard.regions = after_editing(
                standard.regions, self.count_vs_time_widget.get_exclusion_regions(), isotope.name)
            mark_project_unsaved(self)
            self.warnings.look()

    def _use_mass_rules(self):
        """Let the standards take the same masses as the samples."""
        rules = getattr(self.parent_window, "mass_rules", MassRules())
        for standard in self.standards.values():
            standard.rules = rules

    def masses_changed(self):
        """Show the signals of the masses that the isotopes take now. The slopes stay until they are calculated again."""
        self._use_mass_rules()
        self._draw_signal()
        self.warnings.look()

    def regions_changed(self):
        """Use the standards again after a warning left out a time range of one, or took it back."""
        self._draw_signal()
        mark_project_unsaved(self)
        if self.fits.results:
            tab = self.tab_widget.currentIndex()
            self.calculate_calibration()
            self.tab_widget.setCurrentIndex(tab)
        self.warnings.look()

    @busy_while("Calculating the calibration", own_progress=True, delay=0.4)
    def calculate_calibration(self):
        """Fit every isotope: the mean signal of the standards at their concentration."""
        if not self.selected_isotopes or not self.standards:
            return
        concentrations = self.table.concentrations()
        single = [name for name, mine in concentrations.items() if len(mine) == 1]
        if single and not self._ask_about_single_points(single):
            return
        isotopes, points = isotopes_of(self.selected_isotopes), {}
        try:
            for isotope in each_with_progress(self, isotopes, "Calculating"):
                rates = {path: self.standards[path].rate_of(isotope) for path in concentrations[isotope.name]}
                points[isotope.name] = [(path, ppb, *rates[path]) for path, ppb
                                        in concentrations[isotope.name].items() if rates[path]]
            if len(points) < len(isotopes):
                return
            self.fits.calculate(points, self.standards, self.results_tab.calibration_method_combo.currentText())
        except (KeyError, ValueError, np.linalg.LinAlgError) as error:
            _itk_log.exception("Could not calculate the sensitivity")
            QMessageBox.critical(self, "Calculation Error", f"Failed to calculate calibration: {error!s}")
            return
        _log("ANALYSIS", "Ionic calibration completed", isotopes=len(self.fits.results))
        self.manual_tab.refresh()
        self.results_tab.refresh()
        self._mark_changed()
        self._share_results()
        self.warnings.refresh()
        self.statusBar().showMessage("Calibration complete", 3000)
        self._check(record=True)
        self.tab_widget.setCurrentWidget(self.results_tab)

    def _ask_about_single_points(self, isotopes):
        """Ask whether to go on when isotopes have one standard only.

        Args:
            isotopes (list[str]): Their names.

        Returns:
            bool: True to go on.
        """
        box = QMessageBox(self)
        box.setWindowTitle("Single-Point Calibration Detected")
        box.setIcon(QMessageBox.Icon.Information)
        box.setText(f"<b>{len(isotopes)} {'isotope has' if len(isotopes) == 1 else 'isotopes have'} "
                    "only 1 calibration point:</b><br>"
                    f"<span style='font-family:monospace;'>{',&nbsp; '.join(isotopes)}</span>")
        box.setInformativeText(
            "With a single standard, only <b>Force Through Zero</b> is mathematically possible "
            "(slope = signal ÷ concentration, intercept = 0). Simple linear and Weighted fits will mirror "
            "the Force Through Zero result for these isotopes.<br><br>"
            "You can go back and add another calibration standard, "
            "or continue with the single-point Force Through Zero calibration.")
        add = box.addButton("Add More Points", QMessageBox.ButtonRole.RejectRole)
        go_on = box.addButton("Continue with Force Through Zero", QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(add)
        box.exec()
        answer = box.clickedButton()
        release_window(box)
        return answer is go_on

    def _correct_drift(self, on):
        """Fit again with or without the drift correction."""
        _log("PARAMETER_CHANGE", f"Drift correction {'on' if on else 'off'}")
        self.fits.corrects_drift = on
        if self.fits.results:
            self.calculate_calibration()
            shown = self.results_tab.isotope or next(iter(self.fits.results), None)
            if on and shown:
                self.show_drift(shown)

    def _check(self, record=False):
        """Look for problems of the calibration, and count them on the Checks button.

        Args:
            record (bool): Keep the slopes of today, to compare later days with.

        Returns:
            list[dict]: From :meth:`SensitivityFits.checks`.
        """
        self.history = self.history or SensitivityHistory()
        rows = self.fits.checks(self.history)
        if record:
            self.history.record({row["isotope"]: row["slope"] for row in rows if row["method"] != "manual"})
        warnings = sum(row["warnings"] for row in rows)
        self.checks_action.setText(f"Checks ({warnings})" if warnings else "Checks")
        if warnings and record:
            self.statusBar().showMessage(
                f"Calibration complete — {warnings} check warning(s); open Checks for details", 8000)
        return rows

    def show_checks(self):
        """Show the checks of the calibration."""
        if self.fits.results:
            show_checks(self, self._check())
        else:
            QMessageBox.information(self, "Checks", "Calculate the calibration first.")

    def _state(self, rows=None):
        """What a session file and a project keep: the isotopes, the table and the fits."""
        return {"selected_isotopes": {element: list(masses) for element, masses in self.selected_isotopes.items()},
                "concentration_unit": "ppb", "table_data": self.table.content(rows), **self.fits.state()}

    def _restore(self, state, paths=()):
        """Show what a session file or a project kept.

        Args:
            state (dict): From :meth:`_state`.
            paths (Sequence[str]): Path of the standard of each row.
        """
        self.fits.restore(state)
        with QSignalBlocker(self.drift_action):
            self.drift_action.setChecked(self.fits.corrects_drift)
        self.table.restore(state.get("table_data"), paths)
        self.warnings.clear()
        self.use_isotopes(state.get("selected_isotopes") or {})
        if self.fits.results:
            self.results_tab.refresh()

    def export_project_state(self):
        """What a project keeps of the window besides the signals of the standards.

        Returns:
            dict: The state. Version 1.15 reads the same.
        """
        rows = [row for row in range(self.table.rowCount()) if self.table.path_of(row) in self.standards]
        of_isotope, of_all = ranges_by_scope({path: standard.regions for path, standard in self.standards.items()})
        return {**self._state(rows), "folder_paths": [self.table.path_of(row) for row in rows],
                "time_exclusions_element": of_isotope, "time_exclusions_sample": of_all,
                "run_info": {path: standard.info for path, standard in self.standards.items()}}

    def restore_project_state(self, state, standards):
        """Show the calibration of a project.

        Args:
            state (dict): From :meth:`export_project_state`.
            standards (dict[str, Standard]): The standards by path, with their
                signals.
        """
        regions = standard_ranges_from_project(
            state.get("time_exclusions_element"), state.get("time_exclusions_sample"))
        for path, standard in standards.items():
            standard.regions = regions.get(path, [])
        self.standards.clear()
        self.standards.update(standards)
        self._use_mass_rules()
        self._restore(state, [path if path in standards else None for path in state.get("folder_paths") or ()])
        self.update_periodic_table()
        self.data_modified = False
        self.save_action.setEnabled(False)

    def save_session(self):
        """Write the calibration to a session file.

        Returns:
            bool: False when it was not written.
        """
        path, _ = QFileDialog.getSaveFileName(self, "Save Session", "", "CSV Files (*.csv)")
        if not path:
            return False
        if not path.endswith(".csv"):
            path += ".csv"
        try:
            save_session_to_csv(path, session_to_file(self._state(), self.selected_isotopes),
                                self.standards.values(), isotopes_of(self.selected_isotopes))
        except (OSError, ValueError, TypeError) as error:
            _itk_log.exception("Could not write the session to %s", path)
            QMessageBox.critical(self, "Error", f"Failed to save session: {error!s}")
            return False
        logging_manager.get_user_action_logger().log_file_operation("SAVE", path)
        self.statusBar().showMessage(f"Session saved to {path}", 3000)
        self.data_modified = False
        self.save_action.setEnabled(False)
        return True

    def load_session(self):
        """Open a session file.

        It has no signals. The standards that are loaded already, or later,
        take the row with their name.
        """
        if not self.prompt_save_changes():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Load Session", "", "CSV Files (*.csv)")
        if not path:
            return
        try:
            state = session_from_file(load_session_from_csv(path))
        except (OSError, ValueError, KeyError) as error:
            _itk_log.exception("Could not read the session %s", path)
            QMessageBox.critical(self, "Error", f"Failed to load session: {error!s}")
            return
        self._restore(state)
        self.table.add(self.standards.values())
        self._share_results()
        logging_manager.get_user_action_logger().log_file_operation("OPEN", path)
        self.statusBar().showMessage(f"Session loaded from {path}", 3000)
        self.data_modified = False
        self.save_action.setEnabled(False)

    def prompt_save_changes(self):
        """Ask whether to save changes in a session file.

        Returns:
            bool: False when the user wants to stay.
        """
        if not self.data_modified:
            return True
        reply = QMessageBox.question(
            self, "Ionic Calibration",
            "The Ionic Calibration window has changes that are not saved "
            "in a calibration session file (.csv).\n\n"
            "Your project is not affected: when you save the project, this "
            "calibration is saved inside it.\n\n"
            "Do you also want to save a separate calibration session file?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No | QMessageBox.StandardButton.Cancel)
        if reply == QMessageBox.StandardButton.Yes:
            return self.save_session()
        return reply == QMessageBox.StandardButton.No

    def closeEvent(self, event):
        """Ask about changes that are not saved before the window closes.

        Args:
            event (QCloseEvent): The event.
        """
        event.setAccepted(self.prompt_save_changes())
