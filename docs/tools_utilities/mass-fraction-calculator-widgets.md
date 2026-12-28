# `mass_fraction_calculator_widgets.py`

The table of the mass fraction calculator: the fields for a compound and its density.

---

## Constants

| Name | Value |
|------|-------|
| `COLUMNS` | `{MassFractionColumn.ELEMENT: 66, MassFractionColumn.FORMU…` |

## Classes

### `_FieldDelegate` *(extends `QStyledItemDelegate`)*

Draws a cell like a field, so that the user sees that it can be changed.

| Method | Signature | Description |
|--------|-----------|-------------|
| `paint` | `(self, painter, option, index)` | Draw the field, brighter under the mouse and red when it cannot be used. |
| `updateEditorGeometry` | `(self, editor, option, index)` | Put the editor over the field. |

### `_FormulaDelegate` *(extends `_FieldDelegate`)*

Lets the user type a compound, with those of the database below it.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, database, parent=None)` |  |
| `createEditor` | `(self, parent, option, index)` | A field that gives the model every compound that is typed or chosen. |
| `setEditorData` | `(self, editor, index)` | The editor has its text already; writing it again would move the cursor. |
| `setModelData` | `(self, editor, model, index)` | The model follows while the user types. |

### `_DensityDelegate` *(extends `_FieldDelegate`)*

Lets the user type a density.

| Method | Signature | Description |
|--------|-----------|-------------|
| `createEditor` | `(self, parent, option, index)` | A field for a number with a point. |
| `setModelData` | `(self, editor, model, index)` | Keep the density when it was changed. |

### `_LinkDelegate` *(extends `QStyledItemDelegate`)*

Opens the page of a compound in the browser.

| Method | Signature | Description |
|--------|-----------|-------------|
| `paint` | `(self, painter, option, index)` | Draw a link for a compound that has a page. |
| `editorEvent` | `(self, event, model, option, index)` | Open the page after a click. |

### `MassFractionTableWidget` *(extends `QTableView`)*

Shows the compounds. A click on a field changes it.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, model, database, parent=None)` | Show a model. |
