# `histogram/node.py`

The Histogram node of the canvas.

---

## Classes

### `HistogramPlotNode` *(extends `FigureNode`)*

Shows how the values of the isotopes are spread among the particles.

| Method | Signature | Description |
|--------|-----------|-------------|
| `extract_plot_data` | `(self)` | The values of each isotope in each sample, see :func:`~results.figures.histogram.data.values_of`. |
| `extract_limits` | `(self)` | The detection limit of each isotope in each sample, when the user wants to see them. |
