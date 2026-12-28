# `figures/layout.py`

Where the panels of a figure are on the page, and the text below them.

---

## Constants

| Name | Value |
|------|-------|
| `MAX_PANELS` | `6` |
| `CAPTION_SIZE` | `9.5` |
| `CAPTION_MARGIN` | `0.3` |
| `GROUP_ROW_VIEWS` | `3` |
| `PAIR_GROUPS` | `4` |
| `TALL_GROUPS` | `6` |
| `TALL_KINDS` | `frozenset({'strip', 'ridgeline', 'estimate'})` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `caption_height` | `(caption: str, width: float) → float` | Height in inches the legend needs under a figure *width* inches wide. |
| `story_layout` | `(n: int, caption: str='') → tuple[list[list[float]], list[float], floa` | Place *n* panels above a caption sized to its text. |
| `short_caption` | `(panel: dict) → str` | One short phrase for a panel of an isotope figure: its title. |
| `window_note` | `(s, ctx: FigureContext) → str` | The isotope figure's one closing line: the signal window and the mass-bias state. |
| `caption_text` | `(captions: list[str]) → str` | Write the panels' part of the legend: one paragraph per panel, its letter in bold. |
| `conclusion` | `(s) → str` | The legend's opening paragraph: the finding's title in bold, then what was found. |
| `legend_text` | `(s, panels: str, notes: list[str], checks) → str` | Put the legend together: the conclusion, the checks, then the panels. |
| `arrange` | `(rows, names: list[str], between: bool)` | Choose how a grouped figure is laid out, from what the finding is about. |
| `_lines` | `(rows, n_groups: int, pair_all: bool=False) → list[list[int]]` | Which rows share a line of the page, as lists of row indices. |
| `_line_height` | `(rows, members, n_groups: int) → float` | Height in inches of one line of the page. |
| `rows_layout` | `(rows, n_groups: int, caption: str='', pair_all: bool=False)` | Place grouped rows above the legend. |
| `rows_caption` | `(rows, names: list[str], views=None) → str` | The panels' part of a grouped figure's legend, naming the panel of each group. |
