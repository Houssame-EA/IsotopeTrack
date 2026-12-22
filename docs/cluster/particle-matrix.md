# `particle_matrix.py`

The particle matrix that ② Cluster, ③ Clusters and the sweep all start from.

---

## Constants

| Name | Value |
|------|-------|
| `SHARES` | `('Element Mass %', 'Particle Mass %', 'Element Mole %', '…` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `particle_matrix` | `(particles, data_type, data_key, elements)` | One row per particle and one column per element. |
| `common_types` | `(matrix, min_count)` | Which particles have a combination of elements that is common enough. |
