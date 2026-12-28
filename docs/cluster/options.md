# `options.py`

The settings that the sweep can go through, and the grids made of them.

---

## Constants

| Name | Value |
|------|-------|
| `ALGO_PARAM_SPECS` | `{'K-Means': {'density': False, 'needs_k': True, 'params':…` |
| `DATA_TYPES` | `list(DATA_KEY_MAP.keys())` |
| `SCALINGS` | `['None', 'Robust Z-score', 'CLR', 'ILR']` |
| `DEFAULT_DATA_TYPES` | `['Counts']` |
| `DEFAULT_SCALINGS` | `['None']` |
| `DEFAULT_DIM_REDUCTIONS` | `['None']` |
| `DEFAULT_ALGORITHMS` | `['K-Means']` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `freeze_params` | `(params)` | Return a hashable, order-independent key for a parameter dict. |
| `build_param_grid` | `(name, selections)` | Expand per-parameter value lists into concrete parameter dicts. |
| `build_dr_param_grid` | `(name, selections)` | Expand one reduction's per-parameter value lists into parameter dicts. |
| `normalize_dr_selections` | `(dim_reductions=None, dr_selections=None)` | Return ``{reduction: {param: [values]}}`` from either calling style. |
| `expand_pre_combos` | `(data_types, scalings, dr_map)` | Build the preprocessing axis as ``(data_type, scaling, reduction, params)``. |
| `count_combinations` | `(pre_combos, algo_selections)` | Return the total number of fits a sweep would perform. |
| `params_str` | `(algo, params)` | Return a compact human-readable parameter string for a result row. |
