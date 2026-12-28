# `ionic_results.py`

The tab of the Sensitivity window with the fit of an isotope, and the results of all of them.

---

## Constants

| Name | Value |
|------|-------|
| `ALL` | `'All Results'` |
| `TITLES` | `('Isotope', 'Method', 'Slope (cps/ppb)', 'Intercept (cps)…` |
| `SHOWN_KINDS` | `('slope', None, 'concentration', 'concentration', 'concen…` |

## Classes

### `_Number` *(extends `QTableWidgetItem`)*

A cell with a number, which is sorted by its value.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, text, value)` |  |
| `__lt__` | `(self, other)` |  |

### `ResultsTab` *(extends `QWidget`)*

Shows the fits, and lets the user choose one of them for each isotope.

Attributes:
    icons (list[tuple]): The buttons with an icon, its name, and whether it
        is on the accent colour; the window draws them for each theme.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, fits, first_slope, parent=None)` | Build the tab. |
| `_units_changed` | `(self)` | Show the fits in the units that the user chose. |
| `_build_plot` | `(self, layout)` | Build the controls and the plot of one isotope. |
| `_arrow` | `(self, icon, tip, step)` | A button that goes to another isotope. |
| `_build_table` | `(self, layout)` | Build the table with the results, and its filter. |
| `apply_theme` | `(self)` | Use the colours of the theme for the rows of the table. |
| `isotope` | `(self)` | str \| None: Name of the isotope that is shown. |
| `set_isotopes` | `(self, isotopes)` | Offer these isotopes, and show the first one. |
| `show_isotope` | `(self, isotope)` | Show another isotope. |
| `_go` | `(self, step, around=False)` | Show the isotope before or after this one. |
| `refresh` | `(self)` | Show the fits again after they changed outside of this tab. |
| `_show_chosen` | `(self)` | Show the isotope with the fit that is used for it. |
| `_show` | `(self)` | Show the isotope with the fit in the list of methods. |
| `_choose_method` | `(self, method)` | Use another fit for the isotope that is shown. |
| `_type_slope` | `(self)` | Use the slope that was typed for the isotope that is shown. |
| `_match_fit` | `(self)` | Type the slope of the simple line. |
| `apply_global_method` | `(self)` | Use the chosen fit for all isotopes. A slope typed by hand stays, unless the best fits are chosen. |
| `toggle_point` | `(self, number)` | Leave a standard out of the fits of the isotope that is shown, or take it back. |
| `take_all_back` | `(self)` | Use all standards for the isotope that is shown. |
| `_write_row` | `(self, row, isotope, method, digits=4)` | Write a fit of an isotope in a row of the table. |
| `list_results` | `(self)` | List all fits of every isotope, with the one that is used in colour. |
| `_filter` | `(self)` | List all fits, or only the one that is used for each isotope. |
| `_list_used` | `(self)` | List the fit that is used for each isotope, with how it was chosen. |
| `export_results` | `(self)` | Write all fits of every isotope to a CSV file. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `r_squared_text` | `(value, digits=4)` | R² as it is shown. |
| `separator` | `()` | A line between two groups of controls. |
| `_colors` | `()` | dict[str, QColor]: The colours of a method in the table, for the present theme. |
| `_shown_fit` | `(fit)` | Slope, intercept, BEC, LOD and LOQ of a fit in the chosen unit; it can miss some of them. |
| `_paint` | `(item, background, text)` | Give a cell its colours. |
