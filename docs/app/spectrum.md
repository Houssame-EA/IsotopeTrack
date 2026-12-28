# `spectrum.py`

The resolved spectrum of a sample, and what it says about an isotope.

The spectrum is read with the sample. A project that was saved without it
gets it from the run folder when the user asks, see :func:`waits`.

---

## Constants

| Name | Value |
|------|-------|
| `_NOT_YET` | `object()` |
| `SHOWN_ROWS` | `('Share of ', 'from ', 'Best match')` |

## Classes

### `Spectrum`

The spectrum of a sample.

Attributes:
    entry (dict): What was read, see :mod:`loading.spectrum`.
    run_info (dict | None): The run's ``run.info``.
    masses (np.ndarray): m/z of each point.
    signal (np.ndarray): Summed signal of each point.
    ion_area (float | None): Signal of a single ion, None when not known.

### `PeakCheck`

What the spectrum of a sample says about an isotope.

Attributes:
    windows (list[tuple[float, float, str]]): Start and end in m/z of its
        integration ``"window"`` and of each ``"baseline"``.
    rows (list[tuple]): Name, value and alert of each line of the text.
    markers (list[tuple]): m/z, text and kind of each line in the plot.

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `folder_of` | `(window, sample)` | Where a sample was read from. |
| `_entry` | `(window, sample)` | What was read for a sample, None without a spectrum. |
| `_read` | `(window, sample, read=read_sample_spectrum)` | Read the spectrum of a sample from its run and keep it. |
| `spectrum_of` | `(window, sample)` | The spectrum of a sample. |
| `waits` | `(window, sample)` | Whether the user can have the spectrum of a sample read from its run. |
| `load` | `(window, sample, read=read_sample_spectrum)` | Read the spectrum of a sample that waits for it. |
| `check_peak` | `(window, sample, spectrum, isotope)` | Look for the peak of an isotope and for what interferes with it. |
| `_elements_in` | `(window, sample, spectrum)` | The elements of a sample by its spectrum, worked out once. |
| `_blank_for` | `(window, sample, run_info)` | The blank run to compare a sample with, of the same instrument, or None. |
