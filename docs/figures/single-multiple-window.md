# `single_multiple/window.py`

The window of the Single/Multiple figure.

---

## Constants

| Name | Value |
|------|-------|
| `TOGGLES` | `(('show_percentages', 'Show Percentages'), ('explode_slic…` |
| `ONLY_HEATMAPS` | `{'show_values'}` |

## Classes

### `SingleMultipleWindow` *(extends `PieWindow, TableWindow`)*

Pies or heatmaps with the particles of one and of several isotopes, and a table with the numbers.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_build_canvas` | `(self)` |  |
| `_settings_window` | `(self, scope)` |  |
| `_fill_menu` | `(self, menu, place)` |  |
| `_draw` | `(self, config)` |  |
| `_pies_of` | `(self, found, factors, config)` | The pies of the figure, how many stand next to each other, and how many belong together. |
| `_colors` | `(self, found, kind, config)` | The colour of each combination, the same for all samples; those of one isotope come first. |
| `_slices` | `(self, combinations, analysis, factor, colors, config)` | The slices of a pie with their numbers. |
| `_draw_heatmaps` | `(self, found, factors, config)` | Draw how much of each combination every sample has. |
| `_cell_text` | `(self, amount, share)` | What stands in a cell of the heatmaps: the amount, its share in the sample, or both. |
| `_show_numbers` | `(self, found, factors)` | Show the sums above the figure, and all numbers in the table. |
| `_save_table` | `(self)` | Save the table with the numbers in a CSV file. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_number` | `(value, basis, per_ml)` | An amount as it stands in the figure. |
| `_summary_brush` | `(row)` | The background of the rows with sums. |
