# `isotopes.py`

The isotopes of a project, and where their signals come from.

The signals of an isotope that is taken out stay in memory, and are saved in
the reserve of the project. So an isotope that is chosen again is looked for in
memory first, then in the reserve, and only then in the runs.

---

## Constants

| Name | Value |
|------|-------|
| `SAME_PEAK` | `0.002` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `difference` | `(before, chosen)` | What changes when other isotopes are chosen. |
| `add_from_memory` | `(window, added)` | Give every sample the signals of new isotopes that are in memory. |
| `_take_at_its_mass` | `(window, sample, isotope)` | Give a sample the signal of an isotope from before it took another mass. |
| `_take_from_memory` | `(signals, isotope, masses, rules)` | Give a sample the signal of an isotope that is in memory. |
| `_at_the_same_mass` | `(isotope, names, masses, rules)` | Which of some isotopes was measured at the same mass as another one, None when none was. |
| `in_reserve` | `(window, missing)` | What the open project has of the missing signals. |
| `used_masses` | `(window, sample)` | At which masses the signals of a sample were measured, to leave them out of its reserve. |
| `read_reserve` | `(project, stored, report)` | Read signals from the reserve of a project. |
| `jobs_for` | `(window, missing)` | What to read from the runs. |
| `take_out` | `(window, isotopes, progress=lambda done: None)` | Take isotopes out of every sample, with what was detected of them. |
| `follow_selection` | `(window, before)` | Bring the signals in line with the isotopes after an undo step. |
