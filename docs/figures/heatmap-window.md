# `heatmap/window.py`

The window of the Heatmap figure.

---

## Constants

| Name | Value |
|------|-------|
| `TOGGLES` | `(('show_numbers', 'Show Numbers'), ('show_colorbar', 'Sho…` |

## Classes

### `HeatmapWindow` *(extends `TableWindow`)*

A table for every sample, with a row for each combination of isotopes and a column for each isotope.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_begin` | `(self)` |  |
| `_settings_window` | `(self, scope)` |  |
| `_fill_menu` | `(self, menu, place)` |  |
| `_panel_at` | `(self, place)` | The heatmap at a place of the drawing, or None beside them. |
| `_export_panel` | `(self, panel)` | Save the heatmap of one sample in a file. |
| `_keep_marks` | `(self, marked)` | Keep which rows the user underlined, and draw the figure again. |
| `_mark` | `(self, row, color)` | Underline a row with a colour, or not at all with None. |
| `_choose_mark` | `(self, row)` | Let the user choose the colour of the line below a row. |
| `_draw` | `(self, config)` |  |
| `_panels` | `(self, role, config)` | What each heatmap of the figure shows. |
| `_group_panels` | `(self, config)` | A heatmap for every group of the classifier, or one group in every sample. |
| `_best_columns` | `(self, heatmaps, config)` | How many heatmaps to put next to each other, so that the cells have room for their numbers. |
| `_add_legend` | `(self, heatmaps, config)` | Explain the colours below the names: the groups of the classifier. |
| `_room` | `(self)` | Leave room for the legend below the heatmaps. |
| `_about` | `(self, heatmaps, config)` | What the figure shows of all rows. |
