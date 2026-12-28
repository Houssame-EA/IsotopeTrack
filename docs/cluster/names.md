# `names.py`

The names of the clusters, their size and their order.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `cluster_label_short` | `(cid)` | Return a user-facing display tag for a cluster ID. |
| `cluster_per_ml_value` | `(cd, input_data)` | Convert a cluster's particle count to particles per mL. |
| `_cluster_size_str` | `(cd, cfg, input_data, renderer=Renderer.MATHTEXT)` | Return the size annotation for a cluster honouring the y-axis unit. |
| `build_cluster_label` | `(cd, threshold_pct=0.1, max_elems=5, include_count=True, label_mode='S` | Build a "Fe, O, Si (1,234)" style row label from a cluster's |
| `cluster_primary` | `(cd)` | Return the primary dominant element of a cluster. |
| `order_clusters` | `(char_for_algo, group_by_dominant=True)` | Return cluster IDs in display order. |
| `write_cluster_names` | `(characterisation, cfg)` | Write the names shown for the clusters from what they are made of. |
