# `histogram/data.py`

The values that the Histogram figure shows.

---

## Constants

| Name | Value |
|------|-------|
| `CURVES` | `(SMOOTH, LOG_NORMAL, NORMAL)` |
| `GEOMETRIC_WIDTH` | `0.1` |
| `DEFAULT_CONFIG` | `{'data_type_display': 'Counts', 'y_axis_unit': 'count', '…` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `groups_of` | `(config)` | The groups whose isotopes are added up in each particle. |
| `values_of` | `(input_data, config)` | The values of each isotope or group in each sample. |
