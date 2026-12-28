# `searches/time.py`

Particles or signals that change during the run.

---

## Constants

| Name | Value |
|------|-------|
| `TIME_MIN_PARTICLES` | `200` |
| `TIME_DRIFT_MIN_FOLD` | `1.25` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `analyse_time` | `(ctx, progress=None) → list` | Check each sample's acquisition for drift and bursts. |
| `_rate_finding` | `(name: str, t: np.ndarray)` | Test one sample's particle arrival rate for drift or bursts. |
| `_signal_drift` | `(ctx, name: str, in_sample: np.ndarray, t_all: np.ndarray)` | Follow the median signal of the main elements in one sample over time. |
