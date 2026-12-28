# `searches/company.py`

Elements that come together or avoid each other, rare combinations, and the network of all elements.

---

## Constants

| Name | Value |
|------|-------|
| `COOCCURRENCE_MIN_CONFIDENCE` | `0.8` |
| `COOCCURRENCE_MIN_LIFT` | `1.5` |
| `COOCCURRENCE_AVOID_RATIO` | `0.25` |
| `RARE_MAX_COUNT` | `25` |
| `RARE_MIN_COUNT` | `3` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `analyse_cooccurrence` | `(ctx, progress=None) → list` | Find elements that turn up together, or avoid each other, more than chance allows. |
| `analyse_rare` | `(ctx, progress=None) → list` | Point out elements found in only a handful of particles. |
| `analyse_network` | `(ctx, progress=None) → list` | Find a connected group of four or more mutually correlated elements. |
