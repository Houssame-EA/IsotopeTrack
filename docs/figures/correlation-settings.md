# `correlation/settings.py`

The settings of the Correlation figure.

---

## Constants

| Name | Value |
|------|-------|
| `HOW_TO_WRITE` | `'An equation can have isotopes such as 56Fe, or Fe when o…` |

## Classes

### `CorrelationSettings` *(extends `SettingsWindow`)*

What the Correlation figure shows and how it looks.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_add_format_boxes` | `(self)` |  |
| `_add_quantity_boxes` | `(self)` |  |
| `collect` | `(self)` | The settings that the user chose; an axis without a label is called like its equation. |

### `StatisticsBox`

For which samples the equation, r and the number of particles are written.

Args:
    config (dict): The settings of the figure.
    samples (list[str]): The names of the samples.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, config, samples)` |  |
| `build` | `(self)` | Make the box, with a check box for each sample. |
| `collect` | `(self)` | What the user chose for each sample. |
