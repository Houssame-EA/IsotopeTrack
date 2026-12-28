# `correlation/node.py`

The Correlation node of the canvas.

---

## Classes

### `CorrelationPlotNode` *(extends `FigureNode`)*

Shows how two isotopes go together in the particles that hold both.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_particles_arrived` | `(self)` | Take the first two isotopes when none are chosen yet. |
| `extract_plot_data` | `(self)` | Where the particles of every sample stand, see :func:`~results.figures.correlation.data.points_of`. |
| `extract_amounts` | `(self)` | The amounts of the isotopes of both axes in every sample, for the comparison of the samples. |
| `extract_top_pairs` | `(self)` | The pairs of isotopes that go together best over all samples, see ``data.top_pairs``. |
