# `ranking.py`

Which clusterings of a sweep are the best, and which scores can be trusted.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `best_dr_suffix` | `(row)` | Return ``" [perplexity=50, ...]"`` for a result row, or an empty string. |
| `rank_results` | `(results, metric=PRIMARY_EXTERNAL_METRIC)` | Return results sorted best-first by ``metric`` (NaNs last). |
| `_spearman` | `(a, b)` | Return the tie-corrected Spearman rank correlation of two sequences. |
| `borda_count_rank` | `(results, metrics, registry=None)` | Rank results by Borda count across *metrics* (internal or external). |
| `analyze_metric_trust` | `(results, internal_metrics, reference=PRIMARY_EXTERNAL_METRIC)` | Report how well each internal index tracks the ground-truth reference. |
| `summarize_sweep_failures` | `(failures, total=None)` | Summarise where a sweep produced no usable partition, per algorithm. |
| `compact_payload` | `(payload)` | Return a sweep payload trimmed for long-term storage. |
| `per_cluster_silhouette` | `(data, labels)` | Return the mean silhouette width of each individual cluster. |
