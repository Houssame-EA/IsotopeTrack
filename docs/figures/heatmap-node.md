# `heatmap/node.py`

The Heatmap node of the canvas.

---

## Classes

### `HeatmapPlotNode` *(extends `FigureNode`)*

Shows what the particles of each combination of isotopes hold.

| Method | Signature | Description |
|--------|-----------|-------------|
| `classifier_denominator` | `(self)` | Which particles of a group count in a cell, a ``classifier_view.DENOMINATOR_…``. |
| `panel_groups` | `(self)` | The groups that can have a heatmap of their own, in the order of the classifier. |
| `panel_group` | `(self)` | The group that is shown for every sample, or None without groups. |
| `extract_plot_data` | `(self)` | The rows of the sample, or of each sample. |
| `extract_panel_data` | `(self)` | The rows of every group of the classifier, from the particles of the group. |
| `_group_rows` | `(self, particles, field, factor)` | A row for each group of the classifier. |
| `panel_title` | `(self, group)` | What a group is called in the figure. |
