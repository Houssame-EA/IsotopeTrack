# `isotopes.py`

The isotopes of a project, and where their signals come from.

The signals of an isotope that is taken out stay in memory, and are saved in
the reserve of the project. So an isotope that is chosen again is looked for in
memory first, then in the reserve, and only then in the runs.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `difference` | `(before, chosen)` | What changes when other isotopes are chosen. |
| `add_from_memory` | `(window, added)` | Give every sample the signals of new isotopes that are in memory. |
| `_take_from_memory` | `(signals, isotope)` | Give a sample the signal of an isotope that is in memory. |
| `in_reserve` | `(window, missing)` | What the open project has of the missing signals. |
| `read_reserve` | `(project, stored, report)` | Read signals from the reserve of a project. |
| `jobs_for` | `(window, missing)` | What to read from the runs. |
| `take_out` | `(window, isotopes, progress=lambda done: None)` | Take isotopes out of every sample, with what was detected of them. |
| `follow_selection` | `(window, before)` | Bring the signals in line with the isotopes after an undo step. |
