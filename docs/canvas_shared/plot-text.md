# `plot_text.py`

How the texts of a pyqtgraph plot look: its title, its axes and its legend.

---

## Constants

| Name | Value |
|------|-------|
| `SIDES` | `('bottom', 'left')` |

## Classes

### `TextStyle`

A font with its size and colour.

Attributes:
    family (str): Name of the font.
    size (float): Its size, in points.
    bold (bool): Whether it is bold.
    italic (bool): Whether it is italic.
    color (str): Its colour, such as ``"#000000"``.

| Method | Signature | Description |
|--------|-----------|-------------|
| `of_axis` | `(cls, axis, **usual)` | The style that the name of an axis is written in. |
| `font` | `(self)` | QFont: The font, for what is drawn with Qt. |
| `for_label` | `(self)` | dict: The style of a text in a plot, for ``pyqtgraph.LabelItem.setText``. |
| `for_axis` | `(self)` | dict: The style of the name of an axis, for ``pyqtgraph.AxisItem.setLabel``. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `write_title` | `(plot, text, style)` | Write the title of a plot. |
| `write_axis_name` | `(plot, side, text, style, unit=None)` | Write what an axis shows, in the units that the user chose. |
| `style_legend` | `(legend, style)` | Write the names in a legend in another style. |
| `style_plot` | `(plot, style, title_style=None, legend_style=None, title=None, names=N` | Write all texts of a plot in another style. |
