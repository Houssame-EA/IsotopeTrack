# `isotope_ratio/node.py`

The Isotope Ratio node of the canvas.

---

## Classes

### `IsotopicRatioPlotNode` *(extends `FigureNode`)*

Shows the ratio of two isotopes in the particles that hold both.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_particles_arrived` | `(self)` | Take the first two isotopes when none are chosen yet. |
| `extract_plot_data` | `(self)` | The ratios of every sample, see :func:`~results.figures.isotope_ratio.data.ratios_of`. |
| `correction_key` | `(self, sample)` | The name under which the correction of a sample is kept; None for all samples together. |
| `_has_setup` | `(self)` |  |
| `windows` | `(self)` | The main window of the figure, and after it the others that are open. |
| `_measured_elsewhere` | `(self, sample, above, below)` |  |
| `reference_ratios` | `(self)` | The ratio of the two isotopes in nature, and the one of their calibrations. |
