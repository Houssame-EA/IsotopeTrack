# `pie_chart/data.py`

What the Pie Chart shows, worked out from the particles.

---

## Constants

| Name | Value |
|------|-------|
| `CHARTS` | `(AMOUNTS, PARTICLES)` |
| `DISPLAY_MODES` | `(SUBPLOTS, SIDE_BY_SIDE, COMBINED)` |
| `DEFAULT_CONFIG` | `{'chart_type': AMOUNTS, 'data_type_display': 'Counts', 'y…` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `isotope_shares` | `(input_data, config)` | How much there is of each isotope in the particles of each sample. |
| `_share` | `(amounts, count, factor)` | The share of an isotope with these amounts: their number (*count*), or their sum. |
| `slice_colors` | `(shares, input_data, config, chosen=True)` | The colour of each isotope, the same in the pies of all samples. |
| `pies` | `(shares, input_data, config)` | The pies of the figure. |
