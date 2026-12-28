# `searches/ratio_split.py`

Two elements with another ratio in the particles that also carry a third one.

---

## Constants

| Name | Value |
|------|-------|
| `RATIO_SPLIT_MIN_PARTICLES` | `30` |
| `RATIO_SPLIT_MIN_FOLD` | `1.5` |
| `RATIO_SPLIT_MAX_ELEMENTS` | `12` |
| `RATIO_SPLIT_WITH_COLOR` | `'#c2410c'` |
| `RATIO_SPLIT_WITHOUT_COLOR` | `'#64748b'` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `ratio_split_rules` | `(c: str) → dict` | Grouping rules splitting particles by whether they carry *c*. |
| `ratio_split_panel` | `(a: str, b: str, c: str) → dict` | The scatter that shows a ratio split: a/b against b, with and without c in two colours. |
| `analyse_ratio_split` | `(ctx, progress=None) → list` | Find element ratios that take two values depending on whether a third element is present. |
