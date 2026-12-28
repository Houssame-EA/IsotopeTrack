# `pie_settings.py`

The settings that all figures with pies have.

---

## Constants

| Name | Value |
|------|-------|
| `LINE_STYLES` | `{'-': 'Solid', '--': 'Dashed', '-.': 'Dash-dot', ':': 'Do…` |
| `LEGEND_PLACES` | `('best', 'upper right', 'upper left', 'lower left', 'lowe…` |

## Classes

### `PieSettings` *(extends `SettingsWindow`)*

The settings of a figure with pies.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_add_pie_boxes` | `(self)` | Add how the pies, their labels and the legend look. |

### `SliceBox`

The colour of each slice, and how far it stands out of the pie.

Only what the user changes is kept, so that the rest follows the figure.

Args:
    config (dict): The settings of the figure.
    slices (dict): What the slices stand for → the colour that each has
        unless the user chooses one.
    colors (str): The setting that keeps the chosen colours.
    title (str): Title of the box.
    heading (str): What the slices stand for, above their names.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, config, slices, colors, title, heading)` |  |
| `build` | `(self)` | Make the box, with a row for each slice. |
| `_chosen` | `(self, setting)` | What the user chose for the slices, by what they stand for. |
| `collect` | `(self)` | The colours and distances that the user chose. |
