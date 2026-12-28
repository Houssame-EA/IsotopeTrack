# `scatters.py`

Dots of the pyqtgraph figures, in one colour or coloured by the amount of an isotope.

---

## Constants

| Name | Value |
|------|-------|
| `ONLY_SAMPLE` | `('single_sample_color',)` |
| `COLORS` | `pg.colormap.get('viridis')` |
| `WITHOUT` | `'#B4B4B4'` |

## Classes

### `ColorScale`

The colours of the amounts of an isotope, on a logarithmic scale.

Args:
    amounts (Iterable[numpy.ndarray]): All amounts that are shown; those
        that are not above 0 do not count.

Attributes:
    low (float): The logarithm of the lowest amount.
    high (float): The logarithm of the highest amount.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, amounts)` |  |
| `__bool__` | `(self)` | Whether there are different amounts to tell apart. |
| `brushes` | `(self, amounts, strength)` | The brush for each amount. |

### `ColorBar` *(extends `pg.GraphicsWidget`)*

The colours of a scale beside the plots, with the amounts that they stand for.

Args:
    scale (ColorScale): The scale.
    title (str): What the amounts are of, which can be HTML.
    config (dict): The settings of the figure, for the font.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, scale, title, config)` |  |
| `place` | `(self, top, bottom)` | Stand beside the plots. |
| `paint` | `(self, painter, *_)` | Draw the colours. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `about_colors` | `(scale, shown, isotope)` | What the user has to know about the colours of the dots. |
| `add_points` | `(plot, x, y, config, color, size, amounts=None, scale=None, key=None)` | Draw a dot for each particle. |
