# `box_plot/data.py`

The values that the Box Plot figure shows, and their order.

---

## Constants

| Name | Value |
|------|-------|
| `SIDE_BY_SIDE` | `'Side by Side'` |
| `BY_SAMPLE` | `'Subplots by sample'` |
| `BY_ISOTOPE` | `'Subplots by isotope'` |
| `LAYOUTS` | `(SIDE_BY_SIDE, BY_SAMPLE, BY_ISOTOPE)` |
| `OLD_LAYOUTS` | `{'Individual Subplots': BY_SAMPLE, 'Grouped by Element': …` |
| `DEFAULT_CONFIG` | `{'data_type_display': 'Counts', 'plot_shape': BOX, 'violi…` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `layout_of` | `(config)` | The way in which several samples are shown. |
| `shown_values` | `(values, config)` | The values that a box is made of, as they stand on the y axis. |
| `samples_in_order` | `(values, sorting, names)` | The samples in the plot of an isotope in the order that the user chose. |
