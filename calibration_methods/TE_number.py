"""The number method: the transport rate from how many particles were detected.

The rate is the number of particles that reached the detector per second,
divided by the number of particles per mL of the standard.
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QHBoxLayout,
    QHeaderView,
    QMessageBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from calibration_methods.result_tiles import ResultTiles, number_text
from ui import icons
from ui.widgets.amounts import show_amounts
from calibration_methods.te_common import (
    action_button,
    add_row,
    fixed_item,
    hint_label,
    number_method_transport_rate,
    panel_header,
    row_of,
    texts_of,
)
from calibration_methods.te_window import ICONS, ParticleMethod, rows_by_path
from tools.theme import theme
from ui.widgets.tight_table import TightTable

_itk_log = logging.getLogger("IsotopeTrack.calibration_methods.TE_number")

SOURCES = {"nu": "Folder", "data": "CSV", "tofwerk": "TOFWERK"}
"""Where a sample is from, in the table of the samples."""

NO_RATE = "Transport rate", "—", "no sample could be calculated"
"""What is shown when no rate was found."""


class NumberMethodWidget(ParticleMethod):
    """The window of the number method."""

    NAME = "Number method"
    REMOVED = "Transport rate results are cleared — calculate again."

    TYPED = {2: "100", 3: "400"}
    """What the calculation starts from until the user types something else: 100 nm and 400 ng/L."""

    _rates = ()
    """The transport rates that were calculated last, in µL/s."""

    def __init__(self, parent=None):
        """Build the window, still without samples.

        Args:
            parent (QWidget | None): Parent widget.
        """
        super().__init__(parent)
        self.setWindowTitle("Number Method — Transport Rate Calibration")

    def _build_samples(self, layout):
        layout.addWidget(hint_label("Select multiple folders containing particle analysis data. "
                                    "Each folder represents one sample."))
        add, remove, status = self._sample_buttons(
            "Select Sample Folders",
            "Remove the selected samples: their data, detection results and calibration rows")
        row = QHBoxLayout()
        row.addWidget(add)
        row.addWidget(status)
        row.addStretch()
        row.addWidget(remove)
        layout.addLayout(row)
        table = QTableWidget(0, 3)
        table.setHorizontalHeaderLabels(["Sample Name", "Folder Path", "Status"])
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setStretchLastSection(True)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._use_sample_view(table, 130, 200)
        layout.addWidget(table)

    def _list_samples(self):
        self.sample_view.setRowCount(len(self.samples))
        for row, run in enumerate(self.samples.values()):
            status = fixed_item(f"Error: {run.error}" if run.error else f"Loaded ({SOURCES[run.kind]})")
            status.setBackground(QColor(theme.palette.tier_critical if run.error else theme.palette.tier_low))
            place = run.path if run.kind == "nu" else Path(run.path).name
            for column, item in enumerate((fixed_item(run.name), fixed_item(f"{ICONS[run.kind]} {place}"),
                                           status)):
                self.sample_view.setItem(row, column, item)

    def _build_results(self):
        self.results_section, layout = self._add_section("4 ·  Results & Calibration")
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self._detected_particles(220, "Export Results to CSV"))
        splitter.addWidget(self._calibration())
        splitter.setSizes([500, 500])
        layout.addWidget(splitter)

    def _calibration(self):
        """The panel with what is known about the standards, and the rates."""
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(panel_header("Transport Rate Calibration"))
        layout.addWidget(hint_label("Type the diameter and the concentration of your particle standards. "
                                    "The table starts with an example."))
        self.calibration_data_table = QTableWidget(0, 7)
        show_amounts(self.calibration_data_table, (
            "Sample Name", "Particles", "Diameter (nm)", "Conc. (ng/L)", "Acq. Time (s)",
            "Density (g/cm³)", "Use"), {2: "diameter", 3: "standard"})
        self._show_whole_titles(self.calibration_data_table)
        layout.addWidget(self.calibration_data_table)
        layout.addLayout(row_of(
            action_button("Calculate Transport Rates", self.calculate_transport_rates, main=True, height=36,
                          icon=icons.CALCULATE),
            action_button("Auto-fill from Detection", self.fill_calibration_table, height=36)))
        self.calibration_results_table = QTableWidget(0, 6)
        show_amounts(self.calibration_results_table, (
            "Sample Name", "Transport Rate (µL/s)", "Particles/mL", "Particle Mass (fg)",
            "Particle Volume (nm³)", "Status"), {2: "counts", 3: "mass", 4: "volume"})
        self._show_whole_titles(self.calibration_results_table)
        layout.addWidget(self.calibration_results_table)
        self.tiles = ResultTiles()
        layout.addWidget(self.tiles)
        layout.addStretch()
        return panel

    @staticmethod
    def _show_whole_titles(table):
        """Give a table columns as wide as their titles, and the room that is left to the names."""
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        table.horizontalHeader().setMinimumSectionSize(46)
        table.setAlternatingRowColors(True)
        TightTable(table)

    def _new_isotope(self, before):
        self.calibration_data_table.setRowCount(0)

    def _clear_results(self):
        self._rates = ()
        self.calibration_results_table.setRowCount(0)
        self.tiles.show_results([])

    def _typed(self):
        """What is in the rows of the samples.

        Returns:
            dict[str, tuple[list[str], bool]]: The texts of a row, and whether
            the sample is used, by the path of the sample.
        """
        table = self.calibration_data_table
        return {table.item(row, 0).data(Qt.ItemDataRole.UserRole): (texts[:6], table.cellWidget(row, 6).isChecked())
                for row, texts in enumerate(texts_of(table))}

    def fill_calibration_table(self):
        """Give each sample a row with its particles and the time they are from.

        What is left out on the plot is in neither of them. What the user typed
        stays.
        """
        table, typed = self.calibration_data_table, self._typed()
        samples = self._ready()
        density = f"{self.selected_element.get('density', 0):.4f}" if self.selected_element else ""
        table.setRowCount(len(samples))
        for row, run in enumerate(samples):
            texts, used = typed.get(run.path, (None, True))
            tip = f"{run.duration:.2f} s measured, {run.left_out:.2f} s left out on the plot" if run.left_out else ""
            for column, text in ((0, run.name), (1, str(len(run.particles))),
                                 (4, f"{run.duration - run.left_out:.2f}")):
                item = fixed_item(text, run.path)
                item.setToolTip("" if column == 0 else tip)
                table.setItem(row, column, item)
            for column, text in {**self.TYPED, 5: density}.items():
                table.setItem(row, column, QTableWidgetItem(texts[column] if texts else text))
            use = QCheckBox()
            use.setChecked(used)
            table.setCellWidget(row, 6, use)

    def calculate_transport_rates(self):
        """Calculate the transport rate of each sample that is used, and their average."""
        if not self.selected_element:
            QMessageBox.warning(self, "Calculation Error", "Please select an element first.")
            return
        self.calibration_results_table.setRowCount(0)
        self._rates = []
        for texts, used in self._typed().values():
            if not used:
                continue
            try:
                particles, (diameter, concentration, seconds, density) = int(texts[1]), map(float, texts[2:])
                found = number_method_transport_rate(particles, diameter, concentration, seconds, density)
            except (ValueError, ZeroDivisionError) as error:
                _itk_log.warning("No transport rate for %s: %s", texts[0], error)
                cells = [*["Error"] * 4, f"Error: {error}"]
            else:
                cells = [f"{found['transport_rate_ul_s']:.6f}", f"{found['particles_per_ml']:.2f}",
                         f"{found['particle_mass_fg']:.3f}", f"{found['particle_volume_nm3']:.3f}",
                         found["status"]]
                if found["status"] == "Success":
                    self._rates.append(found["transport_rate_ul_s"])
            add_row(self.calibration_results_table, [texts[0], *cells])
        self.refresh_efficiency()
        if self._rates:
            self.calibration_completed.emit("Particle Method", np.mean(self._rates))
        else:
            self.tiles.show_results([NO_RATE])

    def refresh_efficiency(self):
        """Show the average rate, also after the sample flow rate changed."""
        if not self._rates:
            return
        mean, spread, count = np.mean(self._rates), np.std(self._rates), len(self._rates)
        beside = f"  ± {number_text(spread, 2)}" if count > 1 else ""
        results = [("Transport rate", number_text(mean), f"µL/s{beside}")]
        efficiency = self._efficiency(mean)
        if efficiency is not None:
            results.append(("Efficiency", f"{efficiency:.1f}", "%"))
        if count > 1:
            results.append(("Spread", f"{100 * spread / mean if mean > 0 else 0:.1f}", "% (RSD)"))
            results.append(("Range", f"{number_text(min(self._rates))} – {number_text(max(self._rates))}", "µL/s"))
        results.append(("Samples used", str(count), ""))
        self.tiles.show_results(results)

    def _summary(self):
        """str: The same for version 1.15, which shows it when it opens the project."""
        if not self._rates:
            return ""
        mean, spread = np.mean(self._rates), np.std(self._rates)
        efficiency = self._efficiency(mean)
        lines = [("Samples Used", "", f"{len(self._rates)}"),
                 ("Average Transport Rate", " color: blue;", f"{mean:.6f} ± {spread:.6f} µL/s"),
                 ("Relative Standard Deviation", "", f"{100 * spread / mean if mean > 0 else 0:.2f}%"),
                 ("Range", "", f"{min(self._rates):.6f} - {max(self._rates):.6f} µL/s")]
        if efficiency is not None:
            lines.append(("Transport Efficiency", "", f"{efficiency:.2f} %"))
        rows = "".join(f'<tr><td style="padding: 5px; font-weight: bold;">{title}:</td>'
                       f'<td style="padding: 5px;{look}">{text}</td></tr>' for title, look, text in lines)
        return ('<div style="text-align: center;"><h3>Transport Rate Calibration Summary</h3>'
                f'<table style="margin: auto; border-collapse: collapse;">{rows}</table></div>')

    def _more_state(self):
        return {
            "folder_paths": list(self.samples),
            "selected_isotopes": {self.isotope.element: [self.isotope.mass]} if self.isotope else {},
            "calibration_rows": [{"cells": texts, "use": used} for texts, used in self._typed().values()],
            "result_rows": texts_of(self.calibration_results_table),
            "summary_html": self._summary(),
        }

    def _restore_results(self, state, names):
        """Put back what was typed for each sample, and the rates."""
        table = self.calibration_data_table
        rows = {table.item(row, 0).data(Qt.ItemDataRole.UserRole): row for row in range(table.rowCount())}
        for path, saved in rows_by_path(state.get("calibration_rows"), names, lambda row: row["cells"][0]):
            if path in rows:
                for column in (*self.TYPED, 5):
                    if saved["cells"][column]:
                        table.setItem(rows[path], column, QTableWidgetItem(saved["cells"][column]))
                table.cellWidget(rows[path], 6).setChecked(bool(saved.get("use", True)))
        rates = state.get("result_rows") or ()
        for texts in rates:
            add_row(self.calibration_results_table, texts)
        self._rates = [float(texts[1]) for texts in rates if texts[-1] == "Success"]
        self.refresh_efficiency()
