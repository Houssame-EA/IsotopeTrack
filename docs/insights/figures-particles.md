# `figures/particles.py`

The figures about the particles: what they are made of, their sizes, rare and large ones.

---

## Constants

| Name | Value |
|------|-------|
| `MATRIX_ELEMENTS` | `8` |
| `MOST_SHOWN` | `12` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_company` | `(ctx: FigureContext, focus, limit: int=MATRIX_ELEMENTS) → str` | The elements most often found in the particles carrying the *focus* elements. |
| `cooccurrence_story` | `(s, ctx)` |  |
| `rare_story` | `(s, ctx)` |  |
| `distribution_story` | `(s, ctx)` |  |
| `size_trend_story` | `(s, ctx)` |  |
| `composition_story` | `(s, ctx)` |  |
| `outlier_story` | `(s, ctx)` |  |
