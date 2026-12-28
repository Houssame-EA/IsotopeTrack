# `searches/isotope_values.py`

The ratio of two isotopes in each particle, and the range of signals in which it can be trusted.

---

## Constants

| Name | Value |
|------|-------|
| `ISOTOPE_MIN_PARTICLES` | `20` |
| `RATIO_TOP_BINS` | `8` |
| `RATIO_TOP_MIN_PARTICLES` | `40` |
| `RATIO_TOP_MAX_BINS` | `3` |
| `RATIO_TOP_MIN_SHIFT` | `0.005` |
| `RATIO_TOP_Z` | `3.0` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `isotope_pairs` | `(ctx, max_per_element: int=3) → list[tuple[str, str, str]]` | List the isotope ratios to examine: two isotopes of the same element. |
| `signal_bottom` | `(ctx, num: str, den: str) → tuple[str, float] \| None` | The more abundant isotope and the median of its counts where both are detected. |
| `ratio_top` | `(ctx, num: str, den: str) → tuple[float, float] \| None` | The signal above which the biggest particles' isotope ratio falls away. |
| `_ratio_top` | `(ctx, num: str, den: str) → tuple[float, float] \| None` | Work out :func:`ratio_top` on one context. |
| `ratio_cut` | `(ctx, num: str, den: str) → tuple[str, float, float \| None] \| None` | The signal window an isotope ratio is measured in. |
| `ratio_facts` | `(ctx, num: str, den: str) → dict` | The facts an isotope finding records about its signal window. |
| `ratio_values` | `(ctx, num: str, den: str) → tuple[np.ndarray, np.ndarray]` | Return the particles usable for a ratio, and the ratio in each. |
| `natural_ratio` | `(num: str, den: str) → float \| None` | Natural abundance ratio of two isotopes, or ``None`` when unknown. |
| `ratio_config` | `(num: str, den: str, x_axis: str) → dict` | Isotopic ratio plot settings for one ratio. |
