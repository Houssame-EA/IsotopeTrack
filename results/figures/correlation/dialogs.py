"""The windows that open from the Correlation figure: the best pairs, and how alike the samples are."""

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from results.figures.base.boxes import note

QUANTILES = 200
"""At how many places the distributions of two samples are compared."""

LEAST_VALUES = 5
"""Fewest values of a sample that can be compared."""


def _color_of(r):
    """The colour behind a correlation: green when both go up together, red when one goes down."""
    if not np.isfinite(r) or abs(r) <= 0.4:
        return "#F3F4F6"
    if r > 0:
        return "#A7F3D0" if r > 0.7 else "#D1FAE5"
    return "#FECACA" if r < -0.7 else "#FEE2E2"


def _cell(text, r=None, middle=True):
    """A cell of a table, in the colour of a correlation when there is one."""
    cell = QTableWidgetItem(str(text))
    if middle:
        cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
    if r is not None:
        cell.setBackground(QColor(_color_of(r)))
        cell.setForeground(QColor("#111827"))
    return cell


def _table(columns, rows, count):
    """A table that cannot be changed.

    Args:
        columns (list[str]): The names of the columns.
        rows (list[str] | None): The names of the rows, or None for none.
        count (int): The number of rows.
    """
    table = QTableWidget(count, len(columns))
    table.setHorizontalHeaderLabels(columns)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    if rows is None:
        table.verticalHeader().setVisible(False)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    else:
        table.setVerticalHeaderLabels(rows)
    table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    return table


def _add_close(window):
    """Add the button that closes a window."""
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    buttons.rejected.connect(window.reject)
    window.layout().addWidget(buttons)


class TopPairsDialog(QDialog):
    """The pairs of isotopes that go together best.

    Args:
        pairs (list[tuple]): See :func:`~results.figures.correlation.data.top_pairs`.
        parent (QWidget | None): The window of the figure.
    """

    chosen = Signal(str, str)
    """The two isotopes that the user wants to see."""

    def __init__(self, pairs, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Automated Correlation Detection")
        self.setMinimumSize(520, 400)
        self._pairs = pairs
        layout = QVBoxLayout(self)
        layout.addWidget(note("Top element-pair correlations (by |r|). Double-click to plot."))
        self.table = _table(["X Element", "Y Element", "r", "N points"], None, len(pairs))
        for row, (first, second, r, count) in enumerate(pairs):
            for column, text in enumerate((first, second, f"{r:.4f}", count)):
                self.table.setItem(row, column, _cell(text, r, middle=column > 1))
        self.table.doubleClicked.connect(self._choose)
        layout.addWidget(self.table)
        _add_close(self)

    def _choose(self, place):
        """Show the pair of a row."""
        self.chosen.emit(*self._pairs[place.row()][:2])
        self.accept()


class SampleComparison(QDialog):
    """How two isotopes go together in each sample, and how alike the samples are.

    Args:
        amounts (dict): Name of a sample → isotope → its amount in each particle.
        pair (tuple[str, str]): The isotopes of the x and the y axis.
        names (dict): Name of a sample → what it is called in the figure.
        parent (QWidget | None): The window of the figure.
    """

    def __init__(self, amounts, pair, names, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Sample Correlations")
        self.setMinimumSize(540, 460)
        self._amounts, self._pair, self._names = amounts, pair, names
        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        tabs.addTab(self._each_sample(), "Per-sample r")
        if len(amounts) > 1:
            tabs.addTab(self._between_samples(), "Cross-sample matrix")
        layout.addWidget(tabs)
        _add_close(self)

    def _each_sample(self):
        """The page with r of the two isotopes within each sample."""
        page = QWidget()
        layout = QVBoxLayout(page)
        first, second = self._pair
        layout.addWidget(note(f"Pearson r of {first} and {second} in the particles of each sample that hold both, "
                               "without the saturated ones."))
        table = _table(["Sample", "N", f"r  ({first} vs {second})"], None, len(self._amounts))
        for row, (sample, amounts) in enumerate(self._amounts.items()):
            both = (amounts[first] > 0) & (amounts[second] > 0)
            x, y = amounts[first][both], amounts[second][both]
            r = float(np.corrcoef(x, y)[0, 1]) if len(x) > 1 and np.ptp(x) > 0 and np.ptp(y) > 0 else np.nan
            for column, text in enumerate((self._names[sample], len(x), f"{r:.4f}" if np.isfinite(r) else "—")):
                table.setItem(row, column, _cell(text, r, middle=column > 0))
        layout.addWidget(table)
        return page

    def _between_samples(self):
        """The page with a table of all pairs of samples."""
        page = QWidget()
        layout = QVBoxLayout(page)
        row = QHBoxLayout()
        self.isotope = QComboBox()
        self.isotope.addItems(list(dict.fromkeys(self._pair)))
        row.addWidget(QLabel("Element:"))
        row.addWidget(self.isotope)
        row.addStretch()
        layout.addLayout(row)
        layout.addWidget(note("Pearson r between the distributions of the isotope in two samples: the higher it is, "
                               "the more alike the samples are."))
        self._matrix = QVBoxLayout()
        layout.addLayout(self._matrix)
        self.isotope.currentTextChanged.connect(self._fill_matrix)
        self._fill_matrix(self.isotope.currentText())
        return page

    def _fill_matrix(self, isotope):
        """Compare the samples by another isotope."""
        while self._matrix.count():
            self._matrix.takeAt(0).widget().deleteLater()
        places = np.linspace(0, 1, QUANTILES)
        values = {sample: amounts[isotope][amounts[isotope] > 0] for sample, amounts in self._amounts.items()}
        curves = {sample: np.quantile(mine, places) for sample, mine in values.items() if len(mine) >= LEAST_VALUES}
        if not curves:
            self._matrix.addWidget(QLabel("No valid data for this element."))
            return
        names = [self._names[sample] for sample in curves]
        table = _table(names, names, len(names))
        for row, first in enumerate(curves.values()):
            for column, second in enumerate(curves.values()):
                same = row == column or np.ptp(first) == 0 or np.ptp(second) == 0
                r = 1.0 if row == column else np.nan if same else float(np.corrcoef(first, second)[0, 1])
                table.setItem(row, column, _cell(f"{r:.3f}", np.nan if row == column else r))
        self._matrix.addWidget(table)
