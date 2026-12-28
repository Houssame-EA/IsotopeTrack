# `figures/samples.py`

The figures that compare samples: amounts, replicates, a signature, a series, changes in time.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `comparison_story` | `(s, ctx)` |  |
| `replicates_story` | `(s, ctx)` |  |
| `signature_story` | `(s, ctx)` |  |
| `share_size_sentence` | `(ctx: FigureContext, el: str, rule: str='') → str` | Measured detected share by size class, adding a check on its trend. |
| `series_story` | `(s, ctx)` |  |
| `series_layout` | `(caption: str) → tuple[list[list[float]], list[float], float, float]` | Place the series page's two bar charts and its map above the legend. |
| `time_story` | `(s, ctx)` |  |
