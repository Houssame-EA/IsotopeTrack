# `node.py`

The node of a figure on the results canvas.

---

## Classes

### `FigureNode` *(extends `WorkflowNode`)*

The settings of a figure and the particles that reach it.

A figure gives its ``node_type``, its ``title`` and the settings that a new
one starts with in ``DEFAULT_CONFIG``, and has the methods that work out
what it shows.

Every window of a figure has settings of its own, which stand in ``config``
while such a method runs. That works for the methods named ``extract_…``,
``classifier_…`` and ``panel_…``, see
:class:`~results.canvas.figure_windows.FigureView`. A method with another
name sees the settings of the node, which the user cannot change.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent_window=None)` | Make the node, still without particles. |
| `process_data` | `(self, input_data)` | Take the particles that reach the node, in the chosen units, and draw them. |
| `_particles_arrived` | `(self)` | Complete the settings from the particles, before the figure is drawn. |
| `classifier_role` | `(self)` | How the groups of a classifier are shown, a ``classifier_view.ROLE_…``. |
| `classifier_scope` | `(self)` | Which isotopes of a particle count for its group, a ``classifier_view.SCOPE_…``. |
