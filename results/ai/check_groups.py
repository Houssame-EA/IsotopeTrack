"""Finds the groups of samples that a code made, such as "Blanks", so that their figures can be checked."""
from __future__ import annotations

import pandas as pd

MOST = 60
"""More names than this are no groups."""

OWN_NAMES = {'SAMPLE_COLORS', 'per_ml_factor', 'data_context', 'limits'}
"""What the sandbox gives to every code: no groups."""


def _is_name(value):
    return isinstance(value, (str, int)) and not isinstance(value, bool) and bool(str(value).strip()) and not str(value).startswith('#')


def _from_labels(labels, samples):
    """Groups from the name of the group of each sample."""
    groups = {}
    for sample in samples:
        if sample in labels:
            if not _is_name(labels[sample]):
                return {}
            groups.setdefault(str(labels[sample]), []).append(sample)
    return groups


def _from_lists(lists, samples):
    """Groups from the samples of each group."""
    groups = {}
    for name, members in lists.items():
        if not _is_name(name) or not isinstance(members, (list, tuple, set)) or not members or not set(map(str, members)) <= samples:
            return {}
        groups[str(name)] = [str(one) for one in members]
    return groups


def groups_in(made, samples, frame=None, columns=()):
    """The groups of samples among what a code made.

    A group is only a name for some samples: whether the figure shows their particles is what the check finds out.

    Args:
        made (dict): The names of the code and what they stand for.
        samples (list[str]): The samples.
        frame (pandas.DataFrame): The particle table after the code ran.
        columns (Iterable[str]): Columns that the table had before.

    Returns:
        dict[str, tuple[str, ...]]: Samples by the name of the group.
    """
    known, found = set(map(str, samples)), {}

    def add(groups):
        for name, members in groups.items():
            if name not in known and len(groups) <= MOST:
                found.setdefault(name, tuple(one for one in samples if one in set(members)))
    for name, value in made.items():
        if name.startswith('__') or name in OWN_NAMES:
            continue
        if isinstance(value, pd.Series) and len(value) <= MOST and value.index.isin(known).any():
            value = value.to_dict()
        if not isinstance(value, dict) or not 0 < len(value) <= 10 * MOST:
            continue
        add(_from_labels(value, samples) if known & {key for key in value if isinstance(key, str)} else _from_lists(value, known))
    if frame is not None:
        for column in [one for one in frame.columns if one not in set(columns)]:
            kinds = frame[["sample", column]].drop_duplicates()
            if len(kinds) == kinds["sample"].nunique() and kinds[column].map(_is_name).all():
                add(_from_labels(dict(zip(kinds["sample"], kinds[column])), samples))
    return found
