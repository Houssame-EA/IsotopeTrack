# `molar_ratio/node.py`

The Molar Ratio node of the canvas.

---

## Classes

### `MolarRatioPlotNode` *(extends `FigureNode`)*

Shows the ratio of two isotopes in the particles that hold both.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_particles_arrived` | `(self)` | Take the first two isotopes when none are chosen yet. |
| `extract_plot_data` | `(self)` | The ratio of the two isotopes in each particle that holds both. |
