# `safe_switch.py`

Memory guard for clustering: switch an algorithm to a sampled run when it cannot fit.

Before ② Cluster fits anything, each enabled algorithm's peak memory is
estimated for the particle count about to be clustered and compared with the
memory the computer has free at that moment. An algorithm that would not fit is
offered a safe version: it is fitted on the largest random sample that fits,
and every other particle takes the cluster of its nearest sampled particle. The
user decides in :class:`SafeSwitchDialog` before anything runs.

The memory models come from measuring the app's own ``_run_algo`` with default
settings on synthetic spICP-ToF-MS compositions (54 elements, CLR), 2,000 to
128,000 particles, in a fresh process per fit (``logs/bench_cluster_scaling.py``,
Apple M5 Max, Python 3.13):

* Hierarchical holds the condensed distance matrix twice: 8.5 bytes x n²,
  identical from 16,000 to 64,000 particles (33.2 GB at 64,000).
* Spectral with a dense affinity (``rbf``) builds an n x n affinity and its
  Laplacian: 35-39 bytes x n² measured, 40 used.
* DBSCAN stores every particle's neighbourhood, so its memory follows the
  number of neighbour pairs within ``eps``: about 24 bytes per pair (23.9 at
  32,000, 24.1 at 64,000, 22.6 at 128,000). The pairs depend on the data and
  on ``eps``, so they are counted on a 5,000-particle sample of the data being
  clustered and scaled by (n / 5,000)², which matched the full count within 2%.
* Birch and Mean Shift grow with power laws fitted to the same runs.

Every other algorithm stayed below 40 MB at 128,000 particles and is never
switched for memory.

---

## Constants

| Name | Value |
|------|-------|
| `MEMORY_BUDGET_FRACTION` | `0.8` |
| `SAMPLE_SEED` | `42` |
| `PROBE_SIZE` | `5000` |
| `MIN_FIT` | `1000` |
| `QUADRATIC_BYTES` | `{'Hierarchical': 8.5, 'Spectral': 40.0}` |
| `DBSCAN_BYTES_PER_PAIR` | `24.0` |
| `POWER_LAWS` | `{'Birch': (128000, 1917.4 * 2 ** 20, 1.38), 'Mean Shift':…` |
| `SPARSE_SPECTRAL_AFFINITIES` | `('nearest_neighbors', 'precomputed_nearest_neighbors')` |

## Classes

### `_VmStatistics64` *(extends `ctypes.Structure`)*

``struct vm_statistics64`` from ``<mach/vm_statistics.h>``.

### `SafeSwitchDialog` *(extends `QDialog`)*

Ask before running algorithms that cannot fit in memory on a sample.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent, entries, palette=None)` | Build the notice. |
| `_style` | `(p)` | Stylesheet built from the app's theme palette. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_macos_available` | `()` | Free plus inactive memory, as Activity Monitor and psutil count it. |
| `_linux_available` | `()` | ``MemAvailable`` from ``/proc/meminfo``. |
| `_windows_available` | `()` | ``ullAvailPhys`` from ``GlobalMemoryStatusEx``. |
| `available_memory_bytes` | `()` | Return the memory free for new work right now, in bytes, or None. |
| `_neighbour_pairs` | `(data, eps, metric, size)` | Count neighbour pairs within ``eps`` on a random sample of ``size`` rows. |
| `memory_model` | `(algo, n, cfg, data=None, dbscan_metric='euclidean')` | Return a function giving ``algo``'s peak bytes for a particle count, or None. |
| `_largest_fit` | `(model, n, budget)` | Largest particle count whose estimated memory stays within ``budget``. |
| `plan` | `(algos, data, cfg, dbscan_metric='euclidean')` | List the algorithms that cannot fit in memory, with their safe sample size. |
| `sample_and_assign` | `(fit, data, n_fit, metric='euclidean')` | Fit on a random sample, then give every other particle its nearest sampled particle's cluster. |
| `format_bytes` | `(b)` | Human-readable size, for example ``'347 GB'`` or ``'8.2 GB'``. |
| `describe` | `(entry)` | One-line summary of a switch, for the status bar and the logs. |
| `methods_sentence` | `(entry)` | Sentence for the methods paragraph describing a sampled run. |
