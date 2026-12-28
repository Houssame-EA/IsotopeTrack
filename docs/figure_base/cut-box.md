# `cut_box.py`

The box in which the user types which parts of the y axis are left out.

---

## Constants

| Name | Value |
|------|-------|
| `NEW_CUT` | `(50.0, 400.0)` |

## Classes

### `CutBox`

Which parts of the y axis are left out, with a row for each of them.

Args:
    config (dict): The settings of the figure.
    log (QCheckBox | None): The setting for a logarithmic y axis, of which
        no part can be left out.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, config, log=None)` |  |
| `build` | `(self)` | Make the box. |
| `_add_row` | `(self, cut)` | Add a row for a part. |
| `_remove` | `(self, row)` | Remove the row of a part. |
| `_keep_one` | `(self)` | Let the user remove rows until one is left. |
| `collect` | `(self)` | What the user chose; a part that does not end above its beginning is left out of it. |
