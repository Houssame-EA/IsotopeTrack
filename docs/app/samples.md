# `samples.py`

The samples of a project: adding them, giving them their signals, comparing them.

An imported sample is known by its name, its run folder or file, and every mass
that was measured. Its signals follow once the isotopes are chosen, see
:mod:`app.isotopes`.

---

## Classes

### `OtherMasses`

How the masses of new samples differ from those of the samples that are open.

Attributes:
    loaded (tuple[float, float, int]): Lowest, highest and number of masses
        of the samples that are open.
    new (tuple[float, float, int]): The same of the new samples.
    common (int): New masses that the open samples have too.

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `kind_of` | `(window)` | What kind of samples are open: they are all of the same kind. |
| `other_masses` | `(loaded, new)` | Whether new samples were measured in another mass range than the open ones. |
| `free_name` | `(name, taken)` | A name that no other sample has. |
| `_add` | `(window, name, path)` | Add a sample to the project. |
| `_measured` | `(window, masses)` | Add the masses of a sample to those that the isotopes are chosen from. |
| `add_run` | `(window, found)` | Add a Nu run or a TOFWERK file to the project. |
| `add_data_files` | `(window, config)` | Add data files to the project. |
| `take_waiting_files` | `(window, project)` | Take over the data files that wait for their isotopes in an older project. |
| `fill` | `(window, name, signals, run_info=None, time=None, analysed=None)` | Give a sample signals that were read. |
| `_dwell_time` | `(run_info)` | The time of one point in milliseconds, None when the run does not tell it. |
| `complete_dwell_times` | `(window)` | Work out the dwell time of samples that do not tell it, from the time of their points. |
| `_date` | `(analysed)` | A date the way it is shown. |
| `out_of_reach` | `(sources)` | The samples whose run folder or file cannot be read now. |
