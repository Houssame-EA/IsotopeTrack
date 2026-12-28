# `te_standards.py`

The ionic standards of the mass method: their concentrations, their signals and the fit.

---

## Constants

| Name | Value |
|------|-------|
| `FITS` | `{'Force through zero': 'zero', 'Simple linear': 'simple',…` |
| `SOURCES` | `{'nu': 'folder', 'tofwerk': 'tofwerk', 'data': 'csv'}` |
| `LEFT_OUT` | `'-1'` |
| `COMMON` | `(0.1, 0.5, 1, 2, 5, 10, 20, 50, 100)` |

## Classes

### `IonicStandards` *(extends `QWidget`)*

The part of the mass method that calibrates the signal with ionic standards.

The standards are in ``standards``, by the path of their run. The window
around it reads their signals together with those of its samples, and calls
:meth:`use_isotope` after that.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Build the part, still without standards. |
| `_build_table` | `(self, layout)` |  |
| `_build_plots` | `(self, layout)` |  |
| `apply_theme` | `(self)` | Use the colours of the theme. |
| `fit` | `(self)` | dict \| None: The chosen fit through the standards; its slope is in counts/s per ppb. |
| `select_standards` | `(self)` | Let the user choose standards, and add them. |
| `add_standards` | `(self, paths)` | Add standards to those that are there. |
| `_typed` | `(self)` | dict[str, str]: The concentration in the table, in ppb, by the path of the standard. |
| `_list_standards` | `(self, typed=None)` | Give each standard a row, with what was typed for it. |
| `auto_fill_concentrations` | `(self)` | Take the concentrations from the names, where none was typed. |
| `set_selected` | `(self, value)` | Write a concentration in the selected cells. |
| `_show_menu` | `(self, position)` | Offer common concentrations, and to remove the selected standards. |
| `_chosen` | `(self)` | list[Run]: The standards that have a selected cell. |
| `remove_selected_standards` | `(self)` | Remove the standards that have a selected cell, after the user agreed. The fit is taken away. |
| `use_isotope` | `(self, isotope)` | Work with another isotope from now on; the fit of the one before is taken away. |
| `_forget_fit` | `(self)` | Take the fit away, and show the signal of the standard that was shown last. |
| `show_standard` | `(self, row)` | Show the signal of a standard. The user can leave out time ranges there. |
| `_show_signal` | `(self)` | Show the signal of the standard that was clicked last, instead of the fit. |
| `_keep_regions` | `(self)` | Keep the time ranges on the plot, for the next calculation. |
| `regions_changed` | `(self)` | Use the standards again after a warning left out a time range of one, or took it back. |
| `calculate_calibration` | `(self)` | Fit a line through the standards: their mean signal at their concentration. |
| `_points` | `(self)` | The standards that are used. |
| `_fit` | `(self, runs, concentrations, signals, spreads)` | Fit a line in every way through the points that are not left out. |
| `used_points` | `(self)` | The points that the line goes through. |
| `is_left_out` | `(self, path)` | Whether a standard is left out of the line. |
| `effect_without` | `(self, path)` | What leaving a standard out does to the line that is chosen. |
| `leave_out` | `(self, path, out)` | Leave a standard out of the line, or take it back. |
| `toggle_point` | `(self, number)` | Leave a point out of the fit, or take it in again. |
| `toggle_view` | `(self)` | Show the fit instead of the signal of a standard, or the other way round. |
| `show_fit` | `(self)` | Show the points and the line instead of the signal of a standard. |
| `_draw_fit` | `(self)` | Draw the points and the chosen fit, when they are on the screen. |
| `attach` | `(self, project, index)` | Read the signals of the standards from a project from now on. |
| `state` | `(self)` | What a project keeps of the standards besides their signals. |
| `restore` | `(self, state, project, index)` | Fill the list of standards from a project, without their signals. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `text_in_ppb` | `(text, unit=None)` | The text of a concentration, in ppb. |
