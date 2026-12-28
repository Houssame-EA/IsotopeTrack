# `parameters_table.py`

The table of the detection settings: one row per isotope of the open sample.

It only shows rows, dictionaries with the settings of an isotope. What the user
changes is reported by ``cellChanged``; keeping it is up to
:class:`ui.panels.detection.DetectionPanel`.

---

## Constants

| Name | Value |
|------|-------|
| `COL_ELEMENT` | `0` |
| `COL_INCLUDE` | `1` |
| `COL_METHOD` | `2` |
| `COL_SIGMA` | `3` |
| `COL_THRESHOLD` | `4` |
| `COL_MIN_CONT` | `5` |
| `COL_ALPHA` | `6` |
| `COL_ITERATIVE` | `7` |
| `COL_WINDOW` | `8` |
| `COL_INTEG` | `9` |
| `COL_SPLIT` | `10` |
| `COL_VALLEY` | `11` |
| `COL_SHARE` | `12` |
| `NUM_COLUMNS` | `13` |
| `_HEADERS` | `['Element', 'Include', 'Detection Method', 'Sigma', 'Manu…` |
| `_TOOLTIPS` | `['element', 'include in analysis', 'detection method; Aut…` |
| `METHOD_OPTIONS` | `detection_registry.selectable_labels()` |
| `INTEG_OPTIONS` | `['Background', 'Threshold', 'Midpoint']` |
| `SPLIT_OPTIONS` | `['No Splitting', '1D Watershed', 'Auto Watershed (Dev new)']` |
| `SIGMA_HIGHLIGHT_LIGHT` | `'#FFF3CD'` |
| `SIGMA_HIGHLIGHT_DARK` | `'#3a3a1f'` |
| `_SUP` | `str.maketrans('0123456789', '⁰¹²³⁴⁵⁶⁷⁸⁹')` |
| `COLUMN_OF` | `{'include': COL_INCLUDE, 'method': COL_METHOD, 'sigma': C…` |
| `_NOT_USED` | `{COL_THRESHOLD: 'Only used with the method Manual.', COL_…` |
| `_DEFAULT_COL_WIDTHS` | `{0: 80, 1: 50, 2: 155, 3: 130, 4: 130, 5: 100, 6: 130, 7:…` |

## Classes

### `ParametersModel` *(extends `QAbstractTableModel`)*

Stores all parameter data as a list of plain Python dicts.
No Qt widgets are ever created here.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` |  |
| `rowCount` | `(self, parent=QModelIndex())` |  |
| `columnCount` | `(self, parent=QModelIndex())` |  |
| `headerData` | `(self, section, orientation, role=Qt.DisplayRole)` |  |
| `flags` | `(self, index)` |  |
| `data` | `(self, index, role=Qt.DisplayRole)` |  |
| `setData` | `(self, index, value, role=Qt.EditRole)` |  |
| `_emit_row` | `(self, row, roles)` |  |
| `names` | `(self)` | The isotopes in the table. |
| `show_rows` | `(self, rows)` | Show the settings of some isotopes. |
| `row_data` | `(self, row)` |  |
| `set_row_colors` | `(self, row, bg=None, fg=None)` |  |

### `ParametersDelegate` *(extends `QStyledItemDelegate`)*

Paints the parameters table with the application palette.

Row backgrounds, text and the check boxes are drawn here from
:mod:`tools.theme` rather than by the platform style, so the table
reads the same on every platform and in light and dark mode.

| Method | Signature | Description |
|--------|-----------|-------------|
| `paint` | `(self, painter, option, index)` |  |
| `_paint_check` | `(painter, rect, checked, option, dimmed=False)` | Draw a rounded check box centred in the cell. |
| `editorEvent` | `(self, event, model, option, index)` |  |
| `createEditor` | `(self, parent, option, index)` |  |
| `setEditorData` | `(self, editor, index)` |  |
| `_value_in` | `(editor)` | The value an editor shows, which can have fewer decimals than the setting. |
| `setModelData` | `(self, editor, model, index)` | Take over what the user chose; an editor that was only opened changes nothing. |
| `updateEditorGeometry` | `(self, editor, option, index)` |  |

### `ParametersTableView` *(extends `QTableView`)*

The table of the detection settings, see :class:`ParametersModel`.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` |  |
| `show_rows` | `(self, rows)` | Show the settings of some isotopes, see :meth:`ParametersModel.show_rows`. |
| `get_row_params` | `(self, row)` | The settings in a row, as a new dictionary. |
| `row_of` | `(self, name)` | The row of an isotope. |
| `set_row_colors` | `(self, row, bg=None, fg=None)` |  |
| `rowCount` | `(self)` |  |
| `columnCount` | `(self)` |  |
| `currentRow` | `(self)` |  |
| `setCurrentCell` | `(self, row, col)` |  |
| `item` | `(self, row, col)` |  |
| `setRowCount` | `(self, n)` |  |

### `_ItemProxy`

One cell, with the ``text()`` of the items of a QTableWidget.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, model, row, col)` |  |
| `text` | `(self)` |  |
| `__bool__` | `(self)` |  |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_fmt_alpha` | `(v)` | Return alpha as compact scientific notation, e.g. 1x10^-6. |
| `_display` | `(d, col)` |  |
| `_edit_value` | `(d, col)` |  |
| `_apply_edit` | `(d, col, value)` |  |
| `_is_cell_disabled` | `(d, col)` | Whether a setting is not used with the others, such as an alpha beside a manual threshold. |
