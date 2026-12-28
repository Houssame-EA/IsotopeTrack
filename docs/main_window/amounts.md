# `amounts.py`

Tables and boxes that show and take amounts in the units of the Settings.

Everything is calculated and saved in ppb, nm and fg. What is in this file
changes only what the user reads and types.

---

## Constants

| Name | Value |
|------|-------|
| `STANDARDS_NG` | `'ng/L'` |
| `NUMBER` | `QRegularExpression('[-+]?\\d*[.,]?\\d*(?:[eE][-+]?\\d*)?')` |
| `_POWERS` | `{'volume': ('diameter', 3), 'slope': ('concentration', -1…` |

## Classes

### `UnitFollower` *(extends `QObject`)*

Tells a widget when the user chooses other units, for as long as the widget lives.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent, changed)` | Follow the units. |
| `_tell` | `(self, _units)` |  |

### `AmountDelegate` *(extends `QStyledItemDelegate`)*

Shows the amounts of a table in the chosen units, and takes what is typed in them.

The texts of the table itself stay as they are saved.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, kind_of_column, parent=None)` | Make the delegate. |
| `initStyleOption` | `(self, option, index)` | Show the text in the chosen unit. |
| `createEditor` | `(self, parent, _option, _index)` | Take only numbers, with a point or a comma. |
| `setEditorData` | `(self, editor, index)` | Begin with the text that was shown. |
| `setModelData` | `(self, editor, model, index)` | Keep what was typed as it is saved, and leave the cell alone when nothing was typed. |

### `AmountBox` *(extends `QDoubleSpinBox`)*

A box that shows and takes an amount in the chosen unit. Its value stays as it is saved.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, kind, suffix, parent=None)` | Make the box. |
| `_label` | `(self)` |  |
| `_number` | `(self, text)` | The number in a text of the box, None when there is none. |
| `textFromValue` | `(self, value)` | The text of an amount. |
| `valueFromText` | `(self, text)` | The amount in a text. |
| `validate` | `(self, text, position)` | Take any number; the limits are for the amount as it is saved. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `factor_of` | `(kind)` | What an amount is multiplied with to show it. |
| `shown` | `(value, kind)` | An amount in the chosen unit. |
| `amount` | `(value, kind)` | An amount with its unit. |
| `typed` | `(value, kind)` | An amount that was typed in the chosen unit, as it is saved. |
| `unit_title` | `(text)` | A title with the chosen units. |
| `shown_text` | `(text, kind)` | The text of a cell in the chosen unit. A text that is no amount, such as -1, stays. |
| `result_text` | `(text, kind)` | The text of a cell that the user cannot edit: as :func:`shown_text`, with the decimals of the Settings. |
| `typed_text` | `(text, kind)` | The text of a cell that was typed in the chosen unit, as it is saved. |
| `_changed` | `(text, factor, write)` |  |
| `show_amounts` | `(table, titles, kinds)` | Give a table its titles, and show some of its columns in the chosen units. |
