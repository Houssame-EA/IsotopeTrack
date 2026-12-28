# `concentration/data.py`

What the Concentration figure shows, worked out from the particles.

---

## Constants

| Name | Value |
|------|-------|
| `AVERAGES` | `('Mean', 'Median', 'Geometric Mean')` |
| `COLORS` | `('#3B82F6', '#EF4444', '#10B981', '#F59E0B', '#8B5CF6', '…` |
| `DEFAULT_CONFIG` | `{'data_type_display': 'Counts', 'aggregation': 'Mean', 'l…` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `average` | `(values, method)` | The average of the amounts above 0, or 0 without any. |
| `comparison` | `(input_data, config)` | The amounts of every isotope in the particles of each sample. |
