# `ionic_checks.py`

The window with the checks of a sensitivity calibration.

---

## Constants

| Name | Value |
|------|-------|
| `TITLES` | `('Isotope', 'Method', 'Slope ± 95% CI (cps/ppb)', 'vs abu…` |
| `HINT` | `f"Flags: a standard more than {100 * LEAST_AWAY:g}% off t…` |
| `TIPS` | `('', '', '', "Slope per % abundance relative to the media…` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_cells` | `(row)` | The text of each check of an isotope, and whether it is a warning. |
| `_line_cell` | `(line)` | Whether the standards of an isotope are on a line, and whether that is a warning. |
| `show_checks` | `(window, rows)` | Show the checks, with a row for each isotope and the warnings in colour. |
