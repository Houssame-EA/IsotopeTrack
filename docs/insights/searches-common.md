# `searches/common.py`

Small helpers that several searches use.

---

## Constants

| Name | Value |
|------|-------|
| `MIN_GROUP_PARTICLES` | `20` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `say` | `(progress, message: str) → None` | Report progress if the caller supplied a callback. |
| `robust_sd` | `(values: np.ndarray) → float` | Spread of *values* from the median absolute deviation, scaled to a standard deviation. |
| `config_key` | `(config: dict) → str` | Stable text form of a node config, used to tell findings apart. |
| `n_elements` | `(ctx) → np.ndarray` | Number of elements detected in each particle, cached on the context. |
| `arrival_times` | `(ctx) → np.ndarray` | Particle start times in seconds, ``nan`` where missing, cached on the context. |
| `figure_spec` | `(data_type: str, **panel) → dict` | Build a one-panel Figure Builder design. |
