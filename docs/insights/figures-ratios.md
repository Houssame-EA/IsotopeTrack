# `figures/ratios.py`

The figures about two elements with a fixed ratio, or with two ratios.

---

## Constants

| Name | Value |
|------|-------|
| `SAME_RATIO` | `1.5` |
| `CIRCULAR_SHARE` | `0.5` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `stoichiometry_story` | `(s, ctx)` |  |
| `ratio_split_story` | `(s, ctx)` |  |
| `where_most` | `(ctx: FigureContext, x: str, y: str, rule: str, x_label: str, y_label:` | The panel showing where most particles of an X–Y cloud sit, with its caption. |
| `size_is_circular` | `(ctx: FigureContext, xa: str, xb: str, rule: str) → float \| None` | Median share of the particle amount that two plotted elements make up, when it is large. |
