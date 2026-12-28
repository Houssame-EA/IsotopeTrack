# `figures/group_rows.py`

The same panel for each group of samples, one group per row or all in one.

---

## Constants

| Name | Value |
|------|-------|
| `OVERLAY_KINDS` | `frozenset({'histogram', 'ecdf', 'box', 'violin', 'bar', '…` |
| `MAX_SPLIT_GROUPS` | `3` |
| `MAX_GROUP_ROWS` | `4` |
| `XY_KINDS` | `frozenset({'scatter', 'hexbin', 'density', 'contour'})` |
| `RANGE_AXES` | `{'histogram': (('value', 'x'),), 'ecdf': (('value', 'x'),…` |
| `MANY_GROUPS` | `4` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `group_names` | `(ctx: FigureContext) → list[str]` | The groups the figure compares: the samples of its table, when there are two or more. |
| `for_group` | `(panel: dict, name: str) → dict` | A copy of *panel* showing only the particles of group *name*. |
| `_axis_range` | `(values: np.ndarray, log: bool) → tuple[float, float] \| None` | A padded range covering *values*, in log or linear terms. |
| `same_ranges` | `(ctx: FigureContext, panels: list[dict]) → list[dict]` | Give the per-group copies of a panel the same axis ranges. |
| `as_ridges` | `(panel: dict) → dict` | A histogram panel redrawn as one ridge per group. |
| `by_groups` | `(story: list, names: list[str], ctx: FigureContext \| None=None) → list` | Lay a story out to compare groups. |
