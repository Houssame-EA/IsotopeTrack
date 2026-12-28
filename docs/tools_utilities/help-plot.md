# `help_plot.py`

The signal plot of the main window, with text sized for a help page.

---

## Constants

| Name | Value |
|------|-------|
| `LABEL_FONT` | `'bold 14px Times New Roman'` |
| `TICK_PIXELS` | `13` |
| `LEGEND_SIZE` | `'11px'` |

## Classes

### `HelpPlot` *(extends `EnhancedPlotWidget`)*

Same plot as in the main window, for the small space of a help page.

The axis text is smaller, and the legend is one row without a box, so the
signal keeps most of the height.

| Method | Signature | Description |
|--------|-----------|-------------|
| `setup_appearance` | `(self)` | Set up the plot, with a small legend in one row. |
| `_write_axis` | `(self, side)` | Write the name and the numbers of an axis small. |
| `_style_legend` | `(self, legend)` | Give the legend the colours of the theme, without its box. |
