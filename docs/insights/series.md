# `series.py`

Find samples that form a numbered series and how the particles change along it.

The detector knows nothing about what the series is: stages, depths, times and
distances are all read from one number that differs between the group names.

---

## Constants

| Name | Value |
|------|-------|
| `MIN_POSITIONS` | `4` |
| `MIN_POSITION_PARTICLES` | `20` |
| `MIN_PEAK_SHARE` | `5.0` |
| `MIN_CHANGE` | `10.0` |
| `ALPHA` | `0.05` |
| `_NUMBER` | `re.compile('(\\d+(?:\\.\\d+)?)')` |
| `MIX` | `('n_elements == 1', 'n_elements == 2', 'n_elements == 3',…` |
| `MIX_NAMES` | `('1 isotope', '2', '3', '4 or more')` |
| `PAGE` | `(11.0, 4.0, 6.5)` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `series_panels` | `(order) → list[tuple[dict, str]]` | The three panels of a series page, each with its caption. |
| `page_rects` | `(caption_height: float=0.0)` | Where the three panels go, and the caption under them. |
| `series_spec` | `(order) → dict` | A Figure Builder page of the three series panels, without a caption. |
| `_engine` | `()` | Return :mod:`results.insights.engine`, imported on first use to avoid a cycle. |
| `series_order` | `(names) → list[str] \| None` | The names in series order, when exactly one number tells them apart. |
| `_changes` | `(shares: list[np.ndarray]) → tuple[np.ndarray, np.ndarray, np.ndarray]` | Mean share per position and the q of "the share differs between positions". |
| `analyse_series` | `(ctx, progress=None) → list` | Propose an ordered map when the groups form a numbered series. |
