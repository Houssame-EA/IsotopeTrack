# `best_k.py`

How many clusters fit best, from the score of each number of clusters.

---

## Constants

| Name | Value |
|------|-------|
| `K_RULE_USUAL` | `"Each metric's usual rule"` |
| `K_RULE_ELBOW` | `'Elbow on every metric'` |
| `K_RULE_OPTIONS` | `[K_RULE_USUAL, K_RULE_ELBOW]` |
| `DEFAULT_K_RANGE` | `list(range(2, 16))` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `kneedle_k` | `(k_vals, scores)` | Kneedle: the K at the elbow of a score curve. |
| `metric_rule` | `(metric, k_rule=K_RULE_USUAL)` | Return the rule a metric picks its K by: ``'max'``, ``'min'`` or ``'elbow'``. |
| `rule_words` | `(metric, k_rule=K_RULE_USUAL)` | Return how a metric's pick is described to the user. |
| `metric_pick_k` | `(k_vals, scores, metric, k_rule=K_RULE_USUAL)` | Return the K one algorithm's curve picks for one metric. |
| `vote_optimal_per_metric` | `(eval_results, enabled_metrics=None, k_rule=K_RULE_USUAL)` | Select an optimal K per metric by voting across algorithms. |
