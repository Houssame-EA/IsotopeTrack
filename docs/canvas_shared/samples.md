# `samples.py`

The samples that the nodes of the canvas can choose from, and their dilutions.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `window_label` | `(w)` | Label of a window inside batch sample names, e.g. ``W2 (B7-8)``. |
| `project_key` | `(label)` | Project name inside a window label (``W2 (B7-8)`` → ``b7-8``), or None. |
| `available_samples` | `(parent_window, wf)` | Samples a sample node can choose from: its batch input's, else the main window's. |
| `main_windows` | `()` | Return every visible MainWindow in this process. |
| `concentration_meta_of` | `(window, sample_name)` | Build the per sample concentration metadata for a source window. |
| `sample_dilutions_for` | `(node, samples)` | The dilution a sample node uses for each sample it lists. |
| `sample_particle_counts` | `(parent_window, samples, batch_particle_data=None)` | Particles per sample, for showing next to each name in the selectors. |
| `suggest_group_name` | `(names)` | A group name for several samples: their shared replicate root or common prefix. |
| `count_text` | `(n)` | Short particle count for a sample row. |
