# `overview_figure.py`

The figure with what each cluster is made of.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `build_sample_data_from_characterisation` | `(char_for_algo, elements, threshold_pct=0.1, max_elems=5, group_by_dom` | Synthesise a ``sample_data`` dict from per-cluster characterisation data. |
| `draw_composition_strips` | `(ax, char_for_algo, elements, cfg, algo_name='', input_data=None)` | Draw one horizontal stacked bar per cluster showing mass composition. |
| `draw_sample_share_strip` | `(ax, char_for_algo, sample_names, cfg, group_by_dominant=True)` | Draw a per-cluster sample-fraction strip for multi-sample input. |
| `draw_detection_panel` | `(ax, char_for_algo, selected_elements, cfg, group_by_dominant=True, in` | Draw per-cluster real detection counts for selected elements. |
