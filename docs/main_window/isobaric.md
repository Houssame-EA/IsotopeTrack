# `isobaric.py`

The isobaric correction of the signals, as the user starts it: opening its dialog, applying and reverting it.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `open_dialog` | `(window)` | Open the isobaric correction dialog, reusing a single instance. |
| `apply` | `(window, samples=None, corrections=None)` | Replace signals with corrected ones, see :meth:`app.isobaric.IsobaricCorrector.apply`. |
| `revert` | `(window, samples=None)` | Take back the measured signals, see :meth:`app.isobaric.IsobaricCorrector.revert`. |
| `_show_cleared` | `(window, samples, done)` | Show that nothing is detected any more in samples whose signals changed. |
