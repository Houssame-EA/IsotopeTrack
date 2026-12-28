# `matrix/node.py`

The Correlation Matrix node of the canvas.

---

## Classes

### `CorrelationMatrixNode` *(extends `FigureNode`)*

Correlates the isotopes of the particles with each other.

| Method | Signature | Description |
|--------|-----------|-------------|
| `classifier_scope` | `(self)` | Which isotopes a group counts, a ``classifier_view.SCOPE_…``. |
| `panel_groups` | `(self)` | The groups that can have a matrix of their own. |
| `panel_group` | `(self)` | The group that is shown for every sample, or None without groups. |
| `extract_plot_data` | `(self)` | The matrix of the sample, or of each sample. |
| `extract_panel_data` | `(self)` | A matrix for every group of the classifier, from the particles of the group. |
| `_matrix_of` | `(self, particles)` | The matrix of the particles of a sample. |
| `_mixed_matrix` | `(self, particles, field)` | The matrix with the isotopes first and then the groups of the classifier. |
| `_panels_of` | `(self, particles)` | The matrix of every group, from the isotopes that its particles hold. |
| `_correlated` | `(self, columns, labels, particles)` | Correlate the columns with the settings of the figure. |
