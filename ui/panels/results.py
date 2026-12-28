"""The panel with the results of the open sample, in two tables.

One has the peaks of the open isotope, the other one the particles with the
counts of all isotopes. The table that is not shown is empty. What the user
chooses in them is shown on the signal plot.
"""
from __future__ import annotations

import weakref

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app import detection
from core.model import ParticleTable
from tools.theme import (
    results_container_qss,
    results_table_qss,
    results_tabs_qss,
    results_title_qss,
    theme,
)
from ui.widgets.foldable import FoldTitle, fit_when_folded
from utils.unit import units
from widget.results_table_view import ResultsTableView

PEAK_HEADERS = ["Peak Start (s)", "Peak End (s)", "Total Counts", "Peak Height (counts)",
                "Height/Threshold"]
PEAK_FORMATS = [(None, ".4f"), (None, ".4f"), ("counts", ".0f"), ("counts", ".0f"), (None, ".2f")]
PARTICLE_HEADERS = ["Particle #", "Start Time (s)", "End Time (s)"]
PARTICLE_FORMATS = [(None, "d"), (None, ".6f"), (None, ".6f")]


class ResultsPanel(QWidget):
    """The peaks of the open isotope and the particles of the open sample.

    Attributes:
        gets_room (bool): It uses the room of hidden panels, see :class:`ui.page.Page`.
    """

    gets_room = True

    def __init__(self, window):
        """Build the panel, still without results.

        Args:
            window (MainWindow): Window that the panel is part of; held weakly.
        """
        super().__init__()
        self._window = weakref.ref(window)
        self._filled_with = {}
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        layout = QVBoxLayout(self)
        layout.setSpacing(8)
        layout.addWidget(self._build_tabs())
        self.peaks_table = self._build_table(self._peak_chosen)
        self.peaks_table.set_table(PEAK_HEADERS, [])
        self.peaks_table.resizeColumnsToContents()
        self.particles_table = self._build_table(self._particle_chosen)
        layout.addWidget(self.peaks_table)
        layout.addWidget(self.particles_table)
        self._show_table()

    def _build_tabs(self):
        self._bar = QWidget()
        self._bar.setObjectName("resultsTabBar")
        row = QHBoxLayout(self._bar)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        self._title = FoldTitle("Results", "results")
        self._title.toggled.connect(lambda _folded: self._show_table())
        row.addWidget(self._title)
        row.addSpacing(14)

        self.peaks_tab = QPushButton("Single Element")
        self.peaks_tab.setToolTip("Detected peaks of the selected element in the selected sample")
        self.particles_tab = QPushButton("Multi-Element Particles")
        self.particles_tab.setToolTip(
            "Particles containing several elements in the selected sample")
        group = QButtonGroup(self)
        for tab in (self.peaks_tab, self.particles_tab):
            tab.setObjectName("resultsTab")
            tab.setCheckable(True)
            tab.setCursor(Qt.CursorShape.PointingHandCursor)
            group.addButton(tab)
            row.addWidget(tab)
        self.peaks_tab.setChecked(True)
        self.peaks_tab.toggled.connect(self._tab_changed)
        row.addStretch()

        self.info = QLabel()
        self.info.setObjectName("resultsInfo")
        row.addWidget(self.info)
        return self._bar

    @staticmethod
    def _build_table(chosen):
        """A table that calls *chosen* when the user selects a row, or clicks on it again."""
        table = ResultsTableView()
        table.setMinimumHeight(200)
        table.setAlternatingRowColors(True)
        table.selectionModel().selectionChanged.connect(chosen)
        table.clickedAgain.connect(chosen)
        return table

    def apply_theme(self):
        """Use the colours of the current theme."""
        p = theme.palette
        self.setStyleSheet(results_container_qss(p))
        for widget in (self._bar, self.peaks_tab, self.particles_tab, self.info):
            widget.setStyleSheet(results_tabs_qss(p))
        self._title.setStyleSheet(results_title_qss(p))
        for table in (self.peaks_table, self.particles_table):
            table.setStyleSheet(results_table_qss(p))

    def _peak_chosen(self):
        """Show the chosen peak on the plot."""
        row = self.peaks_table.selected_row()
        if row is not None:
            self._window().plot_widget.show_peak(
                *(self.peaks_table.cell_value(row, column) for column in (0, 1)))

    def _particle_chosen(self):
        """Show the chosen particle on the plot."""
        table = self.particles_table
        row = table.selected_row()
        if row is None:
            return
        counts = {table.header_text(column): table.cell_value(row, column)
                  for column in range(len(PARTICLE_HEADERS), table.columnCount())}
        self._window().plot_widget.show_particle(
            table.cell_value(row, 1), table.cell_value(row, 2), counts)

    def _show_table(self):
        """Show the table of the chosen tab, or none while the panel is folded."""
        folded, peaks = self._title.folded, self.peaks_tab.isChecked()
        for tab in (self.peaks_tab, self.particles_tab):
            tab.setHidden(folded)
        self.peaks_table.setHidden(folded or not peaks)
        self.particles_table.setHidden(folded or peaks)
        around = 4 if folded else 10
        self.layout().setContentsMargins(15, around, 15, around)
        fit_when_folded(self, folded)

    @property
    def folded(self):
        """bool: Whether only the title is left."""
        return self._title.folded

    @property
    def open_room(self):
        """int: The least height when it is open, in pixels."""
        return self._bar.minimumSizeHint().height() + self.peaks_table.minimumHeight() + 28

    def _tab_changed(self, peaks):
        """Show the other table.

        Args:
            peaks (bool): The one with the peaks of the open isotope.
        """
        self._show_table()
        if peaks:
            self._window().plot_widget.leave_particle()
            self.show_peaks()
        else:
            self.show_particles()

    def _fill(self, table, headers, rows, formats):
        """Fill a table; a row stays chosen only when it has the same rows already.

        Args:
            table (ResultsTableView): The table.
            headers (list[str]): Its column titles.
            rows (list[list]): Its rows.
            formats (list[tuple[str | None, str]]): Kind of number and usual
                format of each column, see :meth:`utils.unit.ExportUnits.form`.
        """
        formats = [units.form(*form) for form in formats]
        if table.rowCount() and self._filled_with.get(table) == (headers, rows, formats):
            return
        self._filled_with[table] = headers, rows, formats
        table.clearSelection()
        table.set_table(headers, rows, formats)
        table.resizeColumnsToContents()

    def show_peaks(self):
        """Show the peaks of the open isotope, after they or the isotope changed."""
        self._show_counts()
        if not self.peaks_tab.isChecked():
            self.peaks_table.clear_rows()
            return
        window = self._window()
        time = window.time_array
        rows = [[float(time[peak["left_idx"]]), float(time[peak["right_idx"]]),
                 float(peak["total_counts"]), float(peak["max_height"]),
                 float(peak.get("SNR", peak["max_height"] / peak.get("threshold", 1)))]
                for peak in self._open_peaks() or () if peak]
        self._fill(self.peaks_table, PEAK_HEADERS, rows, PEAK_FORMATS)

    def show_particles(self):
        """Show the particles of the open sample, after they or the sample changed."""
        self._show_counts()
        if not self.particles_tab.isChecked():
            self.particles_table.clear_rows()
            return
        window = self._window()
        names = [isotope.name for isotope in detection.included(window, window.current_sample)]
        particles = ParticleTable.of(window.multi_element_particles)
        values = np.column_stack([particles.scalar("start_time"), particles.scalar("end_time"),
                                  particles.matrix("elements", names)])
        rows = [[number, *row] for number, row in enumerate(values.tolist(), 1)]
        self._fill(self.particles_table, PARTICLE_HEADERS + names, rows,
                   PARTICLE_FORMATS + [("counts", ".0f")] * len(names))

    def _open_peaks(self):
        """The peaks of the open isotope in the open sample, None when not detected yet."""
        window = self._window()
        return window.detected_peaks.get(window.open_isotope.name) if window.open_isotope else None

    def _show_counts(self):
        """Show how many results each tab has, and of which isotope and sample."""
        window = self._window()
        peaks, particles = self._open_peaks(), len(window.multi_element_particles)
        self.peaks_tab.setText(
            "Single Element" if peaks is None else f"Single Element  ·  {len(peaks)}")
        self.particles_tab.setText("Multi-Element Particles" + (f"  ·  {particles}" if particles else ""))
        shown = []
        if window.current_sample:
            shown = [window.open_isotope.name] if window.open_isotope else []
            shown.append(f"sample {window.current_sample}")
        self.info.setText("  ·  ".join(shown))
