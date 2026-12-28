# `composition/data.py`

What the Composition figure shows, worked out from the particles.

---

## Constants

| Name | Value |
|------|-------|
| `ANALYSES` | `(SINGLE_MULTIPLE, COMBINATIONS)` |
| `DISPLAY_MODES` | `(SUBPLOTS, SIDE_BY_SIDE, COMBINED)` |
| `DEFAULT_CONFIG` | `{'analysis_type': SINGLE_MULTIPLE, 'data_type_display': '…` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `combination_shares` | `(input_data, config)` | How many particles hold each combination of isotopes, and how much of them. |
| `shown` | `(shares, config)` | What the pie of a sample shows: combinations, or those of one isotope against the others. |
| `slice_colors` | `(shares, config, chosen=True)` | The colour of each combination, the same in the pies of all samples. |
| `pies` | `(shares, input_data, config)` | The pies of the figure. |
| `_name` | `(key, config)` | What is written for a slice. |
