# `evaluation_figure.py`

The figures with the scores for each number of clusters.

---

## Constants

| Name | Value |
|------|-------|
| `METRIC_CHIP` | `{'Silhouette': 'Sil', 'Calinski-Harabasz': 'CH', 'Davies-…` |
| `_METRIC_LINE_COLORS` | `['#2563EB', '#E67E22', '#16A085', '#9333EA', '#DC2626', '…` |
| `METRIC_SHORT` | `{'Calinski-Harabasz': 'Calinski-H.', 'Davies-Bouldin': 'D…` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `eval_font` | `(cfg, role, scale=0.82, bold=False)` | Return a font for the ① Evaluation summary, a little smaller than other figures. |
| `style_eval_ax` | `(ax, cfg, title='', xlabel='')` | Style one ① Evaluation chart with the summary's smaller fonts. |
| `fit_k_axis` | `(ax, k_values, tested)` | Keep the tested numbers of clusters readable next to a much larger one. |
| `draw_line_legend` | `(fig, cfg, pal, lines)` | Name the lines of all charts once, below them. |
| `summary_height` | `(n_rows)` | Return the height in inches of the top row of the evaluation summary. |
| `compact_number` | `(x, _pos=None)` | Format an axis value briefly: 6,072 → 6.1k, 1.5e7 → 15M. |
| `k_text` | `(ks)` | Describe one or more candidate K values: ``5``, ``4 or 5``, ``2, 3 or 5``, ``3–9``. |
| `_scaled_better_up` | `(scores, metric)` | Rescale a metric curve to 0–1 with 1 at its best value. |
| `_eval_rows` | `(eval_results, algos, metrics)` | Return ``[(algo, metric, k_values, scores)]`` for curves with data. |
| `_draw_k_card` | `(ax, cfg, pal, metrics, optimal_per_metric, optimal_k, selected_metric` | Draw the "Metrics suggest" card: candidate K, each metric's pick, the K in use. |
| `_draw_k_heatmap` | `(fig, spec, cfg, pal, rows, picks, used_k, k_rule)` | Draw every algorithm × metric as a row coloured from worst to best, plus a vote row. |
| `_draw_k_single` | `(fig, spec, cfg, pal, rows, picks, used_k, algo)` | Draw one algorithm's metrics on a shared 0–1 'higher is better' scale. |
| `draw_evaluation` | `(fig, eval_results, cfg, optimal_k=None, view_algo='All Algorithms', o` | Draw the ① Evaluation summary on a matplotlib Figure. |
