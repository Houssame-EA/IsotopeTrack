# `isotope_masses.py`

Which measured mass each isotope of a project takes, and changing it.

The rules are in ``window.mass_rules`` (:class:`core.model.MassRules`). The
readers of the runs, the reserve of the project and the calibrations use them,
so that an isotope has the same peak everywhere.

---

## Constants

| Name | Value |
|------|-------|
| `CLOSE_ENOUGH` | `0.01` |
| `SAME_SIGNAL` | `1e-06` |

## Classes

### `Row`

An isotope with the masses that it can have.

Attributes:
    isotope (Isotope): The isotope, with its mass in the periodic table.
    suggested (float | None): The closest measured mass.
    near (tuple[float, ...]): Every measured mass less than
        :data:`core.model.SAME_MASS` away, the closest first.

| Method | Signature | Description |
|--------|-----------|-------------|
| `used` | `(self, rules)` | The mass that the isotope takes, None when it has no signal. |
| `to_check` | `(self, rules)` | Whether the user should look at it: nothing was chosen, and what is suggested is far away. |

### `Change`

New rules for a project, with what is needed to go back when a run cannot be read.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window, rules)` | Use new rules, and drop the signals that are no longer right. |
| `take_back` | `(self)` | Put everything back as it was. |
| `lost` | `(self)` | The samples in which a chosen isotope had a signal, and has none at its new mass. |
| `_remember` | `(self, sample, taken, corrected)` | Keep the signals from before at their mass, so that going back needs no run. |
| `keep` | `(self)` | Forget what was detected in all samples, as after a new import. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_all_isotopes` | `()` | list[Isotope]: Those of the periodic table, from the lightest. |
| `_peaks` | `(masses)` | The measured masses, with one for each peak when it differs from run to run. |
| `rows` | `(masses)` | The isotopes that can have a signal, with their masses. |
| `about` | `(row, rules, sharing=())` | What there is to know about the mass of an isotope. |
| `with_choice` | `(rules, row, mass)` | The rules after the user chose a mass for an isotope. |
| `changed` | `(window, rules)` | The chosen isotopes that take another mass with new rules. |
| `_moves` | `(window, measured, name, mass, rules)` | Whether an isotope takes another one of the measured masses. |
