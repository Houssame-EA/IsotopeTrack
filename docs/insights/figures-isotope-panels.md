# `figures/isotope_panels.py`

The panels and sentences about an isotope ratio.

---

## Constants

| Name | Value |
|------|-------|
| `ZOOM_PAD` | `0.3` |
| `ESTIMATE_LABEL_GROUPS` | `6` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `ratio_lines` | `(natural, axis: str) → dict` | A reference line at the natural ratio on the given axis (``"x"`` or ``"y"``). |
| `used_particles` | `(s, num: str, den: str, extra: str='') → str` | Filter keeping the particles the finding's ratio was measured on. |
| `upper_cut` | `(cut) → float \| None` | The upper end of a recorded signal window, or ``None``. |
| `_cut_rule` | `(s) → str` | The signal window of the finding's ratio as a filter to join on, or nothing. |
| `cut_sentence` | `(s) → str` | Sentence saying which particles a ratio panel keeps, or nothing. |
| `cut_line` | `(s, den: str) → dict` | Vertical lines at the signal window, when the window is on the denominator. |
| `cut_line_sentence` | `(s, den: str) → str` | Sentence explaining the signal-cut line, when the panel draws one. |
| `bias_factor` | `(ctx: FigureContext, num: str, den: str) → float \| None` | Mass-bias correction factor for *num*/*den*, when a reference is set up. |
| `ratio_expression` | `(ctx: FigureContext, num: str, den: str) → str` | The ratio expression the figure plots, corrected for mass bias when it can be. |
| `ratio_label` | `(ctx: FigureContext, num: str, den: str) → str` | Axis name of a ratio, saying when it is corrected. |
| `bias_sentence` | `(ctx: FigureContext, num: str, den: str, natural) → str` | Sentence saying how mass bias was handled. |
| `ratio_signal_panel` | `(ctx: FigureContext, num: str, den: str, title: str, natural, **extra)` | The ratio of each particle against its denominator counts, with the counting band. |
| `band_sentence` | `(den: str, natural, grouped: bool=False) → str` | Sentence explaining the counting band on a ratio-against-signal panel. |
| `spread_sentence` | `(ctx: FigureContext, s, num: str, den: str, grouped: bool=False) → str` | Measured share inside the band and excess scatter, per sample when *grouped*. |
| `drift_check` | `(ctx: FigureContext, s, num: str, den: str) → str` | Check, above the signal cut, whether the ratio still changes with signal. |
| `natural_check` | `(ctx: FigureContext, s, num: str, den: str, natural) → None` | Check how far the (corrected) median ratio sits from the natural ratio. |
| `three_isotope` | `(ctx: FigureContext, s, num: str, den: str, **extra)` | The ²⁰⁸Pb/²⁰⁶Pb against ²⁰⁷Pb/²⁰⁶Pb plot with source references, when Pb allows it. |
| `pooled_rules` | `(table, expr: str, rule: str, rules: list) → list` | Each rule group's value of *expr* with its uncertainty, from its particles pooled. |
| `_zoom` | `(values, sources) → dict` | Axis limits framing group values, their intervals and the reference sources. |
| `estimate_panel` | `(ctx: FigureContext, s, num: str, den: str, natural, check: bool=False` | The ratio of each sample as one value with its 95% interval, and its caption. |
