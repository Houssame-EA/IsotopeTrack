"""Names of samples: short ones for figures, those of one material measured again, and blanks."""
from __future__ import annotations

import functools
import re

LONG = 20
"""Names are made shorter when one has more letters than this."""

ENOUGH = 18
"""No more is taken away once all have at most so many letters."""

MOST = 24
"""What is in brackets, and then the middle, is left out of names that are still longer than this."""

_TIME = re.compile(
    r"[_\-\s]*(?<!\d)(?:19|20)\d{2}[-_.]?(?:0[1-9]|1[0-2])[-_.]?(?:0[1-9]|[12]\d|3[01])"
    r"(?:[_\-\sT]*\d{1,2}[h:.\-]\d{2}(?:[m:.\-]\d{2}s?)?)?(?![\dA-Za-z])")
"""When a sample was measured, as instruments write it behind its name, such as ``_2022-12-13_15h42m14s``."""

_BLANK = re.compile(r"(?<![a-z])(?:blanks?|blk|blanc|mq|milli-?q|mqw)(?![a-z])", re.IGNORECASE)


def without_time(name):
    """A name without the date and time that an instrument wrote in it.

    Args:
        name (str): The name of a sample.

    Returns:
        str: The name itself when nothing else would be left.
    """
    return _TIME.sub("", str(name)).strip("_- ") or str(name)


def is_blank(name):
    """Whether a sample is a blank by its name, such as ``"N136_blank"`` or ``"MQ 2"``.

    Args:
        name (str): The name of a sample.
    """
    return bool(_BLANK.search(str(name)))


def short_names(names):
    """Shorter names for samples whose names are too long for a figure.

    The date and time go first, then what all names have in common until they are short enough, then the parts that are not needed to tell the
    samples apart, the longest first, and at last what is in brackets and the middle. The names stay different from each other.

    Args:
        names (Iterable[str]): The names of all samples that are shown together.

    Returns:
        dict[str, str]: The short name of each; the name itself when none is too long.
    """
    names = list(dict.fromkeys(map(str, names)))
    if not names or max(map(len, names)) <= LONG:
        return {name: name for name in names}
    plain = [without_time(name) for name in names]
    if len(set(plain)) < len(names):
        plain = names
    parts = [name.split("_") for name in plain]
    if len(names) > 1 and max(map(len, plain)) > ENOUGH:
        parts = _needed(parts)
    short = ["_".join(row) for row in parts]
    for cut in (_without_brackets, _middle_out):
        less = [cut(name) if len(name) > MOST else name for name in short]
        if len(set(less)) == len(names):
            short = less
    return dict(zip(names, short))


def _without_brackets(name):
    """A name without what is in brackets, such as ``Ag+CeO2`` of ``Ag+CeO2(50ppt_7000000x)``."""
    return re.sub(r"\s*\([^()]*\)", "", name).strip("_- ") or name


def _middle_out(name):
    """The beginning and the end of a name."""
    return f"{name[:MOST - 8]}\N{HORIZONTAL ELLIPSIS}{name[-7:]}"


def _needed(parts):
    """The parts of names without those that are not needed, see :func:`short_names`."""
    def longest(rows):
        return max(len("_".join(row)) for row in rows)

    def without(rows, place):
        return [row[:place] + row[place + 1:] for row in rows]

    place = 0
    while longest(parts) > ENOUGH and place < min(map(len, parts)):
        if len({row[place] for row in parts}) > 1:
            place += 1
        elif all(without(parts, place)):
            parts = without(parts, place)
        else:
            break
    while longest(parts) > ENOUGH and len({len(row) for row in parts}) == 1 and len(parts[0]) > 1:
        shorter = [rows for rows in (without(parts, place) for place in range(1, len(parts[0])))
                   if len({tuple(row) for row in rows}) == len(rows)]
        if not shorter:
            break
        parts = min(shorter, key=longest)
    return parts


def group_names(short, groups):
    """Short names for groups of samples that were measured again, from the short names of their samples.

    Args:
        short (dict[str, str]): From :func:`short_names`.
        groups (Iterable[tuple[str, Iterable[str]]]): The name of each group and its samples.

    Returns:
        dict[str, str]: The short name of each group, what its samples have in common; the name of a group itself
        when that is not enough to tell it apart.
    """
    found = {}
    for name, members in groups:
        rows = [short.get(member, member).split("_") for member in members]
        shared = rows[0]
        for row in rows[1:]:
            shared = [one for one, other in zip(shared, row) if one == other]
        text = "_".join(shared).strip("_- ")
        found[name] = text if text and any(short.get(member, member) != member for member in members) else name
    taken = list(found.values())
    return {name: text if taken.count(text) == 1 else name for name, text in found.items()}


def shortened(text, short):
    """A text with the short names of the samples in it.

    Args:
        text (str): Any text.
        short (dict[str, str]): Name to short name.

    Returns:
        str: The text.
    """
    found = _pattern(tuple(name for name in short if short[name] != name)) if text else None
    return found.sub(lambda name: short[name.group()], text) if found else text


@functools.lru_cache(maxsize=16)
def _pattern(names):
    """What finds any of some names in a text, the longest first; None without names."""
    return re.compile("|".join(map(re.escape, sorted(names, key=len, reverse=True)))) if names else None
