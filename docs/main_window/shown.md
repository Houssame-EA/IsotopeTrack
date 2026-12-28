# `shown.py`

What the laser window shows, ready to be drawn, copied and saved.

---

## Constants

| Name | Value |
|------|-------|
| `SHORT_NAMES` | `{ALONG: 'Along (µm)', ACROSS: 'Across (µm)'}` |

## Classes

### `Layer`

An isotope, or the ratio of two.

Attributes:
    isotopes (list[str]): The isotope, or the two of a ratio.
    values (np.ndarray): Row and pixel; not a number where nothing was measured.
    low (float): Lower end of the colour scale.
    top (float): Upper end of it.

| Method | Signature | Description |
|--------|-----------|-------------|
| `name` | `(self)` | str: Such as ``"88Sr"`` or ``"88Sr / 43Ca"``. |
| `title` | `(self)` | str: The name with raised mass numbers. |

### `Shown`

An image, or the curves of several isotopes.

Attributes:
    layers (list[Layer]): One for an image, or one for each curve.
    unit (str): Unit of the values, empty for a ratio.
    pixel (float): Width of a pixel in µm.
    spacing (float | None): Distance between the lines in µm; None when they
        are not evenly spaced, then the lines have their names.
    rows (list[str]): Name of each line.
    square (bool): Whether a µm is as long in both directions.
    look (Look): The colours and the scale.
    spot (bool): Whether the laser stayed at one place, so that the pixels are shots.

| Method | Signature | Description |
|--------|-----------|-------------|
| `along` | `(self)` | str: What the horizontal axis shows. |
| `place` | `(self, column)` | str: The middle of a pixel in µm, or its shots. |
| `title` | `(self)` | str: What is shown, with raised mass numbers. |
| `shape` | `(self)` | tuple[int, int]: Number of rows and of pixels in a row. |
| `width` | `(self)` | float: Length of the rows in µm. |
| `height` | `(self)` | float: Height of all rows in µm, or their number when they have no distance. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `kind_of_unit` | `(unit)` | What the Settings call a unit: amounts follow the decimals and the notation there, others do not. |
| `amount` | `(value, unit)` | A value with the decimals and the notation of the Settings. |
| `written` | `(value, unit)` | A value with its unit. |
