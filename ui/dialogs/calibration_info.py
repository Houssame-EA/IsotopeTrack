"""The window with the results of all calibrations: the transport rate, the sensitivities and their limits."""
from __future__ import annotations

import csv
import logging
from dataclasses import dataclass

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    QRectF,
    QSortFilterProxyModel,
    Qt,
)
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QStyledItemDelegate,
    QTableView,
    QVBoxLayout,
)

from calibration_methods import calibration_registry
from core.calibration.sensitivity import fit_in_use
from core.model import Isotope
from tools.theme import theme
from ui.widgets.amounts import shown, unit_title
from utils.unit import units
from widget.page_window import PageWindow, button, label, set_up_table

_itk_log = logging.getLogger("IsotopeTrack.ui.dialogs.calibration_info")

GOOD, ACCEPTABLE, FAIR = 0.99, 0.95, 0.8
"""Lowest R² of a fit that is called so."""

SORTED_BY = Qt.ItemDataRole.UserRole
ALL, LOW, WITHOUT = "All isotopes", "R² below 0.99", "Without detection limits"


@dataclass(frozen=True)
class _Column:
    """A column of the table.

    Attributes:
        title (str): Its title, in the base units.
        key (str): Name of its value.
        width (int): In pixels.
        form (str): How its numbers are written, such as ``".3g"``.
        tip (str): What it is.
        kind (str | None): What an amount in the units that the user chose is,
            see :func:`ui.widgets.amounts.factor_of`, or ``"counts"``.
    """

    title: str
    key: str
    width: int
    form: str = ".3g"
    tip: str = ""
    kind: str | None = None

    def text(self, value):
        """A value as it is shown, a dash when there is none."""
        value = self.number(value)
        if value is None:
            return "–"
        if isinstance(value, str):
            return value
        whole = abs(value) >= 1000 and (self.form == ".4g" or self.form == ".3g" and abs(value) < 1e7)
        return units.text(value, self.kind, ",.0f" if whole else self.form)

    def number(self, value):
        """A value in the units that the user chose, None when there is none."""
        if isinstance(value, str):
            return None if value in ("", "N/A") else value
        if value is None or value != value:
            return None
        return shown(float(value), self.kind) if self.kind else float(value)


COLUMNS = (
    _Column("Isotope", "isotope", 64),
    _Column("Fit", "fit", 130, tip="The fit that is used, chosen in the Sensitivity window"),
    _Column("R²", "r_squared", 66, ".4f", "How well the standards are on the line"),
    _Column("Quality", "quality", 96, tip="Good from 0.99, Acceptable from 0.95, Fair from 0.8"),
    _Column("Slope (cps/ppb)", "slope", 132, ".4g", "Counts per second for 1 ppb", "slope"),
    _Column("BEC (ppb)", "bec", 74, tip="Background as a concentration", kind="concentration"),
    _Column("LOD (ppb)", "lod", 74, tip="Limit of detection of the calibration", kind="concentration"),
    _Column("LOQ (ppb)", "loq", 74, tip="Limit of quantification of the calibration", kind="concentration"),
    _Column("Density (g/cm³)", "density", 100, ".4g", "From the Mass Fractions window"),
    _Column("Threshold (counts)", "LOD_counts", 120, ".2f", "Detection threshold in the open sample", "counts"),
    _Column("LOD_MDL (counts)", "LOD_MDL", 116, ".2f", "Smallest particle that can be detected in the open sample", "counts"),
    _Column("MDL (fg)", "MDL", 70, tip="Smallest mass that can be detected", kind="mass"),
    _Column("MQL (fg)", "MQL", 70, tip="Smallest mass that can be quantified", kind="mass"),
    _Column("SDL (nm)", "SDL", 70, ".4g", "Smallest diameter that can be detected", "diameter"),
    _Column("SQL (nm)", "SQL", 70, ".4g", "Smallest diameter that can be quantified", "diameter"),
)


def quality_of(r_squared, fit):
    """How good a fit is, in a word.

    Args:
        r_squared (float | None): Its R².
        fit (str): Its name.
    """
    if fit == "Manual":
        return "Manual"
    if not r_squared or r_squared <= 0:
        return "–"
    return ("Good" if r_squared >= GOOD else "Acceptable" if r_squared >= ACCEPTABLE
            else "Fair" if r_squared >= FAIR else "Poor")


