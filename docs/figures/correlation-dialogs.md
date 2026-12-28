# `correlation/dialogs.py`

The windows that open from the Correlation figure: the best pairs, and how alike the samples are.

---

## Constants

| Name | Value |
|------|-------|
| `QUANTILES` | `200` |
| `LEAST_VALUES` | `5` |

## Classes

### `TopPairsDialog` *(extends `QDialog`)*

The pairs of isotopes that go together best.

Args:
    pairs (list[tuple]): See :func:`~results.figures.correlation.data.top_pairs`.
    parent (QWidget | None): The window of the figure.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, pairs, parent=None)` |  |
| `_choose` | `(self, place)` | Show the pair of a row. |

### `SampleComparison` *(extends `QDialog`)*

How two isotopes go together in each sample, and how alike the samples are.

Args:
    amounts (dict): Name of a sample → isotope → its amount in each particle.
    pair (tuple[str, str]): The isotopes of the x and the y axis.
    names (dict): Name of a sample → what it is called in the figure.
    parent (QWidget | None): The window of the figure.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, amounts, pair, names, parent=None)` |  |
| `_each_sample` | `(self)` | The page with r of the two isotopes within each sample. |
| `_between_samples` | `(self)` | The page with a table of all pairs of samples. |
| `_fill_matrix` | `(self, isotope)` | Compare the samples by another isotope. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_color_of` | `(r)` | The colour behind a correlation: green when both go up together, red when one goes down. |
| `_cell` | `(text, r=None, middle=True)` | A cell of a table, in the colour of a correlation when there is one. |
| `_table` | `(columns, rows, count)` | A table that cannot be changed. |
| `_add_close` | `(window)` | Add the button that closes a window. |
