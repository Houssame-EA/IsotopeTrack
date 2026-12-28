# `summary.py`

The panel with the particle summary statistics.

---

## Constants

| Name | Value |
|------|-------|
| `NO_SAMPLES` | `'No samples loaded. Please import data to begin analysis.'` |
| `NO_ISOTOPE` | `'Select an element to view summary statistics'` |
| `NOT_DETECTED` | `'{} is not detected in this sample yet. Click Detect Peaks.'` |

## Classes

### `SummaryPanel` *(extends `FoldableBox`)*

The numbers of the open isotope in the open sample.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` | Build the panel. |
| `_fit_height` | `(self)` | Fit the panel to its table, which scrolls sideways by itself in a narrow window. |
| `apply_theme` | `(self)` | Use the colours of the current theme. |
| `refresh` | `(self)` | Show the numbers again, after anything that they depend on changed. |
| `_text` | `(self)` | The table with the numbers, or what is missing to have them. |
