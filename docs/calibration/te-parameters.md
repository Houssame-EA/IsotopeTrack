# `te_parameters.py`

The table with the detection settings of the samples in a Transport Rate window.

---

## Constants

| Name | Value |
|------|-------|
| `WATERSHED` | `'1D Watershed'` |
| `WINDOW_POINTS` | `(500, 100000)` |
| `COLUMNS` | `(('Sample Name', 150, ''), ('Element', 120, ''), ('Detect…` |

## Classes

### `DetectionSettingsTable` *(extends `QTableWidget`)*

A row for each sample, with the settings that its particles are detected with.

The settings are dictionaries, with some of the names of
:func:`core.detection.settings.default_settings`. A sample is told by the
path of its run.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Build the table, still without samples. |
| `show_samples` | `(self, runs, isotope)` | Give each sample a row. |
| `_add_editors` | `(self, row)` | Put the widgets of a row in the table. |
| `settings` | `(self)` | The settings of all samples. |
| `settings_of` | `(self, path)` | The settings of a sample. |
| `change` | `(self, path, settings)` | Change settings of a sample. |
| `use_method` | `(self, method)` | Give all samples the same detection method. |
| `chosen` | `(self)` | The sample whose row the user clicked. |
| `choose` | `(self, path)` | Select the row of a sample, when it has one. |
| `remove` | `(self, path)` | Take out the row of a sample, when it has one. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_editors` | `()` | New widgets for the settings of a sample. |
| `_choice` | `(texts, tip='')` |  |
| `_number` | `(low, high, decimals, step, tip='')` |  |
| `_whole` | `(low, high, step, tip='')` |  |
| `_check` | `(tip, text='')` |  |
| `_value` | `(editor)` | What the user chose in a widget. |
| `_set_value` | `(editor, value)` | Show a value in a widget. |
