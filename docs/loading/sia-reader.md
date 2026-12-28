# `sia_reader.py`

Reading a single-ion distribution from a Nu Vitesse folder or a TOFWERK file, in the background.

---

## Constants

| Name | Value |
|------|-------|
| `POI2_LOW` | `1e-05` |
| `POI2_HIGH` | `0.001` |
| `PER_MASS_MIN_PTS` | `10` |
| `PER_MASS_BINS` | `50` |

## Classes

### `SIAWorker` *(extends `QObject`)*

Worker — processes SIA data in a background thread.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, data_path: str='', file_type: str='nu')` | Initialise the SIA worker. |
| `run` | `(self)` | Process the file of this worker. |
| `process_sia_data` | `(self, data_path: str, file_type: str='nu')` | Entry point — dispatch to the correct instrument handler. |
| `stop_processing` | `(self)` | Request cancellation of the current processing run. |
| `_process_nu` | `(self, path: Path)` | Load and process a Nu Vitesse data folder. |
| `_process_tofwerk` | `(self, path: Path)` | Load and process a TOFWERK .h5 file. |
| `_build_result` | `(self, single_ion_dist: np.ndarray, data_path: str, run_info: dict, ma` | Build the full result dictionary from pre-computed inputs. |
| `_emit` | `(self, pct: int, msg: str)` | Emit progress and status signals together. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_compute_poi2` | `(signals: np.ndarray) → np.ndarray` | Compute the poi2 filter array from a 2-D signal matrix. |
| `_weighted_stats` | `(values: np.ndarray, weights: np.ndarray) → tuple` | Compute weighted mean, weighted standard deviation, and lognormal sigma |
| `_blanked_mask` | `(masses, blanking, n: int) → np.ndarray` | Masses that lie inside a window blanked by the method. |
| `_build_histogram` | `(data: np.ndarray, n_bins: int) → tuple` | Build a histogram from 1-D positive data. |
