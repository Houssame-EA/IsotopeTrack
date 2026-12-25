# `amounts.py`

Mass, moles and diameter of a project's particles, from its calibration.

:func:`isotope_factors` collects what the calibration, the mass fractions and
the periodic table say about each isotope of a sample; the maths is in
:mod:`core.calibration.amounts`.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `isotope_factors` | `(window, sample_name)` | What turns the counts of each selected isotope into amounts, in one sample. |
| `update_amounts` | `(window, sample_name)` | Work out mass, moles and diameter again for the particles of one sample. |
