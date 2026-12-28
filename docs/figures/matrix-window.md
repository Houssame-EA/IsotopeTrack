# `matrix/window.py`

The window of the Correlation Matrix figure.

---

## Constants

| Name | Value |
|------|-------|
| `TOGGLES` | `(('show_values', 'Show r Values'), ('show_diagonal', 'Sho…` |
| `NO_PANELS` | `'A group needs at least two isotopes on its axes;\nBY DEF…` |

## Classes

### `CorrelationMatrixWindow` *(extends `TableWindow`)*

A square of cells for every sample, coloured by the r of two isotopes.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_settings_window` | `(self, scope)` |  |
| `_fill_menu` | `(self, menu, place)` |  |
| `_mark` | `(self, element, color)` | Mark a row with a colour, or not at all with None. |
| `_choose_mark` | `(self, element)` | Let the user choose the colour that a row is marked with. |
| `_draw` | `(self, config)` |  |
| `_titled` | `(self, found, config)` | The matrices of the samples, each with the name of the sample as its title. |
| `_draw_panels` | `(self, config)` | Draw a matrix for every group of the classifier, or one group in every sample. |
| `_draw_matrices` | `(self, matrices, config, columns=None, label='Pearson r')` | Draw the matrices with one colour scale for all. |
| `_draw_matrix` | `(self, axes, found, config, title='')` | Draw one matrix. |
| `_texts` | `(self, shown, found)` | What to write in the cells: r, the particles behind it, or both. |
| `_lay_out` | `(self)` | Make the colour scale as high as the matrices. |
| `_about_one` | `(self, found, config)` | What the matrix of one sample is made of. |
| `_about_pairs` | `(self, found)` | How many pairs have a value, and why those of two groups are special. |
| `_about_groups` | `(self, found)` | Explain the cells of two groups of a classifier. |
