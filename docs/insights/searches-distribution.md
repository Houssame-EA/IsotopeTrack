# `searches/distribution.py`

Elements with two groups of particle sizes, and the quantities worth a histogram.

---

## Constants

| Name | Value |
|------|-------|
| `BIMODALITY_SCAN_ORDER` | `('element_diameter_nm', 'particle_diameter_nm', 'element_…` |
| `MAX_BIMODALITY_CARDS` | `3` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_scan_bimodality` | `(ctx: AnalysisContext, progress=None) → list[Suggestion]` | Look for elements whose measurements fall into two separate populations. |
| `analyse_distribution` | `(ctx: AnalysisContext, progress=None) → list[Suggestion]` | Describe the shape and spread of individual element distributions. |
