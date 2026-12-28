# `searches/signature.py`

Elements and combinations that tell one sample from the others.

---

## Constants

| Name | Value |
|------|-------|
| `SIGNATURE_ABSENCE_RATIO` | `0.3` |
| `SIGNATURE_MIN_COMBO_GAP` | `0.12` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `analyse_signature` | `(ctx: AnalysisContext, progress=None) → list[Suggestion]` | Find what one group of samples contains that another does not. |
| `_signature_combination` | `(ctx: AnalysisContext, groups) → Suggestion \| None` | Find an element combination that belongs to one group alone. |