class _Sensitivities(QAbstractTableModel):
    """The calibrated isotopes with their fit and their limits."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows = []

    def show_rows(self, rows):
        """Show other values."""
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        """Number of isotopes."""
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        """Number of columns."""
        return 0 if parent.isValid() else len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        """The titles, in the units that the user chose, with what they mean."""
        if orientation != Qt.Orientation.Horizontal:
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            return unit_title(COLUMNS[section].title)
        if role == Qt.ItemDataRole.ToolTipRole:
            return units.relabel(COLUMNS[section].tip) or None
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return _side(COLUMNS[section])
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        """What a cell shows, and by what it is sorted."""
        row, column = self.rows[index.row()], COLUMNS[index.column()]
        value = row.get(column.key)
        if role == Qt.ItemDataRole.DisplayRole:
            return column.text(value)
        if role == SORTED_BY:
            if column.key in ("isotope", "quality"):
                return row["mass"] if column.key == "isotope" else row.get("r_squared") or -1.0
            return column.text(value) if column.key == "fit" else _in_order(column.number(value))
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return _side(column)
        if role == Qt.ItemDataRole.ForegroundRole and column.text(value) == "–":
            return QColor(theme.palette.text_muted)
        return None


def _side(column):
    """Numbers are on the right of their column."""
    side = Qt.AlignmentFlag.AlignLeft if column.key in ("isotope", "fit", "quality") else Qt.AlignmentFlag.AlignRight
    return side | Qt.AlignmentFlag.AlignVCenter


def _in_order(value):
    """What is not known comes first."""
    return value if isinstance(value, float) else float("-inf")


class _Shown(QSortFilterProxyModel):
    """The isotopes that the user wants to see."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.which, self.text = 0, ""
        self.setSortRole(SORTED_BY)

    def look_for(self, which, text):
        """Show other isotopes."""
        self.beginFilterChange()
        self.which, self.text = which, text.strip().lower()
        self.endFilterChange()

    def filterAcceptsRow(self, number, parent):
        """Whether an isotope is shown."""
        row = self.sourceModel().rows[number]
        if self.text not in row["name"].lower():
            return False
        if self.which == 1:
            return row["quality"] != "Manual" and bool((row.get("r_squared") or 0) < GOOD)
        return self.which == 0 or row.get("MDL") is None


