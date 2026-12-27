"""The window with every single-ion distribution that was loaded so far."""
from __future__ import annotations

import csv
import logging

import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QMessageBox,
    QTableWidget,
    QTableWidgetItem,
)

from ui.dialogs.sia.plots import SiaPlot, draw_history
from widget.page_window import PageWindow, button, label, set_up_table

_itk_log = logging.getLogger("IsotopeTrack.ui.dialogs.sia.history")

FIELDS = ("date", "date_from_file", "sample_name", "instrument", "sigma", "average_single_ion_area", "mean_signal",
          "num_valid_masses", "source", "recorded_at")
"""What the CSV file has of each session."""

KEY = Qt.ItemDataRole.UserRole


class SiaHistoryWindow(PageWindow):
    """σ and the mean single-ion area of every session along the dates."""

    def __init__(self, history, current=None, parent=None):
        """Show the sessions.

        Args:
            history (SIAHistory): The sessions.
            current (str | None): Key of the SIA that is loaded now.
            parent (QWidget | None): The window that it is shown over.
        """
        super().__init__("SIA History", "Every SIA that you load is added here. The lines are the mean, ±2 SD (dashed) "
                         "and ±3 SD (dotted) of all sessions. Orange is beyond 2 SD, red beyond 3 SD.", parent)
        self._history, self._current = history, current
        self.resize(1000, 780)
        self.setMinimumSize(720, 520)
        self._plots = []
        for _ in range(2):
            plot = SiaPlot()
            plot.usual = {**plot.usual, "size": 12, "legend": False}
            plot.setAxisItems({"bottom": pg.DateAxisItem()})
            plot.getAxis("left").enableAutoSIPrefix(False)
            plot.setLabel("bottom", "")
            plot.setMinimumHeight(150)
            self._plots.append(plot)
            card = self.add_card(stretch=3)
            card.setContentsMargins(8, 8, 8, 6)
            card.addWidget(plot)
        self._plots[1].setXLink(self._plots[0])
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["Date", "Sample", "Instrument", "σ", "Single-ion area", "Masses", "Source"])
        set_up_table(self.table, (136, 180, 100, 70, 110, 66, 200), stretched=6, row_height=28)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setMinimumHeight(120)
        self.table.itemSelectionChanged.connect(self._say_state)
        self._none = label("No session yet. Load an SIA, it is added here.", "pageAbout")
        self._none.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card = self.add_card(stretch=2)
        card.setContentsMargins(6, 4, 6, 6)
        card.addWidget(self.table)
        card.addWidget(self._none)
        self.remove_button = button("Remove", self._remove, tip="Take the chosen sessions out of the history")
        self.export_button = button("Export…", self._export, tip="Save the sessions as a CSV file")
        self.count_label = label("", "cardNote")
        self.add_buttons([self.export_button, self.remove_button, self.count_label],
                         [button("Close", self.accept, "primaryBtn")])
        self._fill()

    def apply_theme(self, *_):
        """Use the colours of the current theme, also for the points."""
        super().apply_theme()
        if getattr(self, "count_label", None) is not None:
            self._draw()

    def _draw(self):
        entries = self._history.sorted_entries()
        for plot, key, title in zip(self._plots, ("sigma", "average_single_ion_area"), ("σ", "Single-ion area")):
            draw_history(plot, entries, key, title, self._current)

    def _fill(self):
        """Show the sessions again."""
        entries = self._history.sorted_entries()
        self.table.setRowCount(len(entries))
        for row, entry in enumerate(reversed(entries)):
            for column, text in enumerate((
                    entry.get("date", "")[:16].replace("T", " "), entry.get("sample_name", ""),
                    entry.get("instrument", ""), f"{entry.get('sigma', float('nan')):.4f}",
                    f"{entry.get('average_single_ion_area', float('nan')):.4g}",
                    str(entry.get("num_valid_masses", "")), entry.get("source", ""))):
                item = QTableWidgetItem(text)
                item.setData(KEY, entry.get("key"))
                item.setToolTip(text)
                self.table.setItem(row, column, item)
        self.table.setVisible(bool(entries))
        self._none.setVisible(not entries)
        for plot in self._plots:
            plot.parentWidget().setVisible(bool(entries))
        dates = [entry.get("date", "")[:10] for entry in entries]
        self.count_label.setText("" if not entries else f"{len(entries)} session{'' if len(entries) == 1 else 's'}, "
                                 + (dates[0] if dates[0] == dates[-1] else f"{dates[0]} to {dates[-1]}"))
        self.export_button.setEnabled(bool(entries))
        self._say_state()
        self._draw()

    def _chosen(self):
        """The keys of the sessions whose rows are chosen."""
        return {self.table.item(index.row(), 0).data(KEY) for index in self.table.selectionModel().selectedRows()}

    def _say_state(self):
        self.remove_button.setEnabled(bool(self._chosen()))

    def _remove(self):
        """Take the chosen sessions out, after asking."""
        keys = self._chosen()
        answer = QMessageBox.question(self, "Remove Sessions", f"Remove {len(keys)} session"
                                      f"{'' if len(keys) == 1 else 's'} from the history?")
        if answer == QMessageBox.StandardButton.Yes:
            for key in keys:
                self._history.remove(key)
            self._fill()

    def _export(self):
        """Save the sessions as a CSV file."""
        path, _ = QFileDialog.getSaveFileName(self, "Export SIA History", "sia_history.csv", "CSV files (*.csv)")
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8") as file:
                writer = csv.writer(file)
                writer.writerow(FIELDS)
                writer.writerows([entry.get(field, "") for field in FIELDS] for entry in self._history.sorted_entries())
        except OSError as error:
            _itk_log.exception("Could not export the SIA history")
            QMessageBox.critical(self, "Export Error", f"The file could not be written:\n{error}")
