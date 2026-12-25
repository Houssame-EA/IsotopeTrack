"""How the information about each sample is written in a project file.

The run information, the method, the instrument settings and the date of a
sample have had their own entry in the project for a long time. What was added
later is kept together here, as ``{sample name: {field: value}}``. An older
version of the app skips an entry that it does not know, so it can still open
these projects.
"""
from __future__ import annotations

SAVED_FIELDS = ("masses", "blanking", "acquisition", "setup")
"""Fields of :class:`core.model.sample.SampleInfo` that are written here."""


def to_project(samples):
    """What is known about each sample, as a project keeps it.

    Args:
        samples (SampleStore): The samples.

    Returns:
        dict: ``{sample name: {field: value}}``, without what is not known.
    """
    saved = {}
    for sample in samples.values():
        known = {name: getattr(sample.info, name) for name in SAVED_FIELDS
                 if getattr(sample.info, name)}
        if known:
            saved[sample.name] = known
    return saved


def from_project(samples, saved):
    """Give the samples of an opened project what was saved about them.

    Args:
        samples (SampleStore): The samples, with their other information.
        saved (dict | None): Output of :func:`to_project`, None when an older
            version saved the project.
    """
    for name, known in (saved or {}).items():
        sample = samples.get(name)
        if sample is not None:
            for field in SAVED_FIELDS:
                if known.get(field):
                    setattr(sample.info, field, known[field])
