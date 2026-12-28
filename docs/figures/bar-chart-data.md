# `bar_chart/data.py`

The numbers of particles that the Element Bar Chart figure shows.

---

## Constants

| Name | Value |
|------|-------|
| `GROUPED` | `'Grouped Bars (Side by Side)'` |
| `BY_SAMPLE` | `'By Sample (Element Colors)'` |
| `STACKED` | `'Stacked Bars'` |
| `LAYOUTS` | `(GROUPED, BY_SAMPLE, SUBPLOTS, ONE_ROW, STACKED)` |
| `DEFAULT_CONFIG` | `{'show_values': True, 'sort_bars': UNSORTED, 'y_axis_unit…` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `layout_of` | `(config)` | The way in which several samples are shown. |
| `particles_with` | `(input_data, role)` | How many particles of each sample hold each isotope. |
