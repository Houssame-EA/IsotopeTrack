# `correlation/window.py`

The window of the Correlation figure.

---

## Constants

| Name | Value |
|------|-------|
| `TOGGLES` | `(('show_trendline', 'Trend Line'), ('show_correlation', '…` |
| `MOST_LINES` | `6` |
| `LOOP_HINT` | `'Draw a loop around the points to fit a line to them. Dra…` |
| `LOOP_BAR` | `'#selectBar { background: #FDF2F8; border: 1px solid #F9A…` |

## Classes

### `CorrelationWindow` *(extends `PlotWindow`)*

Two isotopes, or two equations of isotopes, against each other, with lines through the dots.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_begin` | `(self)` |  |
| `_build_canvas` | `(self)` | Put the bar that is there while the user draws loops above the plots. |
| `_settings_window` | `(self, scope)` |  |
| `_fill_menu` | `(self, menu, place)` |  |
| `_add_trend_menu` | `(self, menu)` | Add how many lines there are, and those through the dots in a loop. |
| `_suggest_pairs` | `(self)` | Show the pairs of isotopes that go together best, and draw the one that the user chooses. |
| `_show_pair` | `(self, first, second)` | Draw two isotopes against each other. |
| `compare_samples` | `(self)` | Show r in each sample and how alike the samples are. |
| `draw_loops` | `(self)` | Let the user draw loops around dots; each one gives a line through its dots. |
| `_keep_loop` | `(self, plot, corners)` | Keep a loop in the settings of the figure and draw the line through its dots. |
| `remove_loops` | `(self, last=False)` | Remove the loops that are on the axes that are shown now. |
| `_draw` | `(self, config)` |  |
| `_why_empty` | `(self)` | What the user has to do to see something. |
| `_name_with_data` | `(self, isotope)` | An isotope with the kind of data that is shown of it. |
| `_color_of` | `(self, sample)` | The colour of a sample, and what it is kept as. |
| `_dot_size` | `(self)` | The size of the dots, in pixels. |
| `_draw_points` | `(self, plot, shown, scale, key, alone=None)` | Draw the particles of one or more samples, with their lines. |
| `_draw_trend` | `(self, plot, sample, points, several)` | Draw the line through the dots of a sample. |
| `_draw_loops` | `(self, plot, x, y, alone, size)` | Draw the loops of a plot, with a line through the dots in each. |
| `_write` | `(self, plot, text, x, y, color)` | Write a text at the end of a line. |
| `_draw_axes` | `(self, plot, key, alone)` | Name the axes and set how far they go. |
| `_export_table` | `(self)` | A row for each particle with what stands on the axes. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_square` | `(color)` | A square in a colour, for the texts. |
