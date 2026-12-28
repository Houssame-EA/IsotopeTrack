"""The table of the mass fraction calculator: the fields for a compound and its density."""

from __future__ import annotations

from PySide6.QtCore import QLocale, QRectF, Qt
from PySide6.QtGui import QColor, QDesktopServices, QDoubleValidator, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QLineEdit,
    QStyle,
    QStyledItemDelegate,
    QTableView,
)

from tools.mass_fraction_table_model import MassFractionColumn
from tools.mass_fraction_utils import FormulaEditor
from tools.theme import theme
from widget.page_window import set_up_table

COLUMNS = {
    MassFractionColumn.ELEMENT: 66, MassFractionColumn.FORMULA: 190, MassFractionColumn.MASS_FRACTION: 100,
    MassFractionColumn.MOLECULAR_WEIGHT: 128, MassFractionColumn.COMPOUND_DENSITY: 124,
    MassFractionColumn.ELEMENT_DENSITY: 140, MassFractionColumn.STRUCTURE: 76, MassFractionColumn.REMARK: 180,
}
"""Width of each column, in pixels."""


class _FieldDelegate(QStyledItemDelegate):
    """Draws a cell like a field, so that the user sees that it can be changed."""

    hint = ""

    def paint(self, painter, option, index):
        """Draw the field, brighter under the mouse and red when it cannot be used."""
        p, model = theme.palette, index.model()
        kind = model.remark(model.rows[index.row()])[1]
        wrong = (kind == "error" and index.column() == MassFractionColumn.FORMULA
                 or kind == "missing" and index.column() == MassFractionColumn.COMPOUND_DENSITY)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(option.rect).adjusted(4.5, 3.5, -4.5, -3.5)
        painter.setPen(QPen(QColor(p.danger if kind == "error" and wrong else p.warning if wrong
                                   else p.accent if hovered else p.border), 1))
        painter.setBrush(QColor(p.bg_primary))
        painter.drawRoundedRect(box, 5, 5)
        text = index.data() or ""
        painter.setPen(QColor(p.text_primary if text else p.text_muted))
        painter.setFont(option.font)
        painter.drawText(box.adjusted(8, 0, -6, 0), Qt.AlignmentFlag.AlignVCenter, text or self.hint)
        painter.restore()

    def updateEditorGeometry(self, editor, option, index):
        """Put the editor over the field."""
        editor.setGeometry(option.rect.adjusted(4, 2, -4, -2))


class _FormulaDelegate(_FieldDelegate):
    """Lets the user type a compound, with those of the database below it."""

    hint = "Type a formula"

    def __init__(self, database, parent=None):
        super().__init__(parent)
        self._database = database

    def createEditor(self, parent, option, index):
        """A field that gives the model every compound that is typed or chosen."""
        editor = FormulaEditor(self._database, default_formula=index.model().rows[index.row()].element, parent=parent)
        editor.blockSignals(True)
        editor.set_formula(index.data() or "")
        editor.setText(index.data() or "")
        editor.blockSignals(False)
        model, row = index.model(), index.row()
        editor.compound_changed.connect(lambda compound: model.set_compound(row, compound))
        return editor

    def setEditorData(self, editor, index):
        """The editor has its text already; writing it again would move the cursor."""

    def setModelData(self, editor, model, index):
        """The model follows while the user types."""


class _DensityDelegate(_FieldDelegate):
    """Lets the user type a density."""

    hint = "Type it"

    def createEditor(self, parent, option, index):
        """A field for a number with a point."""
        editor = QLineEdit(parent)
        validator = QDoubleValidator(0.0, 1e6, 6, editor)
        validator.setLocale(QLocale.c())
        editor.setValidator(validator)
        return editor

    def setModelData(self, editor, model, index):
        """Keep the density when it was changed."""
        if editor.text().strip() != (index.data() or ""):
            model.setData(index, editor.text(), Qt.ItemDataRole.EditRole)


class _LinkDelegate(QStyledItemDelegate):
    """Opens the page of a compound in the browser."""

    def paint(self, painter, option, index):
        """Draw a link for a compound that has a page."""
        if index.data():
            painter.save()
            font = option.font
            font.setUnderline(bool(option.state & QStyle.StateFlag.State_MouseOver))
            painter.setFont(font)
            painter.setPen(QColor(theme.palette.accent))
            painter.drawText(option.rect.adjusted(8, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, index.data())
            painter.restore()

    def editorEvent(self, event, model, option, index):
        """Open the page after a click."""
        compound = index.data(Qt.ItemDataRole.UserRole)
        if event.type() == event.Type.MouseButtonRelease and compound and compound.mp_url:
            QDesktopServices.openUrl(compound.mp_url)
            return True
        return False


class MassFractionTableWidget(QTableView):
    """Shows the compounds. A click on a field changes it."""

    def __init__(self, model, database, parent=None):
        """Show a model.

        Args:
            model (MassFractionTableModel): The compounds.
            database (CompoundDatabase): What the user can choose from.
            parent (QWidget | None): Parent widget.
        """
        super().__init__(parent)
        self.setModel(model)
        set_up_table(self, COLUMNS.values(), stretched=MassFractionColumn.REMARK, row_height=32)
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.AllEditTriggers)
        self.setItemDelegateForColumn(MassFractionColumn.FORMULA, _FormulaDelegate(database, self))
        self.setItemDelegateForColumn(MassFractionColumn.COMPOUND_DENSITY, _DensityDelegate(self))
        self.setItemDelegateForColumn(MassFractionColumn.STRUCTURE, _LinkDelegate(self))
