# `figures/types.py`

The figures about types of particles and about clusters.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_type_definition` | `(s) → dict` | The particle-type definition carried by a types card. |
| `_type_panels` | `(s, definition, title)` | The card's own PCA panel, retitled for the story. |
| `left_out` | `(ctx: FigureContext) → list[str]` | The groups of particles a Clustering node left out, hidden from cluster figures. |
| `cluster_word` | `(ctx: FigureContext) → str` | What one group of a cluster figure is: a cluster, or a cluster in one sample. |
| `clusters_story` | `(s, ctx)` | How a Clustering node made its clusters: its own map and tree, their make-up and size. |
| `types_overview_story` | `(s, ctx)` |  |
| `particle_type_story` | `(s, ctx)` |  |
