"""The order of samples whose names count a series: stages, depths, times or distances."""

from __future__ import annotations

import re

from results.figure_builder.core.ordering import natural_key

MIN_POSITIONS = 4
"""Fewest samples or replicate groups that can be called a series."""

_NUMBER = re.compile(r"(\d+(?:\.\d+)?)")


def series_order(names) -> list[str] | None:
    """The names in series order, when exactly one number tells them apart.

    Args:
        names: Group names.

    Returns:
        The ordered names, or ``None`` when there are fewer than
        :data:`MIN_POSITIONS`, the text around the numbers differs, or more
        or fewer than one number varies.
    """
    names = list(names)
    if len(names) < MIN_POSITIONS:
        return None
    split = [_NUMBER.split(str(n)) for n in names]
    if len({tuple(parts[0::2]) for parts in split}) != 1:
        return None
    numbers = list(zip(*[[float(v) for v in parts[1::2]] for parts in split]))
    varying = [column for column in numbers if len(set(column)) > 1]
    if len(varying) != 1 or len(set(varying[0])) != len(names):
        return None
    return sorted(names, key=natural_key)
