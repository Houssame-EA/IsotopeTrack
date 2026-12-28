# `heatmap/drawing.py`

How the rows of a Heatmap are drawn, for its window and for the Clustering overview.

---

## Classes

### `Panel`

One heatmap of a figure.

Attributes:
    title (str): What stands above it.
    rows (dict): Its rows, see :mod:`~results.figures.heatmap.data`.
    sample (str | None): The sample that it shows alone.
    marks (dict): Row → the colours of the line below its name.
    groups (bool): Whether the rows are groups with names of their own,
        not combinations of isotopes.

### `Heatmaps`

The heatmaps of a figure, with the same columns and the same colours.

Args:
    panels (list[Panel]): What each shows.
    config (dict): The settings of the figure.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, panels, config)` |  |
| `row_name` | `(self, panel, key)` | The name of a row: its isotopes or its group, and the number of its particles. |
| `draw` | `(self, place, axes)` | Draw one of the heatmaps. |
| `label` | `(self)` | What the colours stand for. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `draw_heatmap` | `(figure, axes, panel, config)` | Draw one heatmap with a colour scale of its own. |
