# `searches/stoichiometry.py`

Two elements with a fixed ratio.

---

## Constants

| Name | Value |
|------|-------|
| `STOICHIOMETRY_MIN_OVERLAP` | `30` |
| `STOICHIOMETRY_MAX_SPREAD` | `0.2` |
| `STOICHIOMETRY_MAX_COUPLING` | `0.4` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_simple_ratio` | `(value: float, max_term: int=4, tolerance: float=0.08) → str \| None` | Name the small whole-number ratio closest to *value*, if one is close. |
| `analyse_stoichiometry` | `(ctx, progress=None) → list` | Find element pairs held at a fixed ratio, the mark of one defined phase. |
