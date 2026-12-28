# `isobaric_equations.py`

The equations with which the signals of isotopes are corrected for others of the same mass.

An equation is that of the reference table until the user writes another one.
Those of the user, and which isotopes are not to be corrected, are kept for
every project, see :func:`utils.isobaric_correction.save_overrides`.

---

## Classes

### `Equation`

The correction of an isotope.

Attributes:
    isotope (Isotope): The isotope whose signal is corrected.
    label (str): Its name in the reference table, such as ``"Ti 48"``.
    usual (str): The equation of the reference table.
    text (str): The equation that is used.
    used (bool): Whether the user wants this correction.
    problem (str): Why it cannot be calculated, empty when it can.

| Method | Signature | Description |
|--------|-----------|-------------|
| `is_own` | `(self)` | bool: Whether the user wrote it. |
| `ready` | `(self)` | bool: Whether Apply corrects the isotope. |

### `Equations`

The equations for the isotopes of a project.

Attributes:
    all (list[Equation]): From the lightest isotope to the heaviest.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` | Find the isotopes that need a correction. |
| `_of` | `(self, isotope)` | The equation of an isotope, None when no other one has its mass. |
| `problem_of` | `(self, text)` | Why an equation cannot be calculated. |
| `missing` | `(self, text)` | The isotopes that an equation needs, and that are not chosen. |
| `measured` | `(self, isotopes)` | Those of some isotopes that were measured, so that they can be added to the project. |
| `change` | `(self, equation, text=None, used=None)` | Change an equation, and keep it for the next time. |
| `corrections` | `(self, equations=None)` | What :meth:`app.isobaric.IsobaricCorrector.apply` needs to use the equations. |
