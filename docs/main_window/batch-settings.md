# `batch_settings.py`

The window that changes detection settings of several isotopes in several samples.

---

## Constants

| Name | Value |
|------|-------|
| `WINDOW` | `'window'` |
| `ROWS` | `(('include', 'Include in the analysis', lambda: _pick([YE…` |
| `ONLY_WITH` | `{'manual_threshold': ('method', lambda method: method == …` |

## Classes

### `WindowSize` *(extends `QSpinBox`)*

Size of the moving window for the background. Its lowest value is the whole run.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self)` | Make the field, with the whole run. |
| `stepBy` | `(self, steps)` | Go from the whole run to the usual size, and back below the smallest one. |
| `value` | `(self)` | int: Points in the window, 0 for the whole run. |

### `BatchSettingsDialog` *(extends `PageWindow`)*

Shows what the chosen isotopes have now, and gives all of them the ticked settings.

A setting is ticked at first when all chosen isotopes have the same value.
Where they differ the tick is off, so that nothing is lost by accident.

Attributes:
    fields (dict[str, QWidget]): The field of each setting, by its name.
    ticks (dict[str, QCheckBox]): Whether all isotopes get this setting.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent, isotopes, samples, settings, sample=None, isotope=None)` | Build the window. |
| `apply_theme` | `(self, *_)` | Use the colours of the current theme, also for the two lists. |
| `_build_rows` | `(self)` |  |
| `chosen` | `(self)` | What the user wants to change. |
| `_show_values` | `(self)` | Show the settings that the chosen isotopes have now, except where the user typed another one. |
| `_follow` | `(self)` | Tick what all chosen isotopes have in common, and turn off what does not count with the other settings. |
| `_counts` | `(self, name)` | Whether a setting is used with the values that the chosen isotopes will have. |
| `_alpha_is_automatic` | `(self)` | Whether the app chooses the alpha of all chosen isotopes. |
| `_edited` | `(self, name)` | Tick a setting that the user changed. |
| `_ticked` | `(self, name)` | Remember a tick that the user set or took away. |
| `_say_what_happens` | `(self)` |  |
| `values` | `(self)` | The ticked settings that are new for at least one chosen isotope. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_pick` | `(texts)` |  |
| `_number` | `(low, high, step, decimals=0)` |  |
| `_with_window` | `(settings)` | The settings of an isotope, with the two of the window as one number. |
| `_some` | `(count, word)` |  |
| `_show` | `(field, value)` | Show a value in a field. |
| `_value` | `(field)` | What the user chose in a field. |
