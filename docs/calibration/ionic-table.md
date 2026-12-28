# `ionic_table.py`

The table of the Sensitivity window: the concentration of each isotope in each standard.

---

## Constants

| Name | Value |
|------|-------|
| `LEFT_OUT` | `'-1'` |
| `NOT_MEASURED` | `'–'` |
| `COMMON` | `(0.1, 0.5, 1, 2, 5, 10, 20, 50, 100)` |
| `KEY` | `Qt.ItemDataRole.UserRole` |

## Classes

### `ConcentrationTable` *(extends `QTableWidget`)*

The concentrations of the standards in ppb, with a row for each and a column for each isotope.

A row of a session file has no run until its folder is loaded again.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, standards, parent=None)` | Build the table, still without rows. |
| `path_of` | `(self, row)` | The standard in a row. |
| `isotope_of` | `(self, column)` | The isotope of a column. |
| `set_isotopes` | `(self, isotopes)` | Have a column for each isotope. |
| `_add_columns` | `(self, names)` |  |
| `_title_columns` | `(self)` | Write the unit of the concentrations in the titles, after the user chose another one. |
| `add` | `(self, standards)` | Give new standards a row. |
| `_name` | `(self, row)` |  |
| `_write` | `(self, row, column, text)` | Write a concentration, or that the run has no signal of the isotope. |
| `_can_change` | `(self, row, column)` |  |
| `_told` | `(self, row)` | What the name of a standard tells. |
| `_from_name` | `(told, isotope)` | The concentration of an isotope from what :meth:`_told` found. |
| `fill_from_names` | `(self)` | Take the concentrations from the names of the standards, where none was typed. |
| `concentrations` | `(self)` | The standards that each isotope is calibrated with. |
| `selected_rows` | `(self)` | The rows that have a selected cell. |
| `set_selected` | `(self, value)` | Write a concentration in the selected cells. |
| `copy` | `(self)` | Copy the selected cells, as a spreadsheet takes them. |
| `paste` | `(self)` | Paste concentrations, beginning at the current cell. What is no number is left out. |
| `keyPressEvent` | `(self, event)` | Copy and paste, and what a table does with the other keys. |
| `_choose` | `(self, row, column)` |  |
| `_show_menu` | `(self, position)` | Offer common concentrations, and to remove the selected standards. |
| `content` | `(self, rows=None)` | The texts of the table, for a session file or a project. |
| `restore` | `(self, content, paths=())` | Fill the table with what :meth:`content` gave. |
