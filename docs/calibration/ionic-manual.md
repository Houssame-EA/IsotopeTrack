# `ionic_manual.py`

The tab of the Sensitivity window in which slopes are typed by hand.

---

## Constants

| Name | Value |
|------|-------|
| `TITLES` | `('Isotope', 'Override', 'Manual Slope (cps/ppb)', 'Densit…` |

## Classes

### `ManualTab` *(extends `QWidget`)*

Lists the isotopes, with a box for the slope of each.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, fits, parent=None)` | Build the tab, still without isotopes. |
| `_build_global` | `(self, layout)` |  |
| `_build_table` | `(self, layout)` |  |
| `first_slope` | `(self)` | The slope that typing by hand starts from without a fit. |
| `set_isotopes` | `(self, isotopes)` | Give each isotope a row. |
| `refresh` | `(self)` | Show the slopes again after the fits changed. |
| `_override` | `(self, name, checked)` | Type the slope of an isotope by hand from now on, or use the best fit again. |
| `_type` | `(self, name, slope)` |  |
| `_type_for` | `(self, names)` | Give isotopes the slope for all of them. |
| `apply_global_slope_to_all` | `(self)` | Give every isotope the slope for all of them. |
| `apply_global_slope_to_checked` | `(self)` | Give the slope for all of them to the isotopes whose slope is typed by hand. |
| `export_slopes` | `(self)` | Write the table to a CSV file. |
