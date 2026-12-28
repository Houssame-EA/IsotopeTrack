# `facts.py`

The card beside the laser image: what is known about its lines, and what the user can set for them.

---

## Constants

| Name | Value |
|------|-------|
| `WIDTH` | `270` |
| `NO_LIMIT` | `-1000000000000.0` |
| `FLATTEST` | `6.0` |
| `UNUSUAL_MS` | `500` |
| `MANY` | `1.02` |
| `NAMES` | `('Lines', 'Shots in a line', 'Scan speed', 'Spectra per p…` |

## Classes

### `FactsCard` *(extends `QWidget`)*

The lines on the stage, their numbers, the colour scale, the delay, the pixels and the region.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Make the card, still without an image. |
| `show_image` | `(self, image, single, typed)` | Tell about another image. |
| `_show_pixels` | `(self, image, row, single)` | Offer a pixel for each spot or shot, with its size. |
| `_delay_typed` | `(self)` |  |
| `limits` | `(self)` | list[float \| None]: The typed ends of the colour scale; None for one that the app chooses. |
| `show_limits` | `(self, limits)` | Show the typed ends of the colour scale of an image. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_fields` | `(inside, name, low, high, digits, tip, count=1)` | Add a row with a name and one or more fields for a number. |
| `_range_of` | `(numbers)` |  |
| `_about_lines` | `(image, row, even)` | How the lines lie, and whether the laser shot more often than planned. |
| `_gases_of` | `(image)` | The flows of the gases in the reaction cell, once for each setting. |
| `_about_delay` | `(image, typed)` | Where the delay is from. |
