# `searches/comparison.py`

How much of an element there is, compared between samples or groups of replicates.

---

## Constants

| Name | Value |
|------|-------|
| `MIN_GROUP_FOLD` | `1.5` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `comparison_groups` | `(ctx: AnalysisContext) → list[tuple[ReplicateGroup, list[int]]]` | List the replicate groups available for a between-group comparison. |
| `group_selection` | `(groups) → dict` | Samples and selector grouping for a card about some replicate groups. |
| `analyse_comparison` | `(ctx: AnalysisContext, progress=None) → list[Suggestion]` | Find elements whose signal differs between replicate groups. |
| `group_rates` | `(ctx: AnalysisContext, mask: np.ndarray, indices: list[int]) → tuple[f` | Summarise how often *mask* is true across one group's replicates. |
