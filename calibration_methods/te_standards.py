"""The ionic standards of the mass method: their concentrations, their signals and the fit."""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMenu,
    QMessageBox,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.samples import free_name
from ui.widgets.amounts import UnitFollower, shown, unit_title
from calibration_methods.te_common import (
    NumericDelegate,
    action_button,
    confirm_remove_samples,
    fixed_item,
    hint_label,
    make_remove_button,
    mark_project_unsaved,
    panel_header,
    remove_menu_icon,
    remove_menu_label,
    row_of,
    style_remove_button,
    texts_of,
)
from calibration_methods.te_runs import add_runs, choose_runs, notes_of, run_from
from core.calibration.concentrations import PPB, concentration_in, in_ppb
from core.calibration.regression import run_all_fits_on_subset
from core.checks.linearity import off_the_line
from core.detection.exclusions import after_editing, kept_points, regions_of
from core.io.isotopes import standard_ranges_from_project, standard_ranges_to_project
from tools.theme import theme
from ui.widgets.closed_bands import show_closed
from ui.widgets.no_wheel import NoWheelComboBox
from ui.widgets.signal_curves import add_line
from ui.widgets.tight_table import TightTable
from utils.unit import units
from widget.calibration_plot import CalibrationPlotWidget
from widget.custom_plot_widget import EnhancedPlotWidget

FITS = {"Force through zero": "zero", "Simple linear": "simple", "Weighted": "weighted"}
"""The ways to draw the line, with their names in the result of the fit."""

SOURCES = {"nu": "folder", "tofwerk": "tofwerk", "data": "csv"}
"""Where a standard is from, as a project calls it."""

LEFT_OUT = "-1"
"""The concentration of a standard that is not used."""

COMMON = (0.1, 0.5, 1, 2, 5, 10, 20, 50, 100)
"""Concentrations in the menu of the table, in the unit of the Settings."""


