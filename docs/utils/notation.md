# `notation.py`

Numbers with a power of ten, for the axes and the texts of plots.

The user chooses the notation in the Settings, on the page Units & Format. It
goes for amounts: counts, masses, moles, diameters and concentrations. Numbers of
particles, times, ratios and percentages are always written plainly.

---

## Constants

| Name | Value |
|------|-------|
| `RAISED` | `str.maketrans('-0123456789', '⁻⁰¹²³⁴⁵⁶⁷⁸⁹')` |
| `MOST_DIGITS` | `6` |
| `_COUNTS` | `re.compile('\\bcounts\\b\|\\bcps\\b\|/mL\\b', re.IGNORECASE)` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `kind_of_name` | `(name)` | What an axis or a column shows, by its name. |
| `is_scientific` | `()` | Whether the user wants amounts with a power of ten. |
| `parts` | `(value, digits)` | A number as a factor and a power of ten, such as ``("2.50", 3)``. |
| `raised` | `(value, digits=2)` | A number with a power of ten as plain text, such as ``"2.50×10³"``. |
| `tick_digits` | `(value, spacing)` | Digits after the point of the factor, so that a tick is exact and differs from its neighbours. |
| `tick_texts` | `(values, spacing, write=raised)` | The numbers at an axis with powers of ten. |
