# `searches/outliers.py`

Particles that are much larger, or made differently, than the others.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_analyse_outlier` | `(ctx: AnalysisContext, progress=None) → list[Suggestion]` | Find elements with a detached population of unusually high particles. |
| `_analyse_joint_outlier` | `(ctx: AnalysisContext, progress=None) → list[Suggestion]` | Find particles that are extreme in more than one element at once. |
| `analyse_outliers` | `(ctx: AnalysisContext, progress=None) → list[Suggestion]` | Run every anomaly test the outlier category covers. |
