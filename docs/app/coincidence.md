# `coincidence.py`

Putting the peaks of the samples together into particles, with the method the user chose.

``Overlap`` puts two peaks together that share enough of their time, see
:mod:`core.detection.particles`. ``Peak centre`` compares the moments at which
they arrive, see :mod:`core.detection.coincidence`. What it needs is learned
from all samples that have the same dwell time, and kept by dwell time in
``window.coincidence_rules``, so that one sample can be put together again
alone, also after the project was closed.

---

## Constants

| Name | Value |
|------|-------|
| `LABELS` | `{OVERLAP: 'Overlap', CENTRE: 'Peak centre (Dev new)'}` |
| `DEFAULT_METHOD` | `CENTRE` |
| `DEFAULT_PERCENTAGE` | `70.0` |
| `FORMER_PERCENTAGE` | `75.0` |

## Classes

### `Learned`

What the peak centre method uses for a sample, for the user.

Attributes:
    half_width (float): Largest distance from the usual one, in s.
    offsets (dict[str, float]): How much later than the others each isotope
        comes, in s.
    dwell (float): Dwell time of the sample, in s.
    samples (int): Number of samples with this dwell time.

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `from_project` | `(window, saved)` | Use the method that a project was saved with. |
| `_dwell` | `(window, sample)` | Dwell time of a sample in s, None without a time axis. |
| `_key` | `(dwell)` | Under which name the rule of a dwell time is kept, its length in µs. |
| `_names` | `(window)` |  |
| `_peaks` | `(window, sample, names)` | The peaks of the selected isotopes in a sample. |
| `learn` | `(window, progress=lambda: None)` | Learn the allowed distance again from the peaks of all samples. |
| `learned` | `(window, sample)` | What the peak centre method uses for a sample. |
| `particles` | `(window, sample)` | Put the peaks of a sample together with the method of the project. |
| `_by_centre` | `(window, sample, time)` |  |
