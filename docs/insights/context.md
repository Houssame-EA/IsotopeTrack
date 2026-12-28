# `context.py`

The particles of a search as columns, shared by all searches.

---

## Constants

| Name | Value |
|------|-------|
| `FOCUS_CAP` | `20` |
| `_CTX_CACHE_MAX` | `3` |
| `_CTX_LOCK` | `threading.Lock()` |

## Classes

### `AnalysisContext`

Precomputed data shared by every analysis run against one scope.

Building this is the expensive part of the panel, so it happens once per
scope and is reused across insight categories.

Attributes:
    scope: The scope this context was built for.
    particles: The particles in scope, concatenated sample by sample; a list
        of dictionaries or a table.
    matrix: Element label to concentration array, zero-filled at
        non-detects. Every array is ``n`` long.
    det_mask: Element label to boolean detection array, distinguishing a
        non-detect from a measured zero.
    det_counts: Element label to the number of particles detecting it.
    sample_idx: For each particle, the index of its sample within
        ``scope.sample_names``. This is what lets between-sample analyses
        group particles that carry no ``source_sample`` key of their own.
    unit_matrices: Matrices for measurements other than raw counts, built
        on first use and keyed by data key. Scanning sizes costs nothing
        until something actually asks for them.
    cache: Scratch space detectors use to share derived arrays, such as
        the number of elements per particle.
    label: Which part of the scope this context covers: empty for the
        whole scope, or a replicate group's name for a group subset.
    whole: For a group subset, the context over the whole scope, where
        properties of the instrument rather than of one material, such as
        the signal at which isotope ratios start to saturate, are
        measured on every particle at once.

| Method | Signature | Description |
|--------|-----------|-------------|
| `involves` | `(self, *labels) → bool` | Whether a finding about *labels* concerns the focused element. |
| `cap` | `(self, n: int) → int` | How many findings a detector may keep: *n*, or many more under a focus. |
| `n` | `(self) → int` | Return the number of particles in the context. |
| `sample_names` | `(self) → list[str]` | Return the scope's sample names as a list. |
| `is_multi` | `(self) → bool` | Return whether the context spans more than one sample. |
| `elements_by_abundance` | `(self) → list[str]` | Rank every element by how many particles detected it. |
| `frequent_elements` | `(self, min_frac: float=0.04, min_abs: int=5) → list[str]` | Select the elements detected often enough to be worth testing. |
| `matrix_for` | `(self, data_key: str) → tuple[dict[str, np.ndarray], dict[str, np.ndar` | Return the matrix and detection mask for one measurement. |
| `available_data_keys` | `(self, sample_size: int=400) → list[str]` | List the measurements these particles actually carry. |
| `combinations` | `(self) → tuple[list[tuple[str, ...]], np.ndarray]` | The sets of elements detected together, kept for the life of the context. |
| `subset` | `(self, mask: np.ndarray, label: str='') → AnalysisContext` | Return a context over the particles where *mask* is true. |
| `group_mask` | `(self, group: ReplicateGroup) → np.ndarray` | Mark the particles belonging to the samples of *group*. |
| `particle_mask_for` | `(self, elements) → np.ndarray` | Mark the particles carrying at least one of *elements*. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_build_matrix` | `(particles, data_key: str='elements') → tuple[dict[str, np.ndarray], d` | Build the element matrix in a single sparse pass. |
| `gather_scope_data` | `(scene, parent_window, scope: AnalysisScope) → tuple[object, np.ndarra` | Collect the particles for *scope*. |
| `build_context_from` | `(scope: AnalysisScope, particles, sample_idx: np.ndarray) → AnalysisCo` | Build an :class:`AnalysisContext`, reusing a cached one when possible. |
| `build_context` | `(scene, parent_window, scope: AnalysisScope \| None=None) → AnalysisCon` | Resolve, gather and build a context in one call. |
| `invalidate_context_cache` | `() → None` | Drop every cached context and batch split. |
| `focused` | `(ctx: AnalysisContext, symbol: str) → AnalysisContext` | The same context, searching only around the element *symbol*. |
| `context_for_stream` | `(data: dict \| None) → AnalysisContext \| None` | Build an analysis context from a canvas data stream. |
