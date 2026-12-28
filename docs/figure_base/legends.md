# `legends.py`

Legends of the pyqtgraph figures, whose entries hide what they stand for when they are clicked.

---

## Classes

### `Entry`

An entry of a legend.

Attributes:
    name (str): What it is called, which can be HTML.
    color (str): Its colour.
    key (str): What it stands for, such as a sample; given to the action of a click.
    shape (str): Its mark: ``SQUARE``, ``DOT`` or ``LINE``.
    style (str): How a line is drawn, one of ``marks.LINE_STYLES``.
    hidden (bool): Whether the user has hidden what it stands for.

### `FigureLegend` *(extends `pg.LegendItem`)*

A legend whose entries can be clicked.

| Method | Signature | Description |
|--------|-----------|-------------|
| `add_entries` | `(self, entries, config, on_click=None)` | Add entries, in the font of the figure. |

### `LegendRow` *(extends `FigureLegend`)*

A legend above the plots of a figure, in as many lines as it needs.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self)` |  |
| `_addItemToLayout` | `(self, mark, label)` | Take the mark and the name of an entry; :meth:`fit` gives them their place. |
| `updateSize` | `(self)` | Leave the size to :meth:`fit`. |
| `fit` | `(self, width)` | Write the entries one after the other in lines, in the middle of the figure. |
| `mouseDragEvent` | `(self, event)` | Do nothing: the legend stays above the plots. |

### `Mark` *(extends `pg.graphicsItems.LegendItem.ItemSample`)*

The mark of an entry, in its colour.

Args:
    entry (Entry): The entry.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, entry)` |  |
| `paint` | `(self, painter, *_)` | Draw the mark, pale when what it stands for is hidden. |
| `mouseClickEvent` | `(self, event)` | Do nothing: only an entry with an action answers a click. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `add_legend` | `(plot, config, entries, on_click=None)` | Add a legend in the upper right corner of a plot, in a box that can be moved. |
| `_click` | `(key, action, event)` | Answer a click on an entry with the left button. |
