# `results.py`

The numbers worked out from the particles that were detected.

They come from the detected peaks, the calibration and the signals each time
they are shown, and are kept nowhere.

---

## Classes

### `Summary`

The particles of an isotope in a sample, in numbers.

Attributes:
    particles (int): How many were detected.
    per_ml (float): Particles per mL of the sample, with its dilution.
    counts (tuple[float, float, float]): Total, mean and median counts.
    mass (tuple[float, float, float]): Total, mean and median mass in fg;
        zeros without a calibration.
    mean_signal (float): Mean of the signal that was analysed, in counts.
    background (float): Background, in counts.
    threshold (float): Detection threshold, in counts.
    method (str): Name of the detection method.
    share (float): Percent of the peaks of all isotopes in the sample.

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_total_mean_median` | `(values)` |  |
| `summary_of` | `(window, sample, isotope)` | The numbers of an isotope in a sample. |
| `mean_counts` | `(window, sample)` | The mean signal of every selected isotope in a sample, and its spread. |
| `mean_signals` | `(window, known=None, progress=lambda done: None)` | The mean signal of every selected isotope in every sample. |
| `_weak` | `(signal)` | How to find a signal again as long as it is in memory. |
