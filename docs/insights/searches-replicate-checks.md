# `searches/replicate_checks.py`

Whether the replicates of a group agree.

---

## Constants

| Name | Value |
|------|-------|
| `REPLICATE_FOLD` | `1.5` |
| `REPLICATE_RATE_GAP` | `0.15` |
| `REPLICATE_MARGIN` | `2.0` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_replicate_metrics` | `(ctx, indices: list[int], elements: list[str]) → dict` | Summarise each replicate on the measures used to judge agreement. |
| `_disagreement` | `(kind: str, values: list[float]) → tuple[int \| None, float, float] \| N` | Find a replicate that disagrees with its siblings on one measure. |
| `analyse_replicates` | `(ctx, progress=None) → list` | Check that replicates of one material agree, and say which one does not. |
| `_describe_gap` | `(kind: str, gap: float) → str` | Word a replicate gap as a fold or a percentage-point difference. |
| `_replicate_flag_card` | `(group, members, flags, flagged_elements, sample_cfg)` | Build the card for a replicate group with a disagreement. |
| `_replicate_agree_card` | `(group, members, metrics, elements, sample_cfg)` | Build the card for a replicate group whose replicates agree. |
