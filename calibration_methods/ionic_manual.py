"""The tab of the Sensitivity window in which slopes are typed by hand."""
from __future__ import annotations

from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from ui import icons
from ui.widgets.amounts import AmountBox, show_amounts, shown, unit_title
from calibration_methods.te_common import action_button, fixed_item, save_csv
from core.calibration.sensitivity_fits import SMALLEST_SLOPE
from core.model.elements import density_of

TITLES = ("Isotope", "Override", "Manual Slope (cps/ppb)", "Density (g/cm³)")


class ManualTab(QWidget):
    """Lists the isotopes, with a box for the slope of each."""

    changed = Signal(bool)
    """The user changed the fits; a session file always misses it."""

    told = Signal(str, int)
    """A message for the status bar, and how long it stays in ms."""

    def __init__(self, fits, parent=None):
        """Build the tab, still without isotopes.

        Args:
            fits (SensitivityFits): The fits.
            parent (QWidget | None): Parent widget.
        """
        super().__init__(parent)
        self._fits = fits
        self._rows = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)
        hint = QLabel("Tick Override to replace the fitted slope of an isotope by a manual one. "
                      "It starts from the Simple-linear fit and can be edited in its row; "
                      "LOD and LOQ follow the slope. Untick to return to the best fit.")
        hint.setWordWrap(True)
        hint.setObjectName("helpWarning")
        layout.addWidget(hint)
        for title, fill in (("Global Controls", self._build_global), ("Element Sensitivity Settings", self._build_table)):
            group = QGroupBox(title)
            inside = QVBoxLayout(group)
            inside.setContentsMargins(10, 15, 10, 10)
            fill(inside)
            layout.addWidget(group)

    def _build_global(self, layout):
        self.global_manual_slope_input = AmountBox("slope", " cps/ppb")
        self.global_manual_slope_input.setRange(0.01, 1e15)
        self.global_manual_slope_input.setDecimals(2)
        self.global_manual_slope_input.setValue(10.0)
        row = QHBoxLayout()
        row.addWidget(QLabel("Global Manual Slope:"))
        row.addWidget(self.global_manual_slope_input)
        row.addWidget(action_button("Override All", self.apply_global_slope_to_all,
                                    tip="Override every isotope with this slope"))
        row.addWidget(action_button("Apply to Overridden", self.apply_global_slope_to_checked,
                                    tip="Give this slope to the isotopes whose Override is ticked"))
        row.addStretch()
        layout.addLayout(row)

    def _build_table(self, layout):
        table = self.sensitivity_table = QTableWidget(0, len(TITLES))
        show_amounts(table, TITLES, {})
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        table.setAlternatingRowColors(True)
        table.setMinimumHeight(300)
        layout.addWidget(table)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(action_button("Export Sensitivity Settings", self.export_slopes, icon=icons.EXPORT))
        layout.addLayout(row)

    def first_slope(self):
        """The slope that typing by hand starts from without a fit.

        Returns:
            float: Counts/s per ppb.
        """
        return self.global_manual_slope_input.value()

    def set_isotopes(self, isotopes):
        """Give each isotope a row.

        Args:
            isotopes (Iterable[Isotope]): The isotopes.
        """
        table = self.sensitivity_table
        table.setRowCount(0)
        self._rows = {}
        for row, isotope in enumerate(isotopes):
            table.insertRow(row)
            box = QCheckBox()
            box.setToolTip("Use the manual slope for this isotope instead of a fitted one")
            box.toggled.connect(lambda checked, name=isotope.name: self._override(name, checked))
            slope = AmountBox("slope", " cps/ppb")
            slope.setRange(SMALLEST_SLOPE, 1e15)
            slope.setDecimals(6)
            slope.setGroupSeparatorShown(True)
            slope.setKeyboardTracking(False)
            slope.valueChanged.connect(lambda value, name=isotope.name: self._type(name, value))
            density = density_of(isotope.element)
            table.setItem(row, 0, fixed_item(isotope.name))
            table.setCellWidget(row, 1, box)
            table.setCellWidget(row, 2, slope)
            table.setItem(row, 3, fixed_item(f"{density:.4f}" if isinstance(density, (int, float)) else "N/A"))
            self._rows[isotope.name] = box, slope
        self.refresh()

    def refresh(self):
        """Show the slopes again after the fits changed.

        A slope that is not typed by hand is the one that typing starts from.
        """
        for name, (box, slope) in self._rows.items():
            typed = self._fits.typed.get(name)
            with QSignalBlocker(box), QSignalBlocker(slope):
                box.setChecked(typed is not None)
                slope.setValue(typed["slope"] if typed else self._fits.first_slope(name, self.first_slope()))
            slope.setEnabled(typed is not None)

    def _override(self, name, checked):
        """Type the slope of an isotope by hand from now on, or use the best fit again."""
        if checked:
            self._fits.type_slope(name, self._fits.first_slope(name, self.first_slope()))
        else:
            self._fits.forget_slope(name)
        self.refresh()
        self.changed.emit(True)

    def _type(self, name, slope):
        if self._fits.type_slope(name, slope):
            self.changed.emit(True)

    def _type_for(self, names):
        """Give isotopes the slope for all of them."""
        slope = self.first_slope()
        for name in names:
            self._fits.type_slope(name, slope)
        self.refresh()
        self.changed.emit(True)
        return slope

    def apply_global_slope_to_all(self):
        """Give every isotope the slope for all of them."""
        slope = self._type_for(self._rows)
        self.told.emit(f"Manual slope {shown(slope, 'slope'):.4g} applied to {len(self._rows)} isotopes", 3000)

    def apply_global_slope_to_checked(self):
        """Give the slope for all of them to the isotopes whose slope is typed by hand."""
        names = [name for name in self._rows if name in self._fits.typed]
        slope = self._type_for(names)
        self.told.emit(f"Manual slope {shown(slope, 'slope'):.4g} applied to {len(names)} overridden isotopes", 3000)

    def export_slopes(self):
        """Write the table to a CSV file."""
        if not self._rows:
            QMessageBox.warning(self, "No Data", "No sensitivity settings to export.")
            return
        save_csv(self, "Export Sensitivity Settings", [
            ["Isotope", "Override Enabled", unit_title("Manual Slope (cps/ppb)"), "Density (g/cm³)"],
            *([name, "Yes" if box.isChecked() else "No", f"{shown(slope.value(), 'slope'):.6e}",
               self.sensitivity_table.item(row, 3).text()]
              for row, (name, (box, slope)) in enumerate(self._rows.items()))])
