# `layouts.py`

The ways in which a figure can show several samples.

---

## Constants

| Name | Value |
|------|-------|
| `OVERLAID` | `'Overlaid (Different Colors)'` |
| `ONE_ROW` | `'Side by Side Subplots'` |
| `SUBPLOTS` | `'Individual Subplots'` |
| `LAYOUTS` | `(OVERLAID, ONE_ROW, SUBPLOTS)` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `layout_of` | `(config)` | The way that the user chose, or ``OVERLAID`` for the names that older versions had. |
