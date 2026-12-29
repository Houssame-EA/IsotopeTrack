"""Which particles were detected but have no mass, moles or diameter, for the message below a figure."""

import numpy as np

from results.figures.base.quantities import FIELDS
from results.particle_reader import particle_values, table_of

MOST_NAMES = 6
"""How many windows, samples or isotopes the message names."""

WORDS = (("mass", "mass"), ("mole", "moles"), ("diameter", "diameter"))


def missing_amounts(input_data, kind):
    """What to write about detected particles without the kind of data of a figure.

    Args:
        input_data (dict | None): The particles of one or several samples.
        kind (str): The kind of data, such as ``"Element Mass (fg)"``.

    Returns:
        str: The message, empty when every isotope has values.
    """
    field, particles = FIELDS.get(kind, "elements"), (input_data or {}).get("particle_data")
    if field == "elements" or not particles:
        return ""
    table = table_of(particles, True)
    particle, isotope, counts, counted = table.signals("elements")
    _, _, amounts, held = table.signals(field)
    there = counted & (np.asarray(counts) > 0)
    lost = there & ~(held & (np.asarray(amounts, dtype=float) > 0))
    if not lost.any():
        return ""
    word = next(text for part, text in WORDS if part in kind.lower())
    names, group = _groups(table)
    size = len(table.labels)
    cell = group[particle] * size + isotope
    seen, gone = (np.bincount(cell[mask], minlength=len(names) * size).reshape(-1, size) for mask in (there, lost))
    never = (seen > 0) & (seen == gone)
    nothing = (seen.sum(axis=1) > 0) & (seen.sum(axis=1) == gone.sum(axis=1))
    parts = []
    if nothing.any():
        count = np.unique(particle[there & nothing[group[particle]]]).size
        where = _listed([name for name, found in zip(names, nothing) if found])
        parts.append(f"{count:,} particles have no {word}: {where}. "
                     "Check the transport rate and the sensitivity there.")
    isotopes = [label for label, found in zip(table.labels, never[~nothing].any(axis=0)) if found]
    if isotopes:
        parts.append(f"No {word} for {_listed(isotopes)}: check the calibration.")
    return " ".join(parts)


def _groups(table):
    """The windows of a batch, or else the samples, and which of them each particle is from."""
    for field in ("source_window", "source_sample"):
        values = [value or "" for value in particle_values(table, field)]
        if any(values):
            places = {name: place for place, name in enumerate(dict.fromkeys(values))}
            return list(places), np.fromiter(map(places.get, values), dtype=np.int64, count=len(values))
    return ["this sample"], np.zeros(len(table), dtype=np.int64)


def _listed(names):
    """Some names as text, and how many more there are."""
    more = len(names) - MOST_NAMES
    return ", ".join(names[:MOST_NAMES]) + (f" and {more} more" if more > 0 else "")
