# `bins.py`

The bins of a histogram.

---

## Constants

| Name | Value |
|------|-------|
| `MOST_BINS` | `20000` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `bin_edges` | `(values, width, log=False, geometric=True)` | The edges of bins that hold all values, on multiples of their width. |
| `shared_edges` | `(groups, width, log=False, geometric=True)` | The edges of bins for several groups of values, so that their bars can be compared. |
