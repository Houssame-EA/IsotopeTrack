# `spectrum.py`

Resolved spectrum of a sample, whatever instrument wrote it.

A Nu run's spectrum is rebuilt from its ``.raw`` snapshots and needs the
run's ``run.info`` for its mass axis and integration windows. A TOFWERK
file stores the spectrum with its mass axis and the PeakTable windows, so
its entry carries them itself (``masses``, ``windows``, ``single_ion_area``).
These helpers give the Spectrum view one way to read either.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `is_tofwerk_path` | `(path) → bool` | Whether a sample path is a TOFWERK .h5 file. |
| `read_sample_spectrum` | `(path)` | Read the spectrum of a sample from its Nu run folder or TOFWERK file. |
| `can_have_spectrum` | `(path, run_info) → bool` | Whether a sample's data can hold a resolved spectrum (Nu run or TOFWERK file). |
| `has_axis` | `(entry, run_info) → bool` | Whether the mass of each point of an entry is known. |
| `entry_masses` | `(entry, run_info)` | Return the m/z of every point of an entry. |
| `entry_single_ion_area` | `(entry, run_info)` | Return the area of one ion in the entry's units, or None. |
| `entry_window` | `(entry, run_info, target_mass)` | Return the integration window closest to a mass. |
| `entry_windows` | `(entry, run_info)` | Return one integration window per nominal mass, as (start, end) in m/z. |
