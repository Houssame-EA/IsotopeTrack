# `figures/panels.py`

The panels that many figures share, with their captions.

---

## Constants

| Name | Value |
|------|-------|
| `SHARE_NOTE` | `' Each bar is labelled with its share and carries its 95%…` |
| `WITH_COLOR` | `'#c2410c'` |
| `WITHOUT_COLOR` | `'#64748b'` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `figure_panel` | `(kind: str, title: str, **settings) → dict` | One panel's settings, before it is given a place on the page. |
| `histogram_panel` | `(ctx: FigureContext, prefix: str, label: str, title: str='', **extra) ` | Histogram of one element in one quantity, with its detection limit marked. |
| `with_and_without` | `(label: str, other: str) → dict` | Grouping rules splitting particles by whether they carry *other*. |
| `detail_of` | `(s, label: str, default: str='') → str` | Return one of a finding's numbers by its label, or *default*. |
| `significance_settings` | `(groups: int, log_values: bool=True) → dict` | Significance test settings for a panel comparing *groups* groups. |
| `significance_sentence` | `(groups: int, what: str, log_values: bool=True) → str` | One sentence naming the test a panel shows and how to read it. |
| `_crust_known` | `(minor: str, major: str) → bool` | Whether the upper crust gives a ratio for *minor* to *major*. |
| `can_check` | `(ctx: FigureContext, major: str, minor: str) → bool` | Whether a detectability check of *minor* in *major* particles can be drawn. |
| `detection_box` | `(ctx: FigureContext, major: str, minor: str, title: str, **grouping) →` | Box plot of the major element's mass with the mass needed to see *minor*. |
| `detection_caption` | `(major: str, minor: str) → str` | Sentence explaining a detectability panel. |
| `strip_panel` | `(ctx: FigureContext, el: str, title: str, by: str='sample') → dict` | Every particle as a dot per sample, coloured by its element combination. |
| `strip_caption` | `(el: str) → str` | Sentence explaining a bubble dot plot. |
| `minerals_for` | `(elements) → list[str]` | Reference minerals holding at least two of *elements*, for a ternary. |
| `size_box` | `(ctx: FigureContext, value: str, title: str, y_label: str, rule: str='` | Box plot of *value* in small, medium and large particles. |
| `size_sentence` | `(ctx: FigureContext, value: str, what: str, rule: str='') → str` | Measured medians by size class and whether they differ, adding a check. |
| `size_caption` | `(what: str) → str` | Sentence explaining a size-class panel. |
| `coincidence_sentence` | `(ctx: FigureContext, a: str, b: str) → str` | Co-detections against chance coincidence of two particles, adding a check. |
