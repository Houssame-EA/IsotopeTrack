# `searches/isotope_ratios.py`

Isotope ratios that differ from nature, inside a material or between groups.

---

## Constants

| Name | Value |
|------|-------|
| `ISOTOPE_ABUNDANCE_GAP` | `0.25` |
| `ISOTOPE_GROUP_MIN_GAP` | `0.02` |
| `ISOTOPE_REPLICATE_PARTICLES` | `10` |
| `ISOTOPE_MODE_SEPARATION` | `0.01` |
| `ISOTOPE_TRACK_MIN_RHO` | `0.4` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `analyse_isotope_ratios` | `(ctx, progress=None) → list` | Examine every isotope ratio within one material. |
| `analyse_isotope_groups` | `(ctx, progress=None) → list` | Compare each isotope ratio between replicate groups. |
