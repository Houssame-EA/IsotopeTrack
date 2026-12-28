# `scope.py`

Which samples are searched, and which of them are replicates.

---

## Classes

### `AnalysisScope`

Which samples the Insights engine looks at, and how they group.

Insights searches the samples checked in the sample selector nodes on the
canvas, and every loaded sample when there is no selector, none has a
sample checked, or there are too many selectors to follow. Every element
is always searched. Each card then narrows the node it builds to the
samples and elements the finding is about.

Attributes:
    sample_names: The samples to analyse, in load order.
    origin: Where the samples came from. ``"node"`` for the samples
        checked in one numbered selector node; ``"canvas"`` for the
        samples checked in every selector node; ``"all"`` for the loaded
        pool; ``"batch"`` when a batch node supplies them.
    counts: Particle count per entry in *sample_names*, index aligned.
    pool_ids: Identity of each sample's particle list, index aligned. Two
        different datasets can share a name and a particle count, so the
        counts alone are not enough to tell cached contexts apart.
    groups: Replicate groups covering *sample_names*, see
        :mod:`results.insights.replicates`.
    selectors: How many Single and Multi-Sample nodes are on the canvas.
    node_number: The number of the selector node searched, or 0 when the
        search is not tied to one node.
    labels: The isotopes that node sends on; empty means every element.
    clusters: Whether the node searched is a Clustering node, whose
        samples are ``cluster · real sample`` (see :func:`~results.insights.canvas_nodes.cluster_pool`).
    blanks: Samples that are blanks by their names. They are not searched,
        because everything differs from a blank.
    clustering: For a Clustering node, how it made its clusters, as
        ``(name, value)`` pairs (see :func:`~results.insights.canvas_nodes.clustering_summary`).

| Method | Signature | Description |
|--------|-----------|-------------|
| `short` | `(self) → dict[str, str]` | dict[str, str]: Short names for the samples and their groups, for texts and figures. |
| `key` | `(self) → str` | Return the cache fingerprint for this scope. |
| `total_particles` | `(self) → int` | Return the number of particles across every sample in scope. |
| `is_multi` | `(self) → bool` | Return whether the scope spans more than one sample. |
| `group_of` | `(self, sample: str) → ReplicateGroup \| None` | Return the replicate group holding *sample*, if any. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_split_batch` | `(batch) → dict` | Split a batch's particles by sample, reusing the split while the batch is unchanged. |
| `raw_pool` | `(scene, parent_window, scope=None) → dict` | Collect every loaded particle, grouped by sample, with all elements intact. |
| `_without_blanks` | `(names)` | The samples without the blanks, and the blanks. A search of nothing but blanks keeps them. |
| `resolve_scope` | `(scene, parent_window, number: int=0, every: bool=False) → AnalysisSco` | Collect the samples to search and work out their replicate groups. |
