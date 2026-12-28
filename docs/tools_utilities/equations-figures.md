# `equations_figures.py`

The pictures of the Equations window.

That of the Sensitivity is drawn from the numbers of the worked example, in the
colours of the theme and for the pixels of the screen. Those of the Transport
Rate are files in ``images/``, each with its source and how to read it.

---

## Constants

| Name | Value |
|------|-------|
| `SELENIUM` | `((0, 0), (2, 4824), (5, 12059), (10, 24118), (20, 48236))` |
| `BLANK_SPREAD` | `456` |
| `METHODS` | `f'''\n<p>Diameters of the same silver particles with the …` |
| `ERRORS` | `'\n<p>What a wrong transport efficiency (TE) does to the …` |

## Classes

### `Ink`

The colours of a picture.

Attributes:
    text (str): Of titles and values.
    soft (str): Of axes and notes.
    line (str): Of thin lines.
    ground (str): Behind the picture.
    blue (str): Of the first series.
    orange (str): Of the second one.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self)` |  |

### `EquationFigure` *(extends `QWidget`)*

A picture on a card. It is drawn again for another width, another screen and another theme.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, draw, height, about, parent=None)` | Make the card; the picture is drawn when the card is shown. |
| `sizeHint` | `(self)` | As wide as it can be. |
| `resizeEvent` | `(self, event)` | Draw the picture for the new width, as soon as the width stays the same. |
| `_renew` | `(self, *_)` |  |
| `_render` | `(self)` | The picture as an image with the pixels of the screen, None when it cannot be drawn. |
| `paintEvent` | `(self, _event)` | Draw the card, and the picture on it. |

### `SavedFigure` *(extends `QWidget`)*

A picture from a file, with all its pixels, and a text below it.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, file, about, below, parent=None)` | Load the picture. |
| `paintEvent` | `(self, _event)` | Draw the picture on a white card, smaller when the window is narrow. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `draw_sensitivity` | `(figure, ink)` | The slope of the standards, and the limits that follow from the noise of the blank. |
| `_axes` | `(axes, ink, title, below, beside)` | The look of a plot: its title at the left, and no lines but the two axes. |
| `_spaced` | `(number)` | A whole number with a space between the thousands, as in the texts of the window. |
| `figures_of` | `(topic)` | The pictures of a page of the Equations window. |
