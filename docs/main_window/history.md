# `history.py`

The window with every single-ion distribution that was loaded so far.

---

## Constants

| Name | Value |
|------|-------|
| `FIELDS` | `('date', 'date_from_file', 'sample_name', 'instrument', '…` |
| `KEY` | `Qt.ItemDataRole.UserRole` |

## Classes

### `SiaHistoryWindow` *(extends `PageWindow`)*

σ and the mean single-ion area of every session along the dates.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, history, current=None, parent=None)` | Show the sessions. |
| `apply_theme` | `(self, *_)` | Use the colours of the current theme, also for the points. |
| `_draw` | `(self)` |  |
| `_fill` | `(self)` | Show the sessions again. |
| `_chosen` | `(self)` | The keys of the sessions whose rows are chosen. |
| `_say_state` | `(self)` |  |
| `_remove` | `(self)` | Take the chosen sessions out, after asking. |
| `_export` | `(self)` | Save the sessions as a CSV file. |
