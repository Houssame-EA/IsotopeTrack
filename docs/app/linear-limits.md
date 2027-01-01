# `linear_limits.py`

The highest counts that the detector still counts well, for the isotopes of a project.

Each element finds its limit in each sample by itself, from its isotopes, see
:mod:`core.checks.linear_range`. The rarer isotopes do not have to be selected:
they are taken from this session or from the project file. That can take a
moment, so it is done in threads that use nothing of the window.

---

## Constants

| Name | Value |
|------|-------|
| `SAME_CHANNEL` | `0.3` |
| `LEAST_HEIGHT` | `100.0` |
| `LEAST_PARTICLES` | `3` |
| `UNKNOWN_LIMIT` | `500.0` |
| `WAITING` | `object()` |
| `SAME_POINTS` | `300` |

## Classes

### `LinearLimits`

The limits that were found in the samples of a window, kept until its signals change.

Args:
    window (MainWindow): The window; held weakly.

Attributes:
    looked (callable | None): Called with the names of the samples whose
        limits were looked for, at the end of a search.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` |  |
| `forget` | `(self)` | Forget every limit, such as when the project is closed. |
| `_sources` | `(self, sample, symbol)` | Where the isotopes to compare are. |
| `_state` | `(self, sample, masses, signals, files)` | What a limit depends on. |
| `_job` | `(self, sample, symbol)` | What to do for a limit that is not known. |
| `_keep` | `(self, sample, symbol, state, job)` |  |
| `known` | `(self, sample, symbol)` | The linear range of an element in a sample, as far as it was looked for. |
| `found` | `(self, sample)` | The linear ranges that a sample shows by itself. |
| `elsewhere` | `(self, sample, isotope)` | The limit of an isotope in the other samples. |
| `why_not` | `(self, sample, symbol)` | Why the limit of an element cannot be found in a sample. |
| `likely` | `(self, sample, isotope)` | About where the limit of an isotope may be, to decide whether its particles are worth a look. |
| `can_compare` | `(self, isotope)` | Whether an isotope is hardly shared with another element, so that its particles are its own. |
| `elements` | `(self, sample)` | The elements with particles that are high enough to look for a limit. |
| `search` | `(self, samples=None, threads=1)` | Look for the limits of samples, in small steps so that the window can be kept alive. |
| `look` | `(self, samples, threads=4, alive=None)` | Look for the limits of samples, and wait for them. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_usable` | `()` | dict[str, list[tuple[float, float, float]]]: The isotopes that can be compared, by element symbol. |
| `_measure` | `(signals, project, sample, stored, masses, natural, dwell)` | Read what is stored in the project file, and look for the limit. Runs in a thread. |
| `_read` | `(project, sample, channels)` |  |
| `is_high` | `(particles)` | Whether enough particles are high enough to look for a limit. |
