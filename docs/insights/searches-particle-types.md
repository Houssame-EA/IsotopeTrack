# `searches/particle_types.py`

Types of particles, found by clustering and kept only when they are stable.

---

## Constants

| Name | Value |
|------|-------|
| `TYPES_MIN_PARTICLES` | `300` |
| `TYPES_MAX_ELEMENTS` | `10` |
| `TYPES_FIT_SIZE` | `4000` |
| `TYPES_MIN_SILHOUETTE` | `0.25` |
| `TYPES_BOOTSTRAP` | `20` |
| `TYPES_MIN_JACCARD` | `0.75` |
| `TYPES_MIN_SHARE` | `0.03` |
| `TYPES_PCA_FACTOR` | `1.5` |
| `TYPE_COLORS` | `('#3B82F6', '#10B981', '#F59E0B', '#EF4444', '#8B5CF6', '…` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_type_elements` | `(ctx, matrix, det, multi) → list[str]` | One isotope per element, detected in at least 5 % of the multi-element particles. |
| `_bootstrap_jaccard` | `(X, labels, k, rng) → np.ndarray` | Mean Jaccard similarity of each cluster with its best match over bootstrap refits. |
| `_type_name` | `(det_rows: np.ndarray, shares: np.ndarray, elements: list[str]) → str` | Name a type by the elements most of its particles carry, largest share first. |
| `find_particle_types` | `(ctx, progress=None)` | Look for stable particle types among the multi-element particles. |
| `_types_spec` | `(found, title, highlight=None) → dict` | Figure Builder design: PCA of the compositions, particles coloured by type. |
| `_share_text` | `(stat, groups) → list[tuple[str, str]]` | Share of the type in each sample group, as detail rows. |
| `analyse_particle_types` | `(ctx, progress=None) → list` | Report stable particle types, if the multi-element particles fall into any. |
