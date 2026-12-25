# `sample_info.py`

What is known about a sample besides its signals.

Every mass that was measured, the method, the instrument settings, what was
blanked and how long the run was are read once, from the run folder or file of
the sample. They stay with the :class:`~core.model.sample.Sample` and are saved
in the project, so they are still there on a computer that does not have the
run folder.

A project of an older version does not hold all of it: :func:`complete` reads
the rest if the run folder can still be reached.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `keep` | `(sample, details)` | Give a sample what was read from its run folder or file. |
| `complete` | `(sample, again=False)` | Read what is not known yet about a sample, if its folder or file is there. |
| `complete_all` | `(samples)` | Read what is not known yet about every sample, before a project is saved. |
| `masses` | `(sample)` | Every mass measured in a sample, selected or not. |
| `blanking` | `(sample)` | What the instrument blanked or weakened in a sample. |
| `acquisition` | `(sample)` | Dwell time, accumulations, cycles and length of the run of a sample. |
