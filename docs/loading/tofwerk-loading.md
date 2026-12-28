# `tofwerk_loading.py`

Loading data from TOFWERK ICP-ToF.

---

## Constants

| Name | Value |
|------|-------|
| `READ_BLOCK_BYTES` | `16 * 1024 * 1024` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `is_tofwerk_file` | `(path: Path) → bool` | Check if a file is a TOFWERK file. |
| `calibrate_index_to_mass` | `(indices: np.ndarray, mode: int, p: list[float]) → np.ndarray` | Calibrate sample indices to mass / charge. |
| `calibrate_mass_to_index` | `(masses: np.ndarray, mode: int, p: list[float]) → np.ndarray` | Calibrate mass / charge to sample indices. |
| `factor_extraction_to_acquisition` | `(h5: h5py._hl.files.File) → float` | Calculate factor for extraction to acquisition conversion. |
| `tofwerk_analysis_time` | `(path) → str \| None` | Start of the acquisition of a TOFWERK file. |
| `tofwerk_acquisition_summary` | `(path) → dict \| None` | Dwell time, averaged extractions and run length of a TOFWERK file. |
| `integrate_tof_data` | `(h5: h5py._hl.files.File, idx: np.ndarray \| None=None, progress_callba` | Integrate TofData to recreate PeakData. |
| `read_tofwerk_masses` | `(path: Path \| str) → np.ndarray` | Masses of the peaks in a TOFWERK file, without reading its signals. |
| `peak_masses` | `(table: np.ndarray) → np.ndarray` | Masses in a PeakTable, from the labels in files that have no mass column. |
| `_read_peak_data` | `(peaks, idx: np.ndarray, progress_callback=None) → np.ndarray` | Read some peaks of the PeakData block by block. |
| `read_tofwerk_file` | `(path: Path \| str, idx: np.ndarray \| None=None, progress_callback=None` | Read a TOFWERK TofDaq .hdf file and return peak data and peak info. |
| `read_tofwerk_spectrum` | `(path) → dict \| None` | Read the summed spectrum of a TOFWERK file for the Spectrum view. |
