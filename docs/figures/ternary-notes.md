# `ternary/notes.py`

Notes in a ternary plot: texts that can be moved with the mouse, and marks at a composition.

They come from projects of older versions, in the setting ``annotations``; the
app has no way to add one now.

---

## Classes

### `Notes`

The notes of a figure.

Args:
    notes (list[dict]): What the project keeps of each. The place of a text
        goes from 0 to 1 across the plot; that of a mark is given by the
        shares ``t``, ``l`` and ``r`` of the isotopes at the upper, the
        left and the right corner.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, notes)` |  |
| `texts` | `(self)` | list: The texts, which can be moved on their own. |
| `draw` | `(self, axes, least)` | Draw all notes in a plot. |
| `_draw_mark` | `(axes, note, least)` | Draw a mark at a composition. |
| `_draw_text` | `(self, axes, note)` | Write a text that the user can move. |
| `keep_moved` | `(self)` | Keep the place of a text that the user moved, for the text in every plot. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_place` | `(note)` | Where the text of a note stands in a plot, from 0 to 1 across it. |
