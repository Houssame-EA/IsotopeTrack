# `nu_blanking.py`

Blanker windows and autoblank periods of a Nu Vitesse acquisition.

Qt-free helpers used to tell the user which masses the instrument blanked:

* fixed windows set by the method (``Blanker<N>EdgeTimesNs`` in ``run.info``),
* extra windows closed by autoblanking during the run, with how long each one
  lasted, see :mod:`loading.nu_autoblank`.

---

## Constants

| Name | Value |
|------|-------|
| `MASS_TOL` | `0.5` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_in_windows` | `(mass, windows)` |  |
| `method_blanking` | `(run_info)` | Windows blanked by the method, from the run information alone. |
| `read_nu_blanking` | `(folder)` | Fixed and autoblank windows of one Nu Vitesse folder. |
| `mass_flags` | `(masses, blanking)` | Blanking state of each mass. |
| `isotope_flag` | `(isotope_mass, flags, tol=MASS_TOL)` | Blanking state of the measured mass closest to an isotope. |
| `windows_text` | `(windows, low=1.0, high=300.0)` | Short text such as ``'m/z 27–33, 36.5–60'`` for windows inside a span. |
