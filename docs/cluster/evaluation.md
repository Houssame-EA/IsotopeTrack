# `evaluation.py`

The tab that looks for the best number of clusters.

---

## Classes

### `EvaluationPart`

The evaluation tab: the scores and the number of clusters they pick.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_build_eval_tab` | `(self)` |  |
| `_update_eval_scope_visibility` | `(self)` | Hide the Pooled/Per-sample scope toggle for single-sample input. |
| `_run_evaluation` | `(self)` | Launch K-evaluation on a background worker thread. |
| `_on_eval_done` | `(self, payload)` | Apply evaluation results on the main thread and refresh the UI. |
| `_on_eval_failed` | `(self, message)` | Report an evaluation-worker failure to the user. |
| `_on_eval_thread_finished` | `(self)` | Clean up after the evaluation worker terminates. |
| `_determine_optimal_k` | `(self)` | Compute the optimal K independently for each enabled metric. |
| `_update_optimal_label` | `(self)` | Show the K that ② Cluster will use, marking whether it is the suggested one. |
| `_fill_k_menu` | `(self)` | List the K values to choose from, with the suggested one marked. |
| `_update_metric_picks_ui` | `(self)` | Rebuild the per-metric K-pick chips in the toolbar. |
| `_select_metric_pick` | `(self, metric, k)` | Switch the active K selection to the given metric's suggestion. |
| `_on_eval_pick` | `(self, event)` | Click a point on an evaluation curve, or a heatmap column, to set K. |
| `_eval_min_height` | `(self, per_sample)` | Height the ① Evaluation figure needs so no chart gets squeezed. |
| `_refresh_eval_plot` | `(self)` |  |
| `_k_in_use` | `(self)` | Return the K ② Cluster will use: the K box, else the suggested K. |
| `_refresh_eval_plot_later` | `(self)` | Redraw the ① Evaluation summary once the current event is handled. |
| `_on_k_rule_changed` | `(self, rule)` | Store the K selection rule and re-pick every metric's K with it. |
