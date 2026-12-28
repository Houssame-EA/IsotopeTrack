"""The order in which a figure shows the isotopes."""

from results.utils_sort import element_alphabetical_key

UNSORTED, ASCENDING, DESCENDING, ALPHABETICAL = SORTINGS = (
    "No Sorting", "Ascending", "Descending", "Alphabetical")
"""The orders that the user can choose; without one it is by mass."""


def in_order(isotopes, sorting, size_of):
    """The isotopes in the order that the user chose.

    Args:
        isotopes (Iterable[str]): The isotopes by mass.
        sorting (str): One of :data:`SORTINGS`.
        size_of (callable): Gives the number of an isotope that ascending and
            descending go by.

    Returns:
        list[str]: The isotopes.
    """
    if sorting == ALPHABETICAL:
        return sorted(isotopes, key=element_alphabetical_key)
    if sorting in (ASCENDING, DESCENDING):
        return sorted(isotopes, key=size_of, reverse=sorting == DESCENDING)
    return list(isotopes)
