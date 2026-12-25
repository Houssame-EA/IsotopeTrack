# `isobaric.py`

Isobaric interference corrections applied to a project's samples.

:class:`IsobaricCorrector` derives the corrections that apply to the selected
isotopes, previews them, writes the corrected signals into the samples and
restores the raw signals on revert. The correction science (reference table,
abundance-based factors, equations) is in :mod:`utils.isobaric_correction`;
the dialog is ``widget.isobaric_correction_dialog.IsobaricCorrectionDialog``,
opened through :mod:`ui.dialogs.isobaric`.

---

## Classes

### `IsobaricCorrector`

Isobaric corrections of one main window's samples.

The measured signal of every corrected isotope is kept, per sample, in the
window's ``_isobaric_raw_backup`` (the samples' ``signals.isobaric_backup``)
and in the project, so that a revert restores it exactly and a correction
never starts from a signal that is corrected already.

A correction can be applied to some samples only; :meth:`applied_samples`
lists the samples that currently hold corrected signals.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` | Create the corrector of *window*, with no correction applied. |
| `_window` | `(self)` | The main window, held weakly so the corrector never keeps a closed window alive. |
| `applied_samples` | `(self)` | Samples that currently hold corrected signals. |
| `applied` | `(self)` | bool: Whether any sample currently holds corrected signals. |
| `corrections` | `(self)` | Every correction that applies to the selected isotopes. |
| `preview` | `(self, sample_name=None, corrections=None)` | Raw and corrected signals of one sample, without changing anything. |
| `apply` | `(self, sample_names=None, corrections=None)` | Replace the working signals with the corrected ones. |
| `revert` | `(self, sample_names=None)` | Restore the raw signals of the samples where a correction was applied. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `measured_masses` | `(window)` | The masses of the isotopes that the samples have signals of. |
| `measured_signals` | `(window, sample)` | The signals of a sample as they were measured, without any correction. |
| `corrected` | `(signals, corrections)` | The signals that corrections change in a sample, with the corrections applied. |
