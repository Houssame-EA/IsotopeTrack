"""Put samples in order and recognise their replicates from the names alone.

Used by the ordered map, which follows the particles along any series of
samples (stages, depths, times, distances) without knowing what the series is.
"""

from __future__ import annotations

import re
from collections import defaultdict

_TAIL = re.compile(r'\s*\[[^\]]*\]\s*$')
_BRACKETED = re.compile(r'\s*\(\d+\)$')
_NUMBERED = re.compile(r'^(.*?)(?:[_\-]|\s+)(\d{1,2})$')

MIN_NUMBERED_SERIES = 3
"""Different names needed before a trailing ``_1``, ``_2`` is read as a replicate number."""


def natural_key(name: str) -> list:
    """Sort key that compares the numbers inside names as numbers (2 before 10)."""
    return [(0, float(part), '') if part.replace('.', '', 1).isdigit() else (1, 0.0, part.lower())
            for part in re.split(r'(\d+(?:\.\d+)?)', str(name)) if part]


def _split_tail(name: str) -> tuple[str, str]:
    """The name without its ``[window]`` tail, and that tail."""
    found = _TAIL.search(name)
    return (name[:found.start()], found.group(0)) if found else (name, '')


def merge_replicates(names) -> dict[str, str]:
    """Map every sample name to the name its replicates share.

    A bracketed copy number, as in ``Soil (2)``, always marks a replicate. A
    trailing ``_2`` or ``-2`` is only read as one when at least
    :data:`MIN_NUMBERED_SERIES` different names each carry the numbers 1, 2,
    ... without a gap, so that series such as ``Depth_1 ... Depth_5`` or
    ``Time_10, Time_20`` are left alone.

    Args:
        names: Sample names.

    Returns:
        ``{sample name: merged name}``; a name with no replicate maps to itself.
    """
    names = list(dict.fromkeys(str(n) for n in names))
    heads = {}
    for name in names:
        head, tail = _split_tail(name)
        heads[name] = (_BRACKETED.sub('', head).rstrip(), tail)
    numbered = defaultdict(dict)
    for name, (head, tail) in heads.items():
        found = _NUMBERED.match(head)
        if found:
            numbered[(found.group(1).rstrip(), tail)].setdefault(int(found.group(2)), []).append(name)
    series = {key: members for key, members in numbered.items()
              if len(members) >= 2 and sorted(members) == list(range(1, len(members) + 1))}
    out = {name: head + tail for name, (head, tail) in heads.items()}
    if len(series) >= MIN_NUMBERED_SERIES:
        for (stem, tail), members in series.items():
            for group in members.values():
                for name in group:
                    out[name] = stem + tail
    return out


def ordered_positions(names, order_text: str = '') -> list[str]:
    """The positions of the series, left to right.

    Args:
        names: Position names.
        order_text: Comma separated names giving the order; only the listed
            names are kept. Blank keeps every name in natural order.

    Returns:
        The ordered names.

    Raises:
        ValueError: When *order_text* names a position that does not exist.
    """
    names = list(dict.fromkeys(str(n) for n in names))
    wanted = [part.strip() for part in str(order_text or '').split(',') if part.strip()]
    if not wanted:
        return sorted(names, key=natural_key)
    unknown = [w for w in wanted if w not in names]
    if unknown:
        raise ValueError(f"No sample called '{unknown[0]}'. Samples: {', '.join(names[:12])}")
    return list(dict.fromkeys(wanted))
