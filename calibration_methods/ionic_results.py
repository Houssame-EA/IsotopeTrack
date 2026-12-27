"""The tab of the Sensitivity window with the fit of an isotope, and the results of all of them."""
from __future__ import annotations

from collections import Counter
from pathlib import Path

import numpy as np
from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from calibration_methods.result_tiles import number_text
from ui import icons
from ui.widgets.amounts import (
    AmountBox,
    UnitFollower,
    show_amounts,
    shown,
    unit_title,
)
from calibration_methods.te_common import action_button, save_csv
from core.calibration.sensitivity import FITS
from core.calibration.sensitivity_fits import BEST, MANUAL
from core.checks.linearity import off_the_line
from core.model import Isotope
from tools.theme import theme
from utils.unit import units
from widget.calibration_plot import CalibrationPlotWidget

ALL = "All Results"
"""What the filter shows of every isotope: all of its fits, or else the one that is used."""

TITLES = ("Isotope", "Method", "Slope (cps/ppb)", "Intercept (cps)", "BEC (ppb)", "R²",
          "Density (g/cm³)", "LOD (ppb)", "LOQ (ppb)")


class _Number(QTableWidgetItem):
    """A cell with a number, which is sorted by its value."""

    def __init__(self, text, value):
        super().__init__(text)
        self.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.value = value if isinstance(value, (int, float)) and np.isfinite(value) else -np.inf

    def __lt__(self, other):
        return self.value < other.value if isinstance(other, _Number) else super().__lt__(other)


def r_squared_text(value, digits=4):
    """R² as it is shown.

    Args:
        value (float | None): R², not a number for a slope typed by hand.
        digits (int): Digits after the point.

    Returns:
        str: The number, ``"—"`` when there is none.
    """
    return f"{value:.{digits}f}" if value is not None and np.isfinite(value) else "—"


def separator():
    """A line between two groups of controls.

    Returns:
        QFrame: The line.
    """
    line = QFrame()
    line.setObjectName("fbSep")
    line.setFrameShape(QFrame.Shape.VLine)
    return line


def _colors():
    """dict[str, QColor]: The colours of a method in the table, for the present theme."""
    p = theme.palette
    manual, best, chosen, base = (("#5a3a2a", "#2a4a2a", "#1f3a52", p.bg_tertiary) if p.name == "dark"
                                  else ("#ffe6cc", "#e8f5e8", "#e6f3ff", "#f8f9fa"))
    return {"manual": QColor(manual), "best": QColor(best), "chosen": QColor(chosen), "base": QColor(base),
            "text": QColor(p.text_primary)}


SHOWN_KINDS = ("slope", None, "concentration", "concentration", "concentration")
"""What the numbers of :func:`_shown_fit` are."""


def _shown_fit(fit):
    """Slope, intercept, BEC, LOD and LOQ of a fit in the chosen unit; it can miss some of them."""
    return [shown(fit.get(key, 0), kind) if kind and fit.get(key, 0) is not None else fit.get(key, 0)
            for key, kind in (("slope", "slope"), ("intercept", None), ("bec", "concentration"),
                              ("lod", "concentration"), ("loq", "concentration"))]


