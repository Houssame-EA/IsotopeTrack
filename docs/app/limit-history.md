# `limit_history.py`

The limits that samples showed on earlier days, kept in a file for all projects.

Every sample that shows its own limits is added by itself, once they were
looked for. The shape of the mass curve can be fitted again from them, see
:mod:`core.checks.curve_fit`. The shape that the user chose is kept here too, and
is the one of every new project. A project keeps its own, so its results do
not change when another shape is chosen later.

---

## Constants

| Name | Value |
|------|-------|
| `FILE` | `'saturation_history.json'` |
| `INSTRUMENTS` | `{NU: 'Nu Vitesse', TOFWERK: 'TOFWERK', DATA: 'Data file'}` |
| `DAY` | `re.compile('(20\\d\\d-[01]\\d-[0-3]\\d)(?:_(\\d\\d)h(\\d\…` |

## Classes

### `Day`

The samples of a project that were measured on the same day with the same dwell time.

Attributes:
    key (str): What tells it from others.
    date (str): ``"2026-12-11"``, empty when it is not known.
    project (str): Name of the project, or of its folder when it was never saved.
    instrument (str): One of :data:`INSTRUMENTS`.
    dwell (float): Dwell time in ms.
    records (tuple[dict, ...]): Its samples, see :func:`record_of`.
    used (bool): Whether it is ticked for a fit.

| Method | Signature | Description |
|--------|-----------|-------------|
| `session` | `(self)` | core.checks.curve_fit.Session: What a fit needs of it. |
| `elements` | `(self)` | list[str]: The elements that show a limit, by mass. |

### `LimitHistory`

The records of the file, and the shapes that the user chose.

The file is read again before each change, because another window of the
app can have changed it.

Args:
    path (str | None): The file; None for the one of the user.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, path=None)` |  |
| `_load` | `(self)` |  |
| `_save` | `(self, kept)` |  |
| `register` | `(self, records, without=())` | Keep what samples showed. A sample that is there already is replaced. |
| `days` | `(self)` | list[Day]: The sessions, the latest first. |
| `use_day` | `(self, key, on)` | Tick a session for the fit, or take the tick away. |
| `remove` | `(self, keys)` | Take sessions out. |
| `shapes` | `(self)` | dict[str, dict]: The shape for new projects by instrument, without those of the app. |
| `choose` | `(self, instrument, form)` | Use a shape in new projects. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `default_path` | `()` | str: The file of the user. |
| `instrument_of` | `(window, sample)` | The instrument that measured a sample. |
| `_moment` | `(window, sample)` | Date and time of a sample, ``"2026-12-11T10:21:00"``, as far as they are known. |
| `_project` | `(window, sample)` | The name of the project, or of the folder with its samples when it was never saved. |
| `record_of` | `(window, sample, found)` | What the history keeps of a sample. |
| `_day_key` | `(record)` |  |
| `history` | `()` | LimitHistory: The one of the user. |
| `shape_for` | `(shapes, instrument)` | The shape of an instrument. |
| `most_used` | `(days)` | The instrument with the most sessions. |
