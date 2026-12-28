# `tables.py`

Tables of coloured cells, for the figures that show a value for every row and column.

---

## Constants

| Name | Value |
|------|-------|
| `NO_VALUE_COLOR` | `'#ECEEF1'` |

## Classes

### `CellTable`

A table of coloured cells with the names of its rows and columns.

Names and numbers get smaller where the cells are too small for them.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, axes, values, rows, columns, config, norm, colormap, line=1.2, ` | Draw the cells and write the names. |
| `write_title` | `(self, title)` | Write the title above the table. |
| `write_numbers` | `(self, texts, size=None)` | Write in the cells, all in the same size. |
| `underline` | `(self, rows)` | Mark rows with a line below their name. |
| `reset_names` | `(self, angle)` | Write the names in their full size, those of the columns at an angle in degrees. |
| `fit_names` | `(self)` | Keep the names from covering each other, once the table has its place. |
| `_turn` | `(self, angle)` | Write the names of the columns at an angle, with their end at the column. |
| `draw_underlines` | `(self)` | Draw the lines below the names of the marked rows, once the names have their place. |

### `_Numbers`

The numbers of a table, which are sized together when they are drawn.

The size is found when the cells are about to be drawn, since it depends on
how large they are on the screen or in the file.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, axes, size)` |  |
| `add` | `(self, text)` | Write one more number. |
| `fit` | `(self, renderer)` | Make all numbers so large that each fits in its cell, but not larger than chosen. |

### `_Number` *(extends `Text`)*

The number of a cell; it lets all numbers of the table be sized before it is drawn.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, numbers, *args, **kwargs)` |  |
| `draw` | `(self, renderer)` | Draw the number in the size that fits. |

### `TableWindow` *(extends `MatplotlibWindow`)*

A figure window with tables of coloured cells, which :meth:`_draw` adds to ``_tables``.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_begin` | `(self)` |  |
| `_refresh` | `(self)` |  |
| `_lay_out` | `(self)` |  |
| `_row_at` | `(self, place)` | What the row at a place of the drawing stands for, or None beside the rows. |
