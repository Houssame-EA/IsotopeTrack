# `statistics.py`

The tests behind the findings: correlation, false discoveries, and values with two peaks.

---

## Constants

| Name | Value |
|------|-------|
| `MIN_CORR_OVERLAP` | `25` |
| `FDR_Q` | `0.05` |
| `MIN_BIMODALITY_PARTICLES` | `60` |
| `BIMODALITY_KDE_SAMPLE` | `4000` |
| `MIN_MODE_SEPARATION` | `0.3` |
| `MIN_MINOR_MODE_SHARE` | `0.1` |
| `MIN_VALLEY_DEPTH` | `0.4` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `correlate_pair` | `(a: np.ndarray, b: np.ndarray, min_overlap: int=MIN_CORR_OVERLAP) → di` | Correlate two element columns both parametrically and by rank. |
| `fmt_q` | `(q: float) → str` | Write a corrected p-value for a card, without printing a bare zero. |
| `proportionality` | `(a: np.ndarray, b: np.ndarray) → float \| None` | Measure how close two elements are to a fixed ratio. |
| `benjamini_hochberg` | `(pvalues: list[float], q: float=FDR_Q) → tuple[np.ndarray, np.ndarray]` | Control the false discovery rate across a family of tests. |
| `_bimodality_coefficient` | `(values: np.ndarray) → float` | Score how two-humped a distribution looks, from skewness and kurtosis. |
| `detect_bimodality` | `(values: np.ndarray, min_separation: float=MIN_MODE_SEPARATION) → dict` | Look for two separated populations in one element's measurements. |
