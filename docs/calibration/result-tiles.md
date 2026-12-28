# `result_tiles.py`

The results of a transport rate calculation, as a row of cards.

---

## Classes

### `ResultTiles` *(extends `QWidget`)*

Cards with a title and a value; the first one is the result that matters.

Nothing is shown until there is a result.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Build it, still without cards. |
| `show_results` | `(self, results)` | Show results instead of those that are there. |
| `texts` | `(self)` | What the cards say. |
| `_new_card` | `(self, main)` |  |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `number_text` | `(value, digits=4, kind=None)` | A number that can be read at once, such as ``"19,320"``, ``"0.2322"`` or ``"1.234e-05"``. |
