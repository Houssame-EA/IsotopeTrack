"""A table that is as high as its rows, so that no empty space stays below them."""
from __future__ import annotations

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QTableView


class TightTable(QObject):
    """Keeps the height of a table at that of its rows.

    Args:
        table (QTableWidget): The table; it owns this.
        least (int): Rows that it has room for at least.
        most (int): Rows that are shown at most; the others are scrolled to.
    """

    def __init__(self, table, least=3, most=10):
        super().__init__(table)
        self._rows = least, most
        model = table.model()
        for signal in (model.rowsInserted, model.rowsRemoved, model.modelReset, model.columnsInserted,
                       table.horizontalScrollBar().rangeChanged, table.verticalHeader().sectionResized):
            signal.connect(self._fit)
        self._fit()

    def _fit(self, *_):
        table = self.parent()
        if not isinstance(table, QTableView):
            return
        rows = table.model().rowCount()
        height = table.rowHeight(0) if rows else table.verticalHeader().defaultSectionSize()
        least, most = self._rows
        bar = table.horizontalScrollBar()
        table.setFixedHeight(
            table.horizontalHeader().sizeHint().height() + min(max(rows, least), most) * height
            + 2 * table.frameWidth() + 2 + (bar.sizeHint().height() if bar.maximum() > 0 else 0))
