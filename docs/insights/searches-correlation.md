# `searches/correlation.py`

Elements whose amounts go up and down together.

---

## Constants

| Name | Value |
|------|-------|
| `MIN_ABS_CORRELATION` | `0.5` |
| `MAX_CORRELATION_CARDS` | `4` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `correlated_pairs` | `(ctx, elements) → list[tuple[str, str, dict]]` | Correlate every pair of *elements*, reusing results already computed. |
| `_focus_correlation_card` | `(ctx, pairs, significant, adjusted) → Suggestion` | One card listing the focused element's correlation with every element tested. |
| `analyse_correlation` | `(ctx: AnalysisContext, progress=None) → list[Suggestion]` | Find element pairs that vary together. |
