# `native_picker.py`

One native macOS Open panel for every IsotopeTrack import.

On macOS the panel takes Nu folders, run folders, data files and TOFWERK
files together, with several picked at once, and the type of each item is
worked out from what was picked; the "Select Data Source" step is not
needed there. Elsewhere, or when the native panel cannot be shown,
:func:`run_native_import` returns False and the caller keeps its own
dialogs.

---

## Constants

| Name | Value |
|------|-------|
| `DATA_FILE_SUFFIXES` | `('.csv', '.txt', '.xls', '.xlsx', '.xlsm', '.xlsb')` |
| `TYPE_NAMES` | `{'nu': 'Nu folders', 'csv': 'data files', 'tofwerk': 'TOF…` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `native_panel_available` | `()` | Whether the native macOS Open panel can be used here. |
| `pick_items` | `(title='Import Data')` | Open the native panel with files and folders allowed, several at once. |
| `group_by_type` | `(paths)` | Sort picked items by data type, in the order the types were first picked. |
| `run_native_import` | `(parent, handlers, other_types=None, title='Import Data')` | Import through the native panel, when there is one. |
