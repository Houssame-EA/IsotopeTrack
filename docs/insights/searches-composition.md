# `searches/composition.py`

What the particles are made of: the usual combinations, three elements together, one or several elements.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `analyse_composition` | `(ctx: AnalysisContext, progress=None) → list[Suggestion]` | Summarise which element combinations particles actually contain. |
| `_focus_composition` | `(ctx: AnalysisContext, combos: dict) → list[Suggestion]` | What the focused element comes with: its particles' element combinations. |
| `analyse_ternary` | `(ctx, progress=None) → list` | Suggest a ternary plot for the most common three-element particles. |
| `analyse_single_multi` | `(ctx, progress=None) → list` | Contrast elements found alone with elements found in mixtures. |
