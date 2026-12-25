# `ionic_runs.py`

Reading the standards of the Sensitivity window, with the signals of all their masses.

They are chosen with :func:`calibration_methods.te_runs.choose_runs`, as those
of the Transport Rate windows.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `add_standards` | `(window, standards, paths, measured=None)` | Read runs, and add them to the standards. |
| `_read` | `(window, how)` | The runs at some paths, and those that cannot be read; none at all after a cancel. |
