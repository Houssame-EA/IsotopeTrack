# `searches/sizes.py`

Particles near the detection limit, and elements that depend on the size of the particle.

---

## Constants

| Name | Value |
|------|-------|
| `DETECTION_LIMIT_MIN_SHARE` | `0.15` |
| `SIZE_TREND_MIN_RHO` | `0.3` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `analyse_detection_limit` | `(ctx, progress=None) → list` | Flag distributions cut off by the detection limit. |
| `analyse_size_composition` | `(ctx, progress=None) → list` | Find elements whose share of a particle changes with particle size. |
