# `calibration_info.py`

The window with the results of all calibrations: the transport rate, the sensitivities and their limits.

---

## Constants

| Name | Value |
|------|-------|
| `SORTED_BY` | `Qt.ItemDataRole.UserRole` |
| `COLUMNS` | `(_Column('Isotope', 'isotope', 64), _Column('Fit', 'fit',…` |

## Classes

### `_Column`

A column of the table.

Attributes:
    title (str): Its title, in the base units.
    key (str): Name of its value.
    width (int): In pixels.
    form (str): How its numbers are written, such as ``".3g"``.
    tip (str): What it is.
    kind (str | None): What an amount in the units that the user chose is,
        see :func:`ui.widgets.amounts.factor_of`, or ``"counts"``.

| Method | Signature | Description |
|--------|-----------|-------------|
| `text` | `(self, value)` | A value as it is shown, a dash when there is none. |
| `number` | `(self, value)` | A value in the units that the user chose, None when there is none. |

### `_Sensitivities` *(extends `QAbstractTableModel`)*

The calibrated isotopes with their fit and their limits.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` |  |
| `show_rows` | `(self, rows)` | Show other values. |
| `rowCount` | `(self, parent=QModelIndex())` | Number of isotopes. |
| `columnCount` | `(self, parent=QModelIndex())` | Number of columns. |
| `headerData` | `(self, section, orientation, role=Qt.ItemDataRole.DisplayRole)` | The titles, in the units that the user chose, with what they mean. |
| `data` | `(self, index, role=Qt.ItemDataRole.DisplayRole)` | What a cell shows, and by what it is sorted. |

### `_Shown` *(extends `QSortFilterProxyModel`)*

The isotopes that the user wants to see.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` |  |
| `look_for` | `(self, which, text)` | Show other isotopes. |
| `filterAcceptsRow` | `(self, number, parent)` | Whether an isotope is shown. |

### `_Quality` *(extends `QStyledItemDelegate`)*

Draws the quality with a dot in its colour.

| Method | Signature | Description |
|--------|-----------|-------------|
| `paint` | `(self, painter, option, index)` | Draw the dot and the word. |

### `CalibrationInfoDialog` *(extends `PageWindow`)*

Shows the calibrations, and lets the user choose the transport rates that are averaged.

Attributes:
    ticks (dict[str, QCheckBox]): Whether each transport rate method is used.
    average_transport_rate (float): Mean of the methods with a tick, in µL/s.
    selected_methods (list[str]): Their names.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, calibration_results, selected_methods, method_preferences=None,` | Build the window. |
| `done` | `(self, result)` | Forget the units when the window is closed. |
| `_build_transport_rate` | `(self, card)` | A row for each method, and the mean of those that are used. |
| `_rate_of` | `(self, method)` | The transport rate of a method in µL/s, None when it is not calibrated. |
| `_efficiency` | `(self, rate)` | A transport rate as a part of the flow of the sample, in %. |
| `_use_methods` | `(self, *_)` | Use the mean of the methods with a tick, and show the limits that follow. |
| `_count_methods` | `(self)` | Work out the mean transport rate and show it. |
| `_build_sensitivity` | `(self, card)` | The table of the isotopes, with a search. |
| `_show_sensitivity` | `(self, *_)` | Show the fits and the limits of the open sample as they are now. |
| `_look` | `(self, *_)` | Show the isotopes that the user wants to see. |
| `_buttons` | `(self)` |  |
| `apply_theme` | `(self, *_)` | Use the colours of the current theme. |
| `export_calibration_data` | `(self)` | Save what the window shows as a CSV file. |
| `write_to` | `(self, path)` | Write the transport rates and the isotopes that are shown to a file. |
| `_plain` | `(column, value)` | A value with all its digits, for the file. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `quality_of` | `(r_squared, fit)` | How good a fit is, in a word. |
| `_side` | `(column)` | Numbers are on the right of their column. |
| `_in_order` | `(value)` | What is not known comes first. |