class ResultsTab(QWidget):
    """Shows the fits, and lets the user choose one of them for each isotope.

    Attributes:
        icons (list[tuple]): The buttons with an icon, its name, and whether it
            is on the accent colour; the window draws them for each theme.
    """

    changed = Signal(bool)
    """The user changed the fits; with whether a session file misses it."""

    told = Signal(str, int)
    """A message for the status bar, and how long it stays in ms."""

    def __init__(self, fits, first_slope, parent=None):
        """Build the tab.

        Args:
            fits (SensitivityFits): The fits.
            first_slope (callable): Gives the slope that typing by hand starts
                from when an isotope has no fit.
            parent (QWidget | None): Parent widget.
        """
        super().__init__(parent)
        self._fits = fits
        self._first_slope = first_slope
        self.icons = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)
        splitter = QSplitter(Qt.Orientation.Vertical)
        for title, fill in (("Calibration Plot", self._build_plot), ("Calibration Results", self._build_table)):
            group = QGroupBox(title)
            inside = QVBoxLayout(group)
            inside.setContentsMargins(10, 15, 10, 10)
            fill(inside)
            splitter.addWidget(group)
        splitter.setSizes([500, 300])
        layout.addWidget(splitter)
        for keys, step in (("Ctrl+Left", -1), ("Ctrl+Right", 1), ("Left", -1), ("Right", 1)):
            shortcut = QShortcut(QKeySequence(keys), self, context=Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(lambda step=step: self._go(step, around=True))
        UnitFollower(self, self._units_changed)

    def _units_changed(self):
        """Show the fits in the units that the user chose."""
        if self._fits.results:
            listed = self.results_table.rowCount() > 1
            self._show_chosen()
            if listed:
                self._filter()

    def _build_plot(self, layout):
        """Build the controls and the plot of one isotope."""
        row = QHBoxLayout()
        row.setSpacing(6)
        self.element_isotope_combo = QComboBox()
        self.element_isotope_combo.setMinimumWidth(90)
        self.element_isotope_combo.setMaximumWidth(120)
        self.element_isotope_combo.currentTextChanged.connect(lambda _text: self._show_chosen())
        row.addWidget(QLabel("Isotope"))
        row.addWidget(self._arrow("fa6s.chevron-left", "Previous isotope", -1))
        row.addWidget(self.element_isotope_combo)
        row.addWidget(self._arrow("fa6s.chevron-right", "Next isotope", 1))
        row.addWidget(separator())

        self.calibration_method_combo = QComboBox()
        self.calibration_method_combo.addItems(FITS)
        self.calibration_method_combo.setMinimumWidth(130)
        self.calibration_method_combo.currentTextChanged.connect(self._choose_method)
        self.manual_slope_input = AmountBox("slope", " cps/ppb")
        self.manual_slope_input.setRange(1e-4, 1e15)
        self.manual_slope_input.setDecimals(4)
        self.manual_slope_input.setValue(10.0)
        self.manual_slope_input.setGroupSeparatorShown(True)
        self.manual_slope_input.setMinimumWidth(160)
        self.manual_slope_input.setToolTip("Manual calibration slope for the current isotope.\n"
                                           "Changes are applied live.")
        self.manual_slope_input.editingFinished.connect(self._type_slope)
        self._manual_controls = (QLabel("Slope"), self.manual_slope_input, action_button(
            "Match fit", self._match_fit, width=80, tip="Copy the Simple linear slope into the manual input."))
        row.addWidget(QLabel("Method"))
        row.addWidget(self.calibration_method_combo)
        for widget in self._manual_controls:
            widget.setVisible(False)
            row.addWidget(widget)
        row.addWidget(separator())

        self.global_method_combo = QComboBox()
        self.global_method_combo.addItems([BEST, *FITS])
        self.global_method_combo.setMinimumWidth(120)
        self.global_method_combo.setToolTip("Set calibration method for all isotopes at once")
        row.addWidget(QLabel("Apply to all"))
        row.addWidget(self.global_method_combo)
        row.addWidget(action_button("Apply", self.apply_global_method, width=70,
                                    tip="Apply selected method to all isotopes"))
        row.addWidget(separator())
        self.exclusion_status_label = QLabel()
        self.exclusion_status_label.setObjectName("fbHint")
        row.addWidget(action_button("Include all", self.take_all_back,
                                    tip="Clear all exclusions for the current isotope."))
        row.addWidget(self.exclusion_status_label)
        row.addStretch()
        layout.addLayout(row)
        self.calibration_widget = CalibrationPlotWidget()
        self.calibration_widget.setMinimumHeight(280)
        self.calibration_widget.point_exclusion_toggled.connect(self.toggle_point)
        layout.addWidget(self.calibration_widget)

    def _arrow(self, icon, tip, step):
        """A button that goes to another isotope."""
        button = QToolButton()
        button.setAutoRaise(True)
        button.setToolTip(tip)
        button.clicked.connect(lambda: self._go(step))
        self.icons.append((button, icon, False))
        return button

    def _build_table(self, layout):
        """Build the table with the results, and its filter."""
        row = QHBoxLayout()
        self.filter_combo = QComboBox()
        self.filter_combo.addItems([ALL, "Show Best Method Only"])
        self.filter_combo.currentIndexChanged.connect(lambda _index: self._filter())
        row.addWidget(QLabel("Filter Results:"))
        row.addWidget(self.filter_combo)
        row.addStretch()
        row.addWidget(action_button("Export Results", self.export_results, icon=icons.EXPORT))
        layout.addLayout(row)
        table = self.results_table = QTableWidget(0, len(TITLES))
        show_amounts(table, TITLES, {})
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        table.horizontalHeader().setSectionsClickable(True)
        table.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        table.setAlternatingRowColors(True)
        table.setMinimumHeight(200)
        table.setSortingEnabled(True)
        layout.addWidget(table)

    def apply_theme(self):
        """Use the colours of the theme for the rows of the table."""
        if self._fits.results:
            self.list_results()

    @property
    def isotope(self):
        """str | None: Name of the isotope that is shown."""
        return self.element_isotope_combo.currentData()

    def set_isotopes(self, isotopes):
        """Offer these isotopes, and show the first one.

        Args:
            isotopes (Iterable[Isotope]): The isotopes.
        """
        self.element_isotope_combo.clear()
        for isotope in isotopes:
            self.element_isotope_combo.addItem(isotope.name, isotope.name)

    def show_isotope(self, isotope):
        """Show another isotope.

        Args:
            isotope (str): Its name.
        """
        self.element_isotope_combo.setCurrentIndex(max(self.element_isotope_combo.findData(isotope), 0))

    def _go(self, step, around=False):
        """Show the isotope before or after this one."""
        combo = self.element_isotope_combo
        number = combo.currentIndex() + step
        if combo.count() and (around or 0 <= number < combo.count()):
            combo.setCurrentIndex(number % combo.count())

    def refresh(self):
        """Show the fits again after they changed outside of this tab."""
        self.list_results()
        self._show_chosen()

    def _show_chosen(self):
        """Show the isotope with the fit that is used for it."""
        if self.isotope in self._fits.results:
            with QSignalBlocker(self.calibration_method_combo):
                self.calibration_method_combo.setCurrentText(self._fits.chosen.get(self.isotope, ""))
            self._show()

    def _show(self):
        """Show the isotope with the fit in the list of methods."""
        found, method = self._fits.results.get(self.isotope), self.calibration_method_combo.currentText()
        fit = (found or {}).get(FITS[method])
        if not fit:
            return
        paths, left_out = found["folders"], self._fits.left_out.get(self.isotope, set())
        numbers = {number for number, path in enumerate(paths) if path in left_out}
        stats = {key: fit[key] for key in ("slope", "intercept", "r_squared")}
        self.calibration_widget.update_plot(
            x_data=shown(np.asarray(found["x"], dtype=float), "concentration"), y_data=found["y"], y_std=found["y_std"], method=FITS[method], y_fit=fit["y_fit"],
            key=self.isotope, excluded_indices=numbers, folder_names=[Path(path).name for path in paths],
            fit_stats={**stats, "slope": shown(stats["slope"], "slope")},
            outlier_indices=off_the_line(found["x"], found["y"], [path not in left_out for path in paths]),
            unit_label=units.unit("concentration"))
        self.calibration_widget.setLabel("bottom", unit_title("Concentration [ppb]"))
        self.calibration_widget.setLabel("left", "Signal [cps]")
        self.calibration_widget.setTitle(f"{Isotope.named(self.isotope).superscript} · {method}")
        self.exclusion_status_label.setText(
            f"{len(left_out)}/{len(paths)} excluded  (click to toggle)" if left_out
            else f"{len(paths)} points  (click a point to exclude it)" if paths else "")
        for widget in self._manual_controls:
            widget.setVisible(method == MANUAL)
        if method == MANUAL:
            with QSignalBlocker(self.manual_slope_input):
                self.manual_slope_input.setValue(fit["slope"])
        self.results_table.setRowCount(1)
        self._write_row(0, self.isotope, method, digits=7)

    def _choose_method(self, method):
        """Use another fit for the isotope that is shown."""
        if not self.isotope:
            return
        typed = self.isotope in self._fits.typed
        self._fits.choose(self.isotope, method, self._first_slope())
        self.changed.emit(typed != (self.isotope in self._fits.typed))
        self._show()

    def _type_slope(self):
        """Use the slope that was typed for the isotope that is shown."""
        if (self.calibration_method_combo.currentText() == MANUAL and self.isotope in self._fits.results
                and self._fits.type_slope(self.isotope, self.manual_slope_input.value())):
            self._show()
            self.list_results()
            self.changed.emit(True)

    def _match_fit(self):
        """Type the slope of the simple line."""
        slope = self._fits.results.get(self.isotope, {}).get("simple", {}).get("slope", 0.0)
        if slope <= 0:
            self.told.emit("No Simple-linear slope available to copy.", 3000)
            return
        self.manual_slope_input.setValue(slope)
        self._type_slope()

    def apply_global_method(self):
        """Use the chosen fit for all isotopes. A slope typed by hand stays, unless the best fits are chosen."""
        if not self._fits.results:
            QMessageBox.information(self, "No Data",
                                    "No calibration results available. Please calculate calibration first.")
            return
        method = self.global_method_combo.currentText()
        isotopes = [self.element_isotope_combo.itemText(n) for n in range(self.element_isotope_combo.count())]
        self._fits.choose_for_all(method, isotopes, self._first_slope())
        self.refresh()
        self.changed.emit(method == MANUAL)
        self.told.emit(f"Applied {method} to all isotopes", 3000)

    def toggle_point(self, number):
        """Leave a standard out of the fits of the isotope that is shown, or take it back.

        Args:
            number (int): Which point was clicked.
        """
        found = self._fits.results.get(self.isotope)
        if not found or not 0 <= number < len(found["folders"]):
            return
        if not self._fits.toggle(self.isotope, number):
            self.told.emit("Cannot exclude: a fit needs at least 2 included points.", 4000)
            return
        self._show()
        self.list_results()
        self.changed.emit(True)

    def take_all_back(self):
        """Use all standards for the isotope that is shown."""
        if not self.isotope:
            return
        if not self._fits.take_all_back(self.isotope):
            self.told.emit("No exclusions to reset.", 2000)
            return
        self._show()
        self.list_results()
        self.changed.emit(True)
        self.told.emit(f"Reset exclusions for {self.isotope}", 3000)

    def _write_row(self, row, isotope, method, digits=4):
        """Write a fit of an isotope in a row of the table.

        Returns:
            list[QTableWidgetItem]: Its cells.
        """
        found = self._fits.results[isotope]
        fit, density = found[FITS[method]], found.get("density", "N/A")
        slope, intercept, bec, lod, loq = (
            _Number(number_text(value, digits, kind), value) for value, kind in zip(_shown_fit(fit), SHOWN_KINDS))
        r2 = fit.get("r_squared", 0)
        items = [QTableWidgetItem(isotope), QTableWidgetItem(method), slope, intercept, bec,
                 _Number(r_squared_text(r2, max(4, digits - 1)), r2),
                 _Number(f"{density:.4f}" if isinstance(density, (int, float)) else str(density), density), lod, loq]
        for column, item in enumerate(items):
            self.results_table.setItem(row, column, item)
        return items

    def list_results(self):
        """List all fits of every isotope, with the one that is used in colour."""
        table, colors = self.results_table, _colors()
        fits = [(isotope, method) for isotope, found in self._fits.results.items()
                for method, key in FITS.items() if found.get(key)]
        table.setSortingEnabled(False)
        table.setRowCount(len(fits))
        for row, (isotope, method) in enumerate(fits):
            items = self._write_row(row, isotope, method)
            if method == self._fits.chosen.get(isotope):
                for item in items:
                    _paint(item, colors["manual" if method == MANUAL else "chosen"], colors["text"])
        table.setSortingEnabled(True)

    def _filter(self):
        """List all fits, or only the one that is used for each isotope."""
        if self.filter_combo.currentText() == ALL:
            self.list_results()
        else:
            self._list_used()

    def _list_used(self):
        """List the fit that is used for each isotope, with how it was chosen."""
        table, colors, fits = self.results_table, _colors(), self._fits
        used = {isotope: fits.chosen.get(isotope) or fits.best(isotope) for isotope in fits.results}
        used = {isotope: method for isotope, method in used.items() if fits.results[isotope].get(FITS[method])}
        table.setSortingEnabled(False)
        table.setRowCount(len(used))
        best = 0
        for row, (isotope, method) in enumerate(used.items()):
            fit = fits.results[isotope][FITS[method]]
            for item in (items := self._write_row(row, isotope, method)):
                _paint(item, colors["base"], colors["text"])
            if method == MANUAL:
                how, tip = "manual", f"Manual override (slope = {shown(fit['slope'], 'slope'):.2e})"
            elif method == fits.best(isotope):
                how, tip = "best", f"Auto-selected based on highest R² ({fit['r_squared']:.4f})"
                best += 1
            else:
                how, tip = "chosen", f"Manually selected (R² = {r_squared_text(fit['r_squared'])})"
            items[1].setBackground(QBrush(colors[how]))
            items[1].setToolTip(tip)
        table.setSortingEnabled(True)
        if used:
            counts = ", ".join(f"{method}: {count}" for method, count in Counter(used.values()).items())
            self.told.emit(f"Methods - {counts} | Selection - Auto: {best}, Manual: {len(used) - best}", 8000)

    def export_results(self):
        """Write all fits of every isotope to a CSV file."""
        if not self._fits.results:
            QMessageBox.warning(self, "No Data", "No calibration results to export.")
            return
        rows = [[unit_title(text).replace("R²", "R-squared") for text in TITLES]]
        for isotope, found in self._fits.results.items():
            for method, key in FITS.items():
                fit = found.get(key)
                if fit:
                    slope, intercept, bec, lod, loq = (
                        f"{value:.6e}" for value in _shown_fit(fit))
                    rows.append([isotope, method, slope, intercept, bec, f"{fit.get('r_squared', 0):.6f}",
                                 str(found.get("density", "N/A")), lod, loq])
        save_csv(self, "Export Calibration Results", rows)


def _paint(item, background, text):
    """Give a cell its colours."""
    item.setBackground(QBrush(background))
    item.setForeground(QBrush(text))
