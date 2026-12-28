"""The table of the Sensitivity window: the concentration of each isotope in each standard."""
from __future__ import annotations

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QHeaderView,
    QMenu,
    QTableWidget,
    QTableWidgetItem,
)

from ui.widgets.amounts import (
    AmountDelegate,
    UnitFollower,
    shown_text,
    typed_text,
    unit_title,
)
from calibration_methods.te_common import (
    fixed_item,
    remove_menu_icon,
    remove_menu_label,
    texts_of,
)
from core.calibration.concentrations import (
    concentration_in,
    elements_in_sample_name,
    in_ppb,
    standards_in_sample_name,
)
from core.model import Isotope, element_data
from utils.unit import units
from widget.frozen_column import FrozenColumns
from widget.periodic_table_widget import named_element_lists

LEFT_OUT = "-1"
"""The concentration of a standard that an isotope is not calibrated with."""

NOT_MEASURED = "–"
"""What stands in the place of a concentration when the run has no signal of the isotope."""

COMMON = (0.1, 0.5, 1, 2, 5, 10, 20, 50, 100)
"""Concentrations in the menu, in the unit of the Settings."""

KEY = Qt.ItemDataRole.UserRole
"""Where a row has the path of its standard, and a column the name of its isotope."""


class ConcentrationTable(QTableWidget):
    """The concentrations of the standards in ppb, with a row for each and a column for each isotope.

    A row of a session file has no run until its folder is loaded again.
    """

    changed = Signal()
    """The user changed concentrations."""

    chosen = Signal(str, str)
    """The user clicked on a concentration: path of the standard and name of the isotope."""

    remove_asked = Signal()
    """The user wants to remove the standards that have a selected cell."""

    def __init__(self, standards, parent=None):
        """Build the table, still without rows.

        Args:
            standards (dict[str, core.calibration.standards.Standard]): The
                standards by path. The window adds and removes them.
            parent (QWidget | None): Parent widget.
        """
        super().__init__(0, 1, parent)
        self._standards = standards
        self.setHorizontalHeaderLabels(["Sample"])
        self.setAlternatingRowColors(True)
        header = self.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(False)
        header.setMinimumSectionSize(80)
        header.setDefaultSectionSize(80)
        self.setColumnWidth(0, 200)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.setItemDelegate(AmountDelegate(lambda column: "concentration" if column else None, self))
        UnitFollower(self, self._title_columns)
        self.customContextMenuRequested.connect(self._show_menu)
        self.itemChanged.connect(lambda _item: self.changed.emit())
        self.cellClicked.connect(self._choose)
        self._names = FrozenColumns(self, 1)

    def path_of(self, row):
        """The standard in a row.

        Args:
            row (int): The row.

        Returns:
            str | None: Path of the standard, None for a row without its run.
        """
        item = self.item(row, 0)
        return item.data(KEY) if item else None

    def isotope_of(self, column):
        """The isotope of a column.

        Args:
            column (int): The column, from 1 on.

        Returns:
            Isotope: The isotope.
        """
        return Isotope.named(self.horizontalHeaderItem(column).data(KEY))

    def set_isotopes(self, isotopes):
        """Have a column for each isotope.

        The concentrations of the isotopes that stay are kept, those of new
        ones come from the names of the standards.

        Args:
            isotopes (Iterable[Isotope]): The isotopes, in the order of their
                columns.
        """
        typed = {self.isotope_of(column).name: [row[column] for row in texts_of(self)]
                 for column in range(1, self.columnCount())}
        with QSignalBlocker(self):
            self.setColumnCount(1)
            self._add_columns(isotope.name for isotope in isotopes)
            told = [self._told(row) for row in range(self.rowCount())]
            for column in range(1, self.columnCount()):
                isotope = self.isotope_of(column)
                texts = typed.get(isotope.name) or [self._from_name(found, isotope) for found in told]
                for row, text in enumerate(texts):
                    self._write(row, column, text)

    def _add_columns(self, names):
        for name in names:
            column = self.columnCount()
            self.insertColumn(column)
            header = QTableWidgetItem(unit_title(f"{name} [ppb]"))
            header.setData(KEY, name)
            self.setHorizontalHeaderItem(column, header)
            self.setColumnWidth(column, self.horizontalHeader().sectionSizeHint(column) + 14)

    def _title_columns(self):
        """Write the unit of the concentrations in the titles, after the user chose another one."""
        for column in range(1, self.columnCount()):
            self.horizontalHeaderItem(column).setText(unit_title(f"{self.isotope_of(column).name} [ppb]"))
        self.viewport().update()

    def add(self, standards):
        """Give new standards a row.

        A row of a session file with the name of a standard is its row from now
        on. In a new row every isotope is left out until a concentration is
        typed or filled in.

        Args:
            standards (Iterable[Standard]): The new standards.
        """
        with QSignalBlocker(self):
            for standard in standards:
                row = next((row for row in range(self.rowCount())
                            if self.path_of(row) is None and self._name(row) == standard.name), self.rowCount())
                texts = [LEFT_OUT] * (self.columnCount() - 1)
                if row == self.rowCount():
                    self.insertRow(row)
                else:
                    texts = texts_of(self)[row][1:]
                self.setItem(row, 0, fixed_item(standard.name, standard.path))
                for column, text in enumerate(texts, 1):
                    self._write(row, column, text)

    def _name(self, row):
        item = self.item(row, 0)
        return item.text() if item else ""

    def _write(self, row, column, text):
        """Write a concentration, or that the run has no signal of the isotope."""
        standard, isotope = self._standards.get(self.path_of(row)), self.isotope_of(column)
        if standard is not None and standard.signal_of(isotope) is None:
            item = fixed_item(NOT_MEASURED)
            item.setToolTip(f"{isotope.name} was not measured in this run.")
        else:
            item = QTableWidgetItem(LEFT_OUT if text == NOT_MEASURED else text)
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setItem(row, column, item)

    def _can_change(self, row, column):
        item = self.item(row, column)
        return column > 0 and (item is None or item.text() != NOT_MEASURED)

    def _told(self, row):
        """What the name of a standard tells.

        Returns:
            tuple[str, set[str] | None] | None: The concentration, and the
            chosen elements that it is for, None for all of them. None when the
            name tells no concentration.
        """
        name = self._name(row)
        found = concentration_in(name)
        if found is None:
            return None
        value, unit = found
        if not value:
            return "0", None
        lists = named_element_lists()
        named = elements_in_sample_name(name, element_data(), lists) & {
            self.isotope_of(column).element for column in range(1, self.columnCount())}
        text = str(float(f"{in_ppb(value, unit or 'ppb'):.12g}"))
        return text, named if named or standards_in_sample_name(name, lists)[0] else None

    @staticmethod
    def _from_name(told, isotope):
        """The concentration of an isotope from what :meth:`_told` found."""
        if told is None or (told[1] is not None and isotope.element not in told[1]):
            return LEFT_OUT
        return told[0]

    def fill_from_names(self):
        """Take the concentrations from the names of the standards, where none was typed.

        The name can be that of a blank, or have a concentration. It can also
        name elements, as ``Fe_Ce_10ppb``, ``140Ce 5 ppb``, a preset standard
        such as ``71A_2ppb``, or a list that was loaded in the periodic table
        under its file name (``68B-A.txt`` for ``68B-A_1ppb``). Then only these
        elements get the concentration, and the others are left out.

        Returns:
            tuple[int, int]: How many concentrations were filled in, and how
            many standards name their elements.
        """
        filled = named = 0
        with QSignalBlocker(self):
            for row in range(self.rowCount()):
                told = self._told(row)
                if told is None:
                    continue
                named += told[1] is not None
                for column in range(1, self.columnCount()):
                    item = self.item(row, column)
                    if item is not None and item.text() not in (LEFT_OUT, ""):
                        continue
                    text = self._from_name(told, self.isotope_of(column))
                    self._write(row, column, text)
                    filled += text != LEFT_OUT
        if filled:
            self.changed.emit()
        return filled, named

    def concentrations(self):
        """The standards that each isotope is calibrated with.

        Returns:
            dict[str, dict[str, float]]: For the name of each isotope, the
            concentration in ppb by the path of the standard, in the order of
            the rows.
        """
        found = {self.isotope_of(column).name: {} for column in range(1, self.columnCount())}
        for row, (_, *texts) in enumerate(texts_of(self)):
            path = self.path_of(row)
            if path not in self._standards:
                continue
            for isotope, text in zip(found.values(), texts):
                try:
                    concentration = float(text)
                except ValueError:
                    continue
                if concentration != float(LEFT_OUT):
                    isotope[path] = concentration
        return found

    def selected_rows(self):
        """The rows that have a selected cell.

        Returns:
            list[int]: From the first to the last.
        """
        return sorted({index.row() for index in self.selectedIndexes()})

    def set_selected(self, value):
        """Write a concentration in the selected cells.

        Args:
            value (float | str): The concentration in ppb.
        """
        cells = [(index.row(), index.column()) for index in self.selectedIndexes()
                 if self._can_change(index.row(), index.column())]
        with QSignalBlocker(self):
            for row, column in cells:
                self._write(row, column, str(value))
        if cells:
            self.changed.emit()

    def copy(self):
        """Copy the selected cells, as a spreadsheet takes them."""
        texts = [[name, *(shown_text(text, "concentration") for text in row)] for name, *row in texts_of(self)]
        rows = ("\t".join(texts[row][chosen.leftColumn():chosen.rightColumn() + 1])
                for chosen in self.selectedRanges() for row in range(chosen.topRow(), chosen.bottomRow() + 1))
        QApplication.clipboard().setText("\n".join(rows))

    def paste(self):
        """Paste concentrations, beginning at the current cell. What is no number is left out."""
        pasted = False
        with QSignalBlocker(self):
            for row, line in enumerate(QApplication.clipboard().text().splitlines(), self.currentRow()):
                for column, text in enumerate(line.split("\t"), self.currentColumn()):
                    if 0 <= row < self.rowCount() and column < self.columnCount() and self._can_change(row, column):
                        try:
                            self._write(row, column, typed_text(str(float(text)), "concentration"))
                        except ValueError:
                            continue
                        pasted = True
        if pasted:
            self.changed.emit()

    def keyPressEvent(self, event):
        """Copy and paste, and what a table does with the other keys.

        Args:
            event (QKeyEvent): The key.
        """
        if event.matches(QKeySequence.StandardKey.Copy):
            self.copy()
        elif event.matches(QKeySequence.StandardKey.Paste):
            self.paste()
        else:
            super().keyPressEvent(event)

    def _choose(self, row, column):
        path = self.path_of(row)
        if column > 0 and path:
            self.chosen.emit(path, self.isotope_of(column).name)

    def _show_menu(self, position):
        """Offer common concentrations, and to remove the selected standards.

        Args:
            position (QPoint): Where the user clicked.
        """
        menu = QMenu(self)
        for text, keys, slot in (("Copy", QKeySequence.StandardKey.Copy, self.copy),
                                 ("Paste", QKeySequence.StandardKey.Paste, self.paste)):
            menu.addAction(text, slot).setShortcut(QKeySequence(keys))
        menu.addSeparator()
        menu.addAction("Set to -1 (Exclude from Calibration)", lambda: self.set_selected(LEFT_OUT))
        menu.addAction("Set to 0 (Blank)", lambda: self.set_selected(0))
        menu.addSeparator()
        common = menu.addMenu("Set Concentration")
        for value in COMMON:
            common.addAction(f"{value} {units.unit('concentration')}", lambda _checked=False, value=value:
                             self.set_selected(typed_text(str(value), "concentration")))
        rows = self.selected_rows()
        if rows:
            menu.addSeparator()
            menu.addAction(remove_menu_icon(), remove_menu_label(len(rows)), self.remove_asked.emit)
        menu.exec(self.viewport().mapToGlobal(position))
        menu.deleteLater()

    def content(self, rows=None):
        """The texts of the table, for a session file or a project.

        Args:
            rows (Iterable[int] | None): The rows to keep, None for all.

        Returns:
            dict: The texts as ``table_data``, with the titles of the columns
            first, and the isotope of each column as ``header_internal_data``.
        """
        titles = [self.horizontalHeaderItem(0).text(),
                  *(f"{self.isotope_of(column).name} [ppb]" for column in range(1, self.columnCount()))]
        texts = texts_of(self)
        return {"table_data": [titles, *(texts if rows is None else [texts[row] for row in rows])],
                "header_internal_data": {str(column): self.isotope_of(column).name
                                         for column in range(1, self.columnCount())}}

    def restore(self, content, paths=()):
        """Fill the table with what :meth:`content` gave.

        Args:
            content (dict | None): The texts and the isotopes.
            paths (Sequence[str]): Path of the standard of each row; a session
                file has none.
        """
        (_, *rows), names = (content or {}).get("table_data") or [[]], (content or {}).get("header_internal_data") or {}
        columns = sorted(int(column) for column in names)
        with QSignalBlocker(self):
            self.setRowCount(0)
            self.setColumnCount(1)
            self._add_columns(names[str(column)] for column in columns)
            for row, texts in enumerate(rows):
                self.insertRow(row)
                self.setItem(row, 0, fixed_item(str(texts[0]), paths[row] if row < len(paths) else None))
                for place, column in enumerate(columns, 1):
                    self._write(row, place, str(texts[column]))