class IonicStandards(QWidget):
    """The part of the mass method that calibrates the signal with ionic standards.

    The standards are in ``standards``, by the path of their run. The window
    around it reads their signals together with those of its samples, and calls
    :meth:`use_isotope` after that.
    """

    removed = Signal()
    """Standards were removed, so that there is no fit any more."""

    signals_changed = Signal()
    """There are other standards, or other time ranges are left out of them."""

    fit_changed = Signal()
    """There is another fit, or none any more."""

    def __init__(self, parent=None):
        """Build the part, still without standards.

        Args:
            parent (QWidget | None): Parent widget.
        """
        super().__init__(parent)
        self.standards = {}
        self.isotope = None
        self.project = None
        self._shown = None
        self._points_left_out = set()
        self._fits = None
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        for build in (self._build_table, self._build_plots):
            panel = QWidget()
            column = QVBoxLayout(panel)
            column.setContentsMargins(4, 0, 4, 0)
            column.setSpacing(8)
            build(column)
            splitter.addWidget(panel)
        splitter.setSizes([480, 620])
        QVBoxLayout(self).addWidget(splitter)
        self.layout().setContentsMargins(0, 0, 0, 0)
        UnitFollower(self, self._draw_fit)

    def _build_table(self, layout):
        layout.addWidget(panel_header("Ionic Calibration Setup"))
        self.remove_standards_btn = make_remove_button(
            self.remove_selected_standards,
            "Remove every standard that has a selected cell: its data, concentration and points in the fit")
        layout.addLayout(row_of(
            action_button("Select Calibration Folders", self.select_standards), None, self.remove_standards_btn))
        layout.addWidget(hint_label("Select folders containing ionic standard solutions. "
                                    "Enter concentrations or use auto-fill. Set to -1 to exclude."))
        table = self.concentration_table = QTableWidget(0, 3)
        table.setHorizontalHeaderLabels(["Sample", "Concentration", "Unit"])
        table.setItemDelegateForColumn(1, NumericDelegate(table))
        table.setAlternatingRowColors(True)
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column, width in ((1, 120), (2, 90)):
            table.setColumnWidth(column, width)
        TightTable(table, least=5)
        table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        table.customContextMenuRequested.connect(self._show_menu)
        table.cellClicked.connect(lambda row, _column: self.show_standard(row))
        layout.addWidget(table)
        layout.addLayout(row_of(
            action_button("Auto-Fill Concentrations", self.auto_fill_concentrations,
                          tip="Auto-detect concentrations from sample names"),
            action_button("Fill Selected with -1", lambda: self.set_selected(LEFT_OUT),
                          tip="Fill selected cells with -1 to exclude from calibration")))
        self.calibration_method_combo = NoWheelComboBox()
        self.calibration_method_combo.addItems(FITS)
        self.calibration_method_combo.currentTextChanged.connect(lambda _text: self._draw_fit())
        self.calibration_method_combo.currentTextChanged.connect(lambda _text: self.fit_changed.emit())
        layout.addLayout(row_of(
            QLabel("Calibration Method:"), self.calibration_method_combo,
            action_button("Calculate Calibration", self.calculate_calibration, main=True, height=36)))
        layout.addStretch()

    def _build_plots(self, layout):
        layout.addWidget(panel_header("Sample Data Visualization"))
        self.calibration_sample_label = QLabel()
        self.calibration_sample_label.setObjectName("hintLabel")
        self.view_toggle_button = action_button("", self.toggle_view, width=150)
        self.view_toggle_button.setEnabled(False)
        row = QHBoxLayout()
        row.addWidget(QLabel("Selected Sample:"))
        row.addWidget(self.calibration_sample_label)
        row.addStretch()
        row.addWidget(self.view_toggle_button)
        layout.addLayout(row)
        self.ionic_exclusion_status_label = QLabel()
        self.ionic_exclusion_status_label.setObjectName("hintLabel")
        layout.addWidget(self.ionic_exclusion_status_label)
        self.calibration_raw_plot = EnhancedPlotWidget()
        self.calibration_raw_plot.exclusionRegionsChanged.connect(self._keep_regions)
        self.calibration_widget = CalibrationPlotWidget()
        self.calibration_widget.point_exclusion_toggled.connect(self.toggle_point)
        self._plots = QStackedWidget()
        for plot in (self.calibration_raw_plot, self.calibration_widget):
            plot.setMinimumHeight(250)
            self._plots.addWidget(plot)
        layout.addWidget(self._plots)
        self._show_signal()

    def apply_theme(self):
        """Use the colours of the theme."""
        style_remove_button(self.remove_standards_btn, theme.palette)

    @property
    def fit(self):
        """dict | None: The chosen fit through the standards; its slope is in counts/s per ppb."""
        return self._fits and self._fits[FITS[self.calibration_method_combo.currentText()]]

    def select_standards(self):
        """Let the user choose standards, and add them."""
        choose_runs(self, "Load Calibration Standards", self.add_standards)

    def add_standards(self, paths):
        """Add standards to those that are there.

        Args:
            paths (list[str]): Run folders, TOFWERK files or data files, all of
                the same kind.
        """
        if add_runs(self, self.standards, paths, self.isotope, self.project):
            self._list_standards()
            self.signals_changed.emit()

    def _typed(self):
        """dict[str, tuple[str, str]]: The concentration and its unit in the table, by the path of the standard."""
        table = self.concentration_table
        return {table.item(row, 0).data(Qt.ItemDataRole.UserRole): (text, table.cellWidget(row, 2).currentText())
                for row, (_, text, _) in enumerate(texts_of(table))}

    def _list_standards(self, typed=None):
        """Give each standard a row, with what was typed for it.

        Args:
            typed (dict | None): Concentrations and units as in :meth:`_typed`,
                None for those in the table.
        """
        typed = self._typed() if typed is None else typed
        table = self.concentration_table
        table.setRowCount(len(self.standards))
        for row, run in enumerate(self.standards.values()):
            text, unit = typed.get(run.path, (LEFT_OUT, units.unit("concentration")))
            choice = NoWheelComboBox()
            choice.addItems(PPB)
            choice.setCurrentText(unit)
            table.setItem(row, 0, fixed_item(run.name, run.path))
            table.setItem(row, 1, QTableWidgetItem(text))
            table.setCellWidget(row, 2, choice)

    def _set_concentration(self, row, text, unit=None):
        """Write a concentration in the table, with its unit when it is known."""
        self.concentration_table.setItem(row, 1, QTableWidgetItem(text))
        if unit:
            self.concentration_table.cellWidget(row, 2).setCurrentText(unit)

    def auto_fill_concentrations(self):
        """Take the concentrations and their units from the names, where none was typed."""
        if not self.standards:
            QMessageBox.information(self, "Auto-Fill", "No samples available to auto-fill.")
        for row, (path, (text, _)) in enumerate(self._typed().items()):
            found = concentration_in(self.standards[path].name)
            if found and text in (LEFT_OUT, ""):
                value, unit = found
                self._set_concentration(row, str(value) if value else "0", unit)

    def set_selected(self, value, unit=None):
        """Write a concentration in the selected cells.

        Args:
            value (float | str): The concentration.
            unit (str | None): Its unit, None to leave the unit as it is.
        """
        for index in self.concentration_table.selectedIndexes():
            if index.column() == 1:
                self._set_concentration(index.row(), str(value), unit)

    def _show_menu(self, position):
        """Offer common concentrations, and to remove the selected standards.

        Args:
            position (QPoint): Where the user clicked in the table.
        """
        menu = QMenu(self)
        menu.addAction("Set to -1 (Exclude from Calibration)", lambda: self.set_selected(LEFT_OUT))
        menu.addAction("Set to 0 (Blank)", lambda: self.set_selected(0))
        menu.addSeparator()
        common, unit = menu.addMenu("Set Concentration"), units.unit("concentration")
        for value in COMMON:
            common.addAction(f"{value} {unit}", lambda _checked=False, value=value: self.set_selected(value, unit))
        chosen = self._chosen()
        if chosen:
            menu.addSeparator()
            menu.addAction(remove_menu_icon(), remove_menu_label(len(chosen)), self.remove_selected_standards)
        menu.exec(self.concentration_table.viewport().mapToGlobal(position))
        menu.deleteLater()

    def _chosen(self):
        """list[Run]: The standards that have a selected cell."""
        rows = {index.row() for index in self.concentration_table.selectedIndexes()}
        return [run for row, run in enumerate(self.standards.values()) if row in rows]

    def remove_selected_standards(self):
        """Remove the standards that have a selected cell, after the user agreed. The fit is taken away."""
        chosen = self._chosen()
        if not chosen:
            QMessageBox.information(self, "Remove Standards",
                                    "Select a cell in the rows of the standards you want to remove.")
            return
        if not confirm_remove_samples(self, [run.name for run in chosen],
                                      "The ionic calibration and transport rate are cleared — calculate again."):
            return
        typed = self._typed()
        for run in chosen:
            del self.standards[run.path]
            self._points_left_out.discard(run.path)
        self._list_standards(typed)
        self.concentration_table.clearSelection()
        self._forget_fit()
        self.removed.emit()
        self.signals_changed.emit()
        mark_project_unsaved(self)

    def use_isotope(self, isotope):
        """Work with another isotope from now on; the fit of the one before is taken away.

        Args:
            isotope (Isotope): The isotope, whose signals were read already.
        """
        self.isotope = isotope
        self._forget_fit()

    def _forget_fit(self):
        """Take the fit away, and show the signal of the standard that was shown last."""
        self._fits = None
        self.view_toggle_button.setEnabled(False)
        self.ionic_exclusion_status_label.setText("")
        self._show_signal()
        self.fit_changed.emit()

    def show_standard(self, row):
        """Show the signal of a standard. The user can leave out time ranges there.

        Args:
            row (int): Its row in the table.
        """
        self._shown = list(self.standards)[row]
        self._show_signal()

    def _show_signal(self):
        """Show the signal of the standard that was clicked last, instead of the fit."""
        plot, run = self.calibration_raw_plot, self.standards.get(self._shown)
        self._plots.setCurrentWidget(plot)
        self.view_toggle_button.setText("📈 Show Calibration")
        plot.clear()
        plot.setLabel("left", "Counts")
        plot.setLabel("bottom", "Time (s)")
        ready = run is not None and run.signal is not None
        with QSignalBlocker(plot):
            plot.set_exclusion_regions(regions_of(run.regions, self.isotope.name) if ready else [])
        plot.setTitle(None)
        if run is None:
            self.calibration_sample_label.setText("Click a sample row above to view its data")
        elif self.isotope is None:
            self.calibration_sample_label.setText("Please select an element first")
        elif not ready:
            self.calibration_sample_label.setText(f"{run.name} - Error: {run.error}")
        else:
            source = SOURCES[run.kind].upper()
            add_line(plot, run.time, run.signal, "Raw Signal")
            show_closed(plot, run.time, run.signal)
            plot.setTitle(f"Raw Data - {run.name} ({self.isotope.name}) [{source}]")
            plot.wear_look()
            self.calibration_sample_label.setText(
                f"{run.name} - Avg: {np.nanmean(run.signal):.1f} counts [{source}]")

    def _keep_regions(self):
        """Keep the time ranges on the plot, for the next calculation."""
        run = self.standards.get(self._shown)
        if run is not None and self.isotope is not None:
            run.regions = after_editing(
                run.regions, self.calibration_raw_plot.get_exclusion_regions(), self.isotope.name)
            mark_project_unsaved(self)
            self.signals_changed.emit()

    def regions_changed(self):
        """Use the standards again after a warning left out a time range of one, or took it back."""
        mark_project_unsaved(self)
        if self._fits:
            self.calculate_calibration()
        self._show_signal()

    def calculate_calibration(self):
        """Fit a line through the standards: their mean signal at their concentration."""
        if self.isotope is None or not self.standards:
            QMessageBox.warning(self, "Error", "Please select an element first." if self.isotope is None
                                else "Please select calibration folders first.")
            return
        try:
            points = self._points()
        except ValueError as error:
            QMessageBox.warning(self, "Error", str(error))
            return
        if len(points) < 2:
            QMessageBox.warning(self, "Insufficient Data", "Need at least 2 valid calibration points.")
            return
        self._points_left_out &= {run.path for run, *_ in points}
        runs, *values = zip(*points)
        if self._fit(runs, *map(np.array, values)):
            self.view_toggle_button.setEnabled(True)
            self.show_fit()
        else:
            QMessageBox.warning(self, "Insufficient Data", "Need at least 2 included calibration points.")

    def _points(self):
        """The standards that are used.

        Returns:
            list[tuple]: Each standard with its concentration in ppb, and the
            mean and the spread of its signal in counts/s.

        Raises:
            ValueError: A concentration is no number, or a standard has no signal.
        """
        points = []
        for row, (path, (text, unit)) in enumerate(self._typed().items()):
            run = self.standards[path]
            try:
                concentration = float(text)
            except ValueError as error:
                raise ValueError(f"Invalid concentration for row {row + 1}: {error}") from error
            if concentration == float(LEFT_OUT):
                continue
            if run.signal is None:
                raise ValueError(f"“{run.name}” has no signal of {self.isotope.name}: {run.error}\n\n"
                                 "Type -1 as its concentration to leave it out.")
            kept = run.signal[kept_points(run.time, regions_of(run.regions, self.isotope.name))]
            if len(kept):
                rates = kept / run.dwell
                points.append((run, in_ppb(concentration, unit), float(np.mean(rates)), float(np.std(rates))))
        return points

    def _fit(self, runs, concentrations, signals, spreads):
        """Fit a line in every way through the points that are not left out.

        Returns:
            bool: False when there are too few points, the fit from before stays.
        """
        used = np.array([run.path not in self._points_left_out for run in runs])
        fits = run_all_fits_on_subset(concentrations, signals, spreads, used, "N/A")
        if fits is not None:
            self._fits = {**fits, "runs": runs}
            self.fit_changed.emit()
        return fits is not None

    def used_points(self):
        """The points that the line goes through.

        Returns:
            list[tuple[Run, float, float]]: Each standard with its
            concentration in ppb and its mean signal in counts/s; empty without
            a fit.
        """
        if not self._fits:
            return []
        return [(run, x, y) for run, x, y in zip(self._fits["runs"], self._fits["x"], self._fits["y"])
                if run.path not in self._points_left_out]

    def is_left_out(self, path):
        """Whether a standard is left out of the line.

        Args:
            path (str): Path of its run.
        """
        return path in self._points_left_out

    def effect_without(self, path):
        """What leaving a standard out does to the line that is chosen.

        Args:
            path (str): Path of its run.

        Returns:
            tuple[float, float, float] | None: R² with it and without it, and
            the change of the slope; None when too few would be left.
        """
        used = np.array([run.path != path and run.path not in self._points_left_out for run in self._fits["runs"]])
        fits = run_all_fits_on_subset(*(np.array(self._fits[key]) for key in ("x", "y", "y_std")), used, "N/A")
        if fits is None or not self.fit["slope"]:
            return None
        after = fits[FITS[self.calibration_method_combo.currentText()]]
        return self.fit["r_squared"], after["r_squared"], after["slope"] / self.fit["slope"] - 1

    def leave_out(self, path, out):
        """Leave a standard out of the line, or take it back.

        Args:
            path (str): Path of its run.
            out (bool): False to take it back.
        """
        paths = [run.path for run in self._fits["runs"]] if self._fits else []
        if path in paths and self.is_left_out(path) != out:
            self.toggle_point(paths.index(path))

    def toggle_point(self, number):
        """Leave a point out of the fit, or take it in again.

        Args:
            number (int): Which point of the plot was clicked.
        """
        if not self._fits or not 0 <= number < len(self._fits["runs"]):
            return
        before = set(self._points_left_out)
        self._points_left_out ^= {self._fits["runs"][number].path}
        if self._fit(self._fits["runs"], *(np.array(self._fits[key]) for key in ("x", "y", "y_std"))):
            self._draw_fit()
        else:
            self._points_left_out = before
            self.ionic_exclusion_status_label.setText("Cannot exclude: a fit needs at least 2 included points.")

    def toggle_view(self):
        """Show the fit instead of the signal of a standard, or the other way round."""
        if self._plots.currentWidget() is self.calibration_widget:
            self._show_signal()
        else:
            self.show_fit()

    def show_fit(self):
        """Show the points and the line instead of the signal of a standard."""
        self._plots.setCurrentWidget(self.calibration_widget)
        self.view_toggle_button.setText("📊 Show Raw Data")
        self._draw_fit()

    def _draw_fit(self):
        """Draw the points and the chosen fit, when they are on the screen."""
        if not self._fits or self._plots.currentWidget() is not self.calibration_widget:
            return
        runs, fit = self._fits["runs"], self.fit
        left_out = {number for number, run in enumerate(runs) if run.path in self._points_left_out}
        used = [number not in left_out for number in range(len(runs))]
        method = self.calibration_method_combo.currentText()
        x = shown(np.asarray(self._fits["x"], dtype=float), "concentration")
        stats = {key: fit[key] for key in ("slope", "intercept", "r_squared")}
        self.calibration_widget.update_plot(
            x_data=x, y_data=self._fits["y"], y_std=self._fits["y_std"], method=FITS[method],
            y_fit=fit["y_fit"], key="Ionic calibration", excluded_indices=left_out,
            folder_names=[run.name for run in runs],
            fit_stats={**stats, "slope": shown(stats["slope"], "slope")},
            outlier_indices=off_the_line(self._fits["x"], self._fits["y"], used), unit_label=units.unit("concentration"))
        self.calibration_widget.setLabel("bottom", unit_title("Concentration [ppb]"))
        self.calibration_widget.setLabel("left", "Signal [cps]")
        self.calibration_widget.setTitle(f"Ionic Calibration Results ({method})")
        self.ionic_exclusion_status_label.setText(
            f"{len(left_out)}/{len(runs)} excluded  (click to toggle)" if left_out
            else f"{len(runs)} points  (click a point to exclude it)")

    def attach(self, project, index):
        """Read the signals of the standards from a project from now on.

        Args:
            project (str | None): The project.
            index (dict): Where the signal of each standard is in it, by path.
        """
        self.project = project
        for run in self.standards.values():
            run.stored = index.get(run.path)

    def state(self):
        """What a project keeps of the standards besides their signals.

        Returns:
            dict: The state. Version 1.15 reads the same.
        """
        of_isotope, of_all = standard_ranges_to_project(
            {run.path: run.regions for run in self.standards.values()}, [self.isotope] if self.isotope else [])
        return {
            "calibration_folder_paths": list(self.standards),
            "calibration_meta": {run.path: {**notes_of(run), "source_type": SOURCES[run.kind], "run_info": run.info}
                                 for run in self.standards.values()},
            "concentration_rows": [{"conc": text, "unit": unit} for text, unit in self._typed().values()],
            "ionic_method": self.calibration_method_combo.currentText(),
            "ionic_calibrated": self._fits is not None,
            "ionic_excl_element": of_isotope,
            "ionic_excl_sample": of_all,
            "ionic_excluded_folders": sorted(self._points_left_out),
        }

    def restore(self, state, project, index):
        """Fill the list of standards from a project, without their signals.

        Args:
            state (dict): From :meth:`state`.
            project (str | None): The project.
            index (dict): Where the signal of each standard is in it, by path.
        """
        notes = state.get("calibration_meta") or {}
        regions = standard_ranges_from_project(state.get("ionic_excl_element"), state.get("ionic_excl_sample"))
        self.standards = {}
        for path in state.get("calibration_folder_paths") or ():
            run = run_from(path, notes.get(path) or {}, index.get(path))
            run.name = free_name(run.name, {other.name for other in self.standards.values()})
            run.regions = regions.get(path, [])
            self.standards[path] = run
        self.project = project
        self._points_left_out = set(state.get("ionic_excluded_folders") or ())
        self.calibration_method_combo.setCurrentText(state.get("ionic_method") or "")
        self._list_standards({path: (str(row.get("conc", LEFT_OUT)), row.get("unit") or "ppb") for path, row
                              in zip(self.standards, state.get("concentration_rows") or ())})
