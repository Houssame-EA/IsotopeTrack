# `ternary/table.py`

Lines of text in columns, in the corner that a triangle leaves free.

---

## Constants

| Name | Value |
|------|-------|
| `LINE` | `1.45` |
| `GAP` | `0.9` |

## Classes

### `Mark`

A sign with a colour, in place of a text.

Args:
    sign (str): The sign, such as ``"●"``.
    color (str): Its colour.
    edge (bool): Whether it has a black outline.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, sign, color, edge=False)` |  |

### `TextTable`

Rows of texts, whose columns stand below each other.

Args:
    axes (matplotlib.axes.Axes): The plot that the table belongs to and moves with.
    rows (list[tuple]): The texts, or a :class:`Mark`, with as many in each row.
    config (dict): The settings of the figure, for the font.
    right (tuple): The columns that are aligned at their right end.
    head (bool): Whether the first row names the columns.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, axes, rows, config, right=(), head=False)` |  |
| `write` | `(self, size, renderer)` | Write the texts in a size in points, each at its place below the corner of the table. |
| `move_to` | `(self, x, y)` | Put the upper left corner of the table at a place of the plot, from 0 to 1 across it. |
