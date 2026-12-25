"""What the names of ionic standards tell: their concentration, in ppb, and their elements."""
from __future__ import annotations

import re

PPB = {"ppb": 1.0, "ppm": 1000.0, "ppt": 0.001, "ng/L": 0.001, "µg/L": 1.0, "mg/L": 1000.0}
"""How many ppb one of each unit is."""

BLANKS = ("blank", "blanc", "blk", "background", "bkg", "zero")
"""Words in the name of a standard that has none of the element."""

_NUMBER = r"(\d+(?:\.\d+)?)"
_PER_LITRE = r"(?:/l|\s*l[-/]1)"
_PATTERNS = (
    (rf"{_NUMBER}\s*ppb", "ppb"),
    (rf"{_NUMBER}\s*[\u03bc\u00b5u]g{_PER_LITRE}", "µg/L"),
    (rf"{_NUMBER}\s*ppm", "ppm"),
    (rf"{_NUMBER}\s*mg{_PER_LITRE}", "mg/L"),
    (rf"{_NUMBER}\s*ppt", "ppt"),
    (rf"{_NUMBER}\s*ng{_PER_LITRE}", "ng/L"),
    (rf"{_NUMBER}\s*$", None),
    (rf"^{_NUMBER}(?:\D|$)", None),
)
"""How a concentration is written in a name, with its unit; the first one that fits counts."""


def in_ppb(value, unit):
    """A concentration in ppb.

    Args:
        value (float): The concentration.
        unit (str): Its unit, see :data:`PPB`.

    Returns:
        float: The same in ppb.
    """
    return value * PPB[unit]


def concentration_in(name):
    """The concentration that the name of a standard tells.

    Args:
        name (str): Such as ``"Au 5 ppb"``, ``"blank"`` or ``"10"``.

    Returns:
        tuple[float, str | None] | None: The value and its unit, None for a
        number without a unit. None when the name tells no concentration.
    """
    name = name.lower().strip()
    if any(word in name for word in BLANKS):
        return 0.0, None
    for pattern, unit in _PATTERNS:
        found = re.search(pattern, name)
        if found:
            return float(found[1]), unit
    numbers = (float(number) for number in re.findall(rf"\b{_NUMBER}\b", name))
    return next(((number, None) for number in numbers if 0.01 <= number <= 10000), None)


def standards_in_sample_name(sample_name, presets):
    """
    Named multi-element standards (preset lists) found in a sample name.

    A preset such as ``71A``, ``68A-B`` or ``CMS-1 Rare Earth`` matches in
    any case, with ``-``, ``_``, ``.`` or a space (or nothing) between its
    characters, and not inside a longer word or number: ``71A_2ppb`` and
    ``68a_b 1 ppb`` match, ``171A`` does not. For a preset with spaces its
    first word alone (``CMS-1``) also matches.

    Args:
        sample_name: The sample (file or folder) name.
        presets: {preset name: [element symbols]}.

    Returns:
        (set of element symbols of the matched presets,
         sample name with the matched text blanked out).
    """
    found = set()
    remaining = sample_name
    names = []
    for preset in presets:
        names.append((preset, preset))
        head = preset.split(' ')[0]
        if head != preset:
            names.append((head, preset))
    names.sort(key=lambda item: -len(item[0]))
    for text, preset in names:
        chars = [re.escape(c) for c in text if c.isalnum()]
        if not chars:
            continue
        pattern = r'(?<![A-Za-z0-9])' + r'[-_. ]?'.join(chars) + r'(?![A-Za-z0-9])'
        if re.search(pattern, remaining, flags=re.IGNORECASE):
            found.update(presets[preset])
            remaining = re.sub(pattern, ' ', remaining, flags=re.IGNORECASE)
    return found, remaining


def elements_in_sample_name(sample_name, elements, presets=None):
    """
    Elements named in a calibration sample name.

    A name is cut into letter runs (digits, spaces and punctuation separate
    them). A run counts when it spells one or more element symbols with
    their exact capitalisation (``Fe``, ``FeCe``, the ``Ce`` of ``140Ce``),
    so lower-case unit text such as ``ppb`` is never read as ``Pb``, and
    all-capital words of three letters or more (``PPB``, ``ICP``, ``STD``)
    are ignored. Full
    element names (``Iron``, ``cerium``) are recognised in any case. When
    *presets* is given, named standards such as ``71A`` contribute all
    their elements (see :func:`standards_in_sample_name`), and their text
    is not read again as symbols (``68B-C`` is not boron and carbon).

    Args:
        sample_name: The sample (file or folder) name.
        elements: Periodic-table entries, each with ``symbol`` and ``name``.
        presets: Optional {standard name: [element symbols]}.

    Returns:
        set of element symbols found in the name.
    """
    symbols = {e['symbol'] for e in elements}
    names = {str(e.get('name', '')).lower(): e['symbol'] for e in elements if e.get('name')}
    found = set()
    if presets:
        found, sample_name = standards_in_sample_name(sample_name, presets)

    def split_symbols(run):
        if not run:
            return []
        for size in (2, 1):
            head = run[:size]
            if len(head) == size and head in symbols:
                rest = split_symbols(run[size:])
                if rest is not None:
                    return [head] + rest
        return None

    for run in re.findall(r'[A-Za-z]+', sample_name):
        if run.lower() in names:
            found.add(names[run.lower()])
            continue
        if len(run) >= 3 and run.isupper():
            continue
        parts = split_symbols(run) if run[0].isupper() else None
        if parts:
            found.update(parts)
    return found
