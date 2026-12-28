# `ternary/node.py`

The Ternary node of the canvas.

---

## Classes

### `TrianglePlotNode` *(extends `FigureNode`)*

Shows the shares of three isotopes in every particle.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_particles_arrived` | `(self)` | Begin with the three lightest isotopes. |
| `extract_plot_data` | `(self)` | Every sample with its :class:`~results.figures.ternary.data.Points`. |
