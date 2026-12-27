"""Tables and boxes that show and take amounts in the units of the Settings.

Everything is calculated and saved in ppb, nm and fg. What is in this file
changes only what the user reads and types.
"""
from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import QObject, QRegularExpression, Qt
from PySide6.QtGui import QRegularExpressionValidator, QValidator
from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QLineEdit, QStyledItemDelegate

from utils.unit import CONCENTRATION_UNITS, units

STANDARDS_NG = "ng/L"
"""Unit of the particle standards, as on their bottle. It stays while the Settings have ppb."""

NUMBER = QRegularExpression(r"[-+]?\d*[.,]?\d*(?:[eE][-+]?\d*)?")
"""What can be typed in a cell."""

_POWERS = {"volume": ("diameter", 3), "slope": ("concentration", -1), "mass slope": ("mass", -1)}


def factor_of(kind):
    """What an amount is multiplied with to show it.

    Args:
        kind (str): ``"concentration"``, ``"mass"`` or ``"diameter"``, saved in
            ppb, fg and nm; ``"standard"`` for a concentration in ng/L,
            ``"volume"`` for nm³, ``"slope"`` for something per ppb and ``"mass
            slope"`` for something per fg.

    Returns:
        float: The factor.
    """
    if kind == "standard":
        return 1.0 if units.unit("concentration") == "ppb" else units.current.factor("concentration") / 1e3
    base, power = _POWERS.get(kind, (kind, 1))
    return units.current.factor(base) ** power


def shown(value, kind):
    """An amount in the chosen unit.

    Args:
        value (float | numpy.ndarray): The amount as it is saved.
        kind (str): See :func:`factor_of`.
    """
    return value * factor_of(kind)


def amount(value, kind):
    """An amount with its unit.

    Args:
        value (float): The amount as it is saved.
        kind (str): ``"concentration"``, ``"mass"`` or ``"diameter"``.

    Returns:
        str: Such as ``"10 ppb"``.
    """
    return f"{shown(value, kind):g} {units.unit(kind)}"


def typed(value, kind):
    """An amount that was typed in the chosen unit, as it is saved."""
    return float(f"{value / factor_of(kind):.12g}")


def unit_title(text):
    """A title with the chosen units.

    Args:
        text (str): Such as ``"Slope (cps/ppb)"`` or ``"Diameter (nm)"``.

    Returns:
        str: Such as ``"Slope (cps per ng/L)"`` or ``"Diameter (µm)"``.
    """
    unit = units.unit("concentration")
    if STANDARDS_NG in text:
        return text if unit == "ppb" else text.replace(STANDARDS_NG, unit)
    if "/" in unit:
        text = text.replace("/ppb", " per ppb")
    return units.relabel(text)


def shown_text(text, kind):
    """The text of a cell in the chosen unit. A text that is no amount, such as -1, stays.

    Args:
        text (str): The text as it is saved.
        kind (str): See :func:`factor_of`.
    """
    return _changed(text, factor_of(kind), "{:.10g}".format)


def typed_text(text, kind):
    """The text of a cell that was typed in the chosen unit, as it is saved."""
    return _changed(text, 1 / factor_of(kind), lambda value: str(float(f"{value:.10g}")))


def _changed(text, factor, write):
    if factor == 1:
        return text
    try:
        value = float(text)
    except ValueError:
        return text
    return text if value < 0 else write(value * factor)


class UnitFollower(QObject):
    """Tells a widget when the user chooses other units, for as long as the widget lives."""

    def __init__(self, parent, changed):
        """Follow the units.

        Args:
            parent (QObject): Who follows; it takes this object with it.
            changed (callable): Called after a change, without arguments.
        """
        super().__init__(parent)
        self._changed = changed
        units.unitsChanged.connect(self._tell)

    def _tell(self, _units):
        self._changed()