class _Quality(QStyledItemDelegate):
    """Draws the quality with a dot in its colour."""

    def paint(self, painter, option, index):
        """Draw the dot and the word."""
        p, text = theme.palette, index.data()
        color = {"Good": p.success, "Acceptable": p.success, "Fair": p.warning, "Poor": p.danger,
                 "Manual": p.accent}.get(text)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if color:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(color))
            painter.setOpacity(0.55 if text == "Acceptable" else 1.0)
            painter.drawEllipse(QRectF(option.rect.left() + 8, option.rect.center().y() - 3, 8, 8))
            painter.setOpacity(1.0)
        painter.setPen(QColor(p.text_primary if color else p.text_muted))
        painter.setFont(option.font)
        painter.drawText(option.rect.adjusted(22 if color else 8, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, text)
        painter.restore()


class CalibrationInfoDialog(PageWindow):
    """Shows the calibrations, and lets the user choose the transport rates that are averaged.

    Attributes:
        ticks (dict[str, QCheckBox]): Whether each transport rate method is used.
        average_transport_rate (float): Mean of the methods with a tick, in µL/s.
        selected_methods (list[str]): Their names.
    """

    def __init__(self, calibration_results, selected_methods, method_preferences=None, parent=None):
        """Build the window.

        Args:
            calibration_results (dict): The results of all calibrations.
            selected_methods (list[str]): The transport rate methods in use.
            method_preferences (dict | None): Name of the chosen fit, by isotope.
            parent (MainWindow): Window holding the project.
        """
        super().__init__("Calibration Info", "", parent)
        self.resize(1370, 720)
        self.setMinimumSize(860, 460)
        self.calibration_results, self.method_preferences = calibration_results, method_preferences or {}
        self.selected_methods, self.average_transport_rate = list(selected_methods), 0
        self._build_transport_rate(self.add_card("Transport rate"))
        self._build_sensitivity(self.add_card(stretch=1))
        self._buttons()
        self._count_methods()
        units.unitsChanged.connect(self._show_sensitivity)

    def done(self, result):
        """Forget the units when the window is closed."""
        try:
            units.unitsChanged.disconnect(self._show_sensitivity)
        except (TypeError, RuntimeError):
            _itk_log.debug("The units were not connected any more")
        super().done(result)

    # ── Transport rate ─────────────────────────────────────────────────

    def _build_transport_rate(self, card):
        """A row for each method, and the mean of those that are used."""
        grid, self.ticks = QGridLayout(), {}
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(6)
        for row, method in enumerate(calibration_registry.transport_signal_names()):
            rate = self._rate_of(method)
            tick = QCheckBox(method)
            tick.setChecked(method in self.selected_methods)
            tick.setToolTip("Use it for the mean transport rate")
            tick.toggled.connect(self._use_methods)
            efficiency = self._efficiency(rate)
            texts = (f"{rate:.4f} µL/s" if rate is not None else "not calibrated",
                     f"{efficiency:.2f} % efficiency" if efficiency is not None else "")
            grid.addWidget(tick, row, 0)
            for column, text in enumerate(texts, 1):
                grid.addWidget(label(text, "" if rate is not None else "cardNote"), row, column)
            self.ticks[method] = tick
        self._mean, self._mean_note = label("", "infoNumber"), label("", "cardNote")
        self._mean.setAlignment(Qt.AlignmentFlag.AlignRight)
        self._mean_note.setAlignment(Qt.AlignmentFlag.AlignRight)
        result = QVBoxLayout()
        result.setSpacing(0)
        result.addWidget(self._mean)
        result.addWidget(self._mean_note)
        result.addStretch(1)
        row = QHBoxLayout()
        row.addLayout(grid)
        row.addStretch(1)
        row.addLayout(result)
        card.addLayout(row)

    def _rate_of(self, method):
        """The transport rate of a method in µL/s, None when it is not calibrated."""
        return (self.calibration_results.get(method) or {}).get("transport_rate")

    def _efficiency(self, rate):
        """A transport rate as a part of the flow of the sample, in %."""
        return calibration_registry.transport_efficiency_percent(
            rate, getattr(self.parent(), "sample_flow_rate_ul_s", None))

    def _use_methods(self, *_):
        """Use the mean of the methods with a tick, and show the limits that follow."""
        window = self.parent()
        self._count_methods()
        if window is not None:
            window.average_transport_rate = self.average_transport_rate
            window.selected_transport_rate_methods = self.selected_methods
            if getattr(window, "current_sample", None):
                window.calculate_mass_limits()
        self._show_sensitivity()

    def _count_methods(self):
        """Work out the mean transport rate and show it."""
        self.selected_methods = [method for method, tick in self.ticks.items() if tick.isChecked()]
        rates = [rate for rate in map(self._rate_of, self.selected_methods) if rate is not None]
        self.average_transport_rate = sum(rates) / len(rates) if rates else 0
        self._mean.setText(f"{self.average_transport_rate:.4f} µL/s" if rates else "No transport rate")
        efficiency = self._efficiency(self.average_transport_rate) if rates else None
        flow = calibration_registry.flow_rate_summary(self.parent())
        self._mean_note.setText(" · ".join(filter(None, (
            f"mean of {len(rates)} methods" if len(rates) > 1 else "from one method" if rates
            else "choose a calibrated method",
            f"{efficiency:.2f} % efficiency at {flow[0]}" if flow and efficiency is not None else ""))))

    # ── Sensitivity ────────────────────────────────────────────────────

    def _build_sensitivity(self, card):
        """The table of the isotopes, with a search."""
        self._title = label("Sensitivity and detection limits", "cardTitle")
        self._sample = label("", "cardNote")
        self.which = QComboBox()
        self.which.addItems([ALL, LOW, WITHOUT])
        self.which.setMinimumWidth(170)
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText("Search isotopes…")
        self.search_box.setClearButtonEnabled(True)
        self.search_box.setMaximumWidth(180)
        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(self._title)
        head.addWidget(self._sample)
        head.addStretch(1)
        head.addWidget(self.which)
        head.addWidget(self.search_box)
        self.model, self.shown = _Sensitivities(self), _Shown(self)
        self.shown.setSourceModel(self.model)
        self.table = QTableView()
        self.table.setModel(self.shown)
        set_up_table(self.table, [column.width for column in COLUMNS], row_height=28)
        self.table.setItemDelegateForColumn(3, _Quality(self.table))
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self.table.horizontalHeader().setSortIndicatorShown(False)
        self._empty = label("", "pageAbout")
        self._empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card.addLayout(head)
        card.addWidget(self.table, 1)
        card.addWidget(self._empty, 1)
        self.which.currentIndexChanged.connect(self._look)
        self.search_box.textChanged.connect(self._look)
        self._show_sensitivity()

    def _show_sensitivity(self, *_):
        """Show the fits and the limits of the open sample as they are now."""
        window, found = self.parent(), self.calibration_results.get("Ionic Calibration") or {}
        sample = getattr(window, "current_sample", None)
        limits, thresholds = ((getattr(window, name, None) or {}).get(sample) or {}
                              for name in ("element_limits", "element_thresholds"))
        rows = []
        for name in sorted(found, key=lambda name: Isotope.named(name).mass):
            isotope = Isotope.named(name)
            fit, values = fit_in_use(found[name], self.method_preferences.get(name))
            rows.append({**{key: values.get(key) for key in ("slope", "bec", "lod", "loq")},
                         **(limits.get(name) or {}),
                         **{key: (thresholds.get(name) or {}).get(key) for key in ("LOD_counts", "LOD_MDL")},
                         "name": name, "isotope": isotope.superscript, "mass": isotope.mass, "fit": fit,
                         "r_squared": None if fit == "Manual" else values.get("r_squared"),
                         "quality": quality_of(values.get("r_squared"), fit), "density": found[name].get("density")})
        self.model.show_rows(rows)
        self._sample.setText(f"limits of {sample}" if sample and limits else "")
        for number, which in enumerate((ALL, LOW, WITHOUT)):
            self.shown.look_for(number, "")
            self.which.setItemText(number, f"{which} ({self.shown.rowCount()})")
        self._look()

    def _look(self, *_):
        """Show the isotopes that the user wants to see."""
        self.shown.look_for(self.which.currentIndex(), self.search_box.text())
        nothing = not self.shown.rowCount()
        self.table.setVisible(not nothing)
        self._empty.setVisible(nothing)
        self._empty.setText("No isotope to show." if self.model.rows
                            else "No sensitivity yet. Calibrate the isotopes in the Sensitivity window.")

    # ── The rest ───────────────────────────────────────────────────────

    def _buttons(self):
        self.export_button = button("Export…", self.export_calibration_data, tip="Save both tables as a CSV file")
        close = button("Close", self.accept, "primaryBtn")
        close.setDefault(True)
        self.add_buttons([self.export_button], [close])

    def apply_theme(self, *_):
        """Use the colours of the current theme."""
        super().apply_theme()
        self.setStyleSheet(self.styleSheet() + """
            QDialog#pageWindow QLabel#infoNumber { font-size: 22px; font-weight: 600; }""")

    def export_calibration_data(self):
        """Save what the window shows as a CSV file."""
        path, _ = QFileDialog.getSaveFileName(self, "Export Calibration Data", "calibration_data.csv",
                                              "CSV files (*.csv)")
        if path:
            try:
                self.write_to(path)
            except OSError as error:
                _itk_log.exception("Could not export the calibrations")
                QMessageBox.critical(self, "Export Error", f"The file could not be written:\n{error}")

    def write_to(self, path):
        """Write the transport rates and the isotopes that are shown to a file.

        Args:
            path (str): The CSV file.
        """
        with open(path, "w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(["TRANSPORT RATE CALIBRATION"])
            writer.writerow(["Method", "Rate (μL/s)", "Efficiency (%)", "Selected"])
            for method, tick in self.ticks.items():
                rate, efficiency = self._rate_of(method), self._efficiency(self._rate_of(method))
                writer.writerow([method, "" if rate is None else f"{rate:.4f}",
                                 "" if efficiency is None else f"{efficiency:.2f}", "Yes" if tick.isChecked() else "No"])
            writer.writerow([])
            writer.writerow([f"Average Rate: {self.average_transport_rate:.4f} μL/s"])
            flow = calibration_registry.flow_rate_summary(self.parent())
            if flow:
                writer.writerow([f"Sample Flow Rate: {flow[0]}"])
                writer.writerow([f"Transport Efficiency: {flow[1]}"])
            writer.writerow([])
            writer.writerow(["IONIC CALIBRATION"])
            writer.writerow([unit_title(column.title) for column in COLUMNS])
            for number in range(self.shown.rowCount()):
                row = self.model.rows[self.shown.mapToSource(self.shown.index(number, 0)).row()]
                writer.writerow([row["name"], *(self._plain(column, row.get(column.key)) for column in COLUMNS[1:])])

    @staticmethod
    def _plain(column, value):
        """A value with all its digits, for the file."""
        value = column.number(value)
        return "" if value is None else value
