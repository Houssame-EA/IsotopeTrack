# `export.py`

Saving a figure in a file, and copying it.

---

## Constants

| Name | Value |
|------|-------|
| `BACKGROUNDS` | `{AS_SHOWN: None, WHITE: '#FFFFFF', CLEAR: '#00000000', BL…` |
| `SEPARATORS` | `{'Comma (,)': ',', 'Semicolon (;)': ';', 'Tab': '\t'}` |

## Classes

### `Export`

What the user chose for a file.

Attributes:
    kind (str): The kind of file.
    name (str): Its name, without its ending.
    dpi (int): Dots per inch of a picture from Matplotlib.
    scale (int): Size of a picture from pyqtgraph, as a multiple of that on the screen.
    size (tuple | None): Its width and height in pixels, instead.
    background (QColor | None): Its background, or None for that of the figure.
    separator (str): What stands between the columns of a table.
    index (bool): Whether the rows of a table are numbered.
    digits (int): Digits after the point in a table.

| Method | Signature | Description |
|--------|-----------|-------------|
| `ending` | `(self)` | str: The ending of the name of the file. |

### `ExportDialog` *(extends `QDialog`)*

Asks for the kind of file that a figure is saved in, and for what counts for that kind.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, name, formats, by_dpi=False, config=None, parent=None)` | Make the window. |
| `_box` | `(layout, title)` | Add an empty box and give the form in it. |
| `_add_picture_box` | `(self, layout, config)` | Add the size and the background of a picture. |
| `_add_table_box` | `(self, layout)` | Add how a table is written. |
| `_number` | `(low, high, value, suffix)` | Make a field for a number. |
| `_follow` | `(self)` | Show only what counts for the chosen kind of file. |
| `collect` | `(self)` | What the user chose, as an :class:`Export`. |

### `_VectorExporter` *(extends `Exporter`)*

Writes a pyqtgraph figure, or one plot of it, in a PDF or SVG file of its size.

The SVG writer of pyqtgraph does not know the round marks of the legends.

| Method | Signature | Description |
|--------|-----------|-------------|
| `export` | `(self, path, background, kind)` | Write the file. |
| `_pdf` | `(path, page, dots)` | What writes a PDF file with one page. |
| `_svg` | `(path, page, dots)` | What writes an SVG file. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `export_plots` | `(canvas, parent, name, table=None, plot=None)` | Save a pyqtgraph figure, or one plot of it, in a file that the user chooses. |
| `export_figure` | `(figure, parent, name, table=None, config=None)` | Save a Matplotlib figure in a file that the user chooses. |
| `copy_figure_to_clipboard` | `(widget)` | Copy a figure as a picture, as it is on the screen. |
| `_formats` | `(pictures, table)` | The kinds of files that a figure can be saved in; a table only when it has one. |
| `_export` | `(dialog, save, table)` | Ask for the kind of file and for its place, save it, and tell the user whether that worked. |