class AmountDelegate(QStyledItemDelegate):
    """Shows the amounts of a table in the chosen units, and takes what is typed in them.

    The texts of the table itself stay as they are saved.
    """

    def __init__(self, kind_of_column, parent=None):
        """Make the delegate.

        Args:
            kind_of_column (callable): Gives the kind of the amounts in a
                column, see :func:`factor_of`, or None.
            parent (QObject | None): Parent.
        """
        super().__init__(parent)
        self._kind_of_column = kind_of_column

    def initStyleOption(self, option, index):
        """Show the text in the chosen unit."""
        super().initStyleOption(option, index)
        kind = self._kind_of_column(index.column())
        if kind and option.text:
            option.text = shown_text(option.text, kind)

    def createEditor(self, parent, _option, _index):
        """Take only numbers, with a point or a comma."""
        editor = QLineEdit(parent)
        editor.setValidator(QRegularExpressionValidator(NUMBER, editor))
        return editor

    def setEditorData(self, editor, index):
        """Begin with the text that was shown."""
        kind, text = self._kind_of_column(index.column()), str(index.data(Qt.ItemDataRole.EditRole) or "")
        editor.setText(shown_text(text, kind) if kind else text)

    def setModelData(self, editor, model, index):
        """Keep what was typed as it is saved, and leave the cell alone when nothing was typed."""
        kind, before = self._kind_of_column(index.column()), str(index.data(Qt.ItemDataRole.EditRole) or "")
        text = editor.text().replace(",", ".")
        if kind and text == shown_text(before, kind):
            return
        model.setData(index, typed_text(text, kind) if kind else text, Qt.ItemDataRole.EditRole)


def show_amounts(table, titles, kinds):
    """Give a table its titles, and show some of its columns in the chosen units.

    Args:
        table (QTableWidget): The table.
        titles (Sequence[str]): The titles, with the units that are saved.
        kinds (dict[int, str]): The kind of the amounts by column, see
            :func:`factor_of`.
    """
    def label():
        table.setHorizontalHeaderLabels([unit_title(text) for text in titles])
        table.viewport().update()

    table.setItemDelegate(AmountDelegate(kinds.get, table))
    UnitFollower(table, label)
    label()


class AmountBox(QDoubleSpinBox):
    """A box that shows and takes an amount in the chosen unit. Its value stays as it is saved."""

    def __init__(self, kind, suffix, parent=None):
        """Make the box.

        Args:
            kind (str): See :func:`factor_of`.
            suffix (str): What stands behind the number, with the unit that is
                saved, such as ``" fg"``.
            parent (QWidget | None): Parent widget.
        """
        super().__init__(parent)
        self._kind, self._saved_suffix = kind, suffix
        UnitFollower(self, self._label)
        self._label()

    def _label(self):
        self.setSuffix(unit_title(self._saved_suffix))

    def _number(self, text):
        """The number in a text of the box, None when there is none."""
        text = text.removesuffix(self.suffix()).strip()
        number, fine = self.locale().toDouble(text)
        return number if fine else None

    def textFromValue(self, value):
        """The text of an amount."""
        factor = factor_of(self._kind)
        return super().textFromValue(value) if factor == 1 else self.locale().toString(value * factor, "g", 12)

    def valueFromText(self, text):
        """The amount in a text."""
        factor = factor_of(self._kind)
        if factor == 1:
            return super().valueFromText(text)
        number = self._number(text)
        return self.value() if number is None else round(number / factor, self.decimals())

    def validate(self, text, position):
        """Take any number; the limits are for the amount as it is saved."""
        if factor_of(self._kind) == 1 or self._number(text) is None:
            return super().validate(text, position)
        inside = self.minimum() <= self._number(text) / factor_of(self._kind) <= self.maximum()
        return (QValidator.State.Acceptable if inside else QValidator.State.Intermediate), text, position


class UnitChoice(QComboBox):
    """The unit of the concentrations, the same as in the Settings."""

    def __init__(self, parent=None):
        """Make the list."""
        super().__init__(parent)
        self.addItems(CONCENTRATION_UNITS)
        self.setToolTip("Unit of the concentrations, the same as in Settings → Units")
        UnitFollower(self, self._show)
        self._show()
        self.textActivated.connect(
            lambda unit: units.set(replace(units.current, concentration_unit=unit)))

    def _show(self):
        self.setCurrentText(units.unit("concentration"))
