# `sample_figures.py`

The figures with the scores of each sample, and how stable the clusters are.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_draw_ps_card` | `(ax, cfg, pal, used_k, sample_picks, k_rule)` | Draw the per-sample card: the pooled K ② Cluster uses and what each sample alone suggests. |
| `_draw_ps_table` | `(fig, spec, cfg, pal, metrics, pooled_picks, sample_picks, used_k, k_r` | Draw the K each metric picks, pooled and for each sample, as a clickable table. |
| `draw_evaluation_per_sample` | `(fig, per_sample_eval, cfg, per_sample_optk=None, view_algo='All Algor` | Draw the per-sample check of ① Evaluation. |
| `draw_stability` | `(fig, stab, cfg)` | Draw bootstrap stability results: cluster Jaccard bars + particle histogram. |
