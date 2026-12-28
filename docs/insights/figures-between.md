# `figures/between.py`

What is said about the difference between groups or clusters, measured on the particles.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_group_values` | `(ctx: FigureContext, expr: str, rule: str, names: list[str])` | ``(group, values)`` of *expr* among the particles passing *rule*, per group. |
| `_medians_between` | `(ctx: FigureContext, expr: str, rule: str, what: str, names: list[str]` | Compare a value's median between groups, adding a check; return the sentence. |
| `_correlation_between` | `(ctx: FigureContext, a: str, b: str, names: list[str]) → str` | Rank correlation of two elements in each group, adding a check; return the sentence. |
| `between_groups` | `(s, ctx: FigureContext, design, names: list[str]) → str` | The legend sentence comparing the finding between groups, with its check. |
| `cluster_compare` | `(s, ctx: FigureContext, design) → tuple[dict, str] \| None` | One box per cluster of the finding's own measure, so every cluster is compared. |
| `described_between` | `(s, ctx: FigureContext, design, names: list[str]) → str` | The legend sentence comparing groups; for clusters it describes, and checks nothing. |
| `overlay_clusters` | `(story, clusters: list[str], focus: str, hidden: list[str] \| None=None` | Every panel showing all clusters together, one colour per cluster. |
| `single_focus` | `(ctx: FigureContext) → str` | The one cluster a finding from a Clustering node holds in, or ``""``. |
| `only_group` | `(table, name: str)` | A copy of *table* holding only the particles of group *name*, so its numbers are that group's. |
| `for_clusters` | `(s, ctx: FigureContext, design, story, names) → list` | Lay a finding from a Clustering node out with every cluster in the same panels. |
