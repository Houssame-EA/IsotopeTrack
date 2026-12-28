# `tight_table.py`

A table that is as high as its rows, so that no empty space stays below them.

---

## Classes

### `TightTable` *(extends `QObject`)*

Keeps the height of a table at that of its rows.

Args:
    table (QTableWidget): The table; it owns this.
    least (int): Rows that it has room for at least.
    most (int): Rows that are shown at most; the others are scrolled to.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, table, least=3, most=10)` |  |
| `_fit` | `(self, *_)` |  |
