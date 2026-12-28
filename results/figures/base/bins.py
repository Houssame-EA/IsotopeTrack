"""The bins of a histogram."""

import numpy as np

MOST_BINS = 20_000
"""More bins than this are never made; the bins get wider instead."""


def bin_edges(values, width, log=False, geometric=True):
    """The edges of bins that hold all values, on multiples of their width.

    The bins can have the same width on a linear axis, or, when they are
    *geometric*, on a logarithmic one. That does not depend on which of the two
    the figure has.

    Args:
        values (Iterable[float]): The values as they stand on the axis: with
            *log* their logarithm.
        width (float): The width of a bin, in the unit of the values, or in
            powers of ten when the bins are *geometric*.
        log (bool): Whether the axis is logarithmic.
        geometric (bool): Whether the bins are even on a logarithmic axis.

    Returns:
        numpy.ndarray | None: The edges as they stand on the axis, or None
        without any value.
    """
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values)]
    if not values.size:
        return None
    width = float(width) if width > 0 else 1.0
    low, high = first, last = float(values.min()), float(values.max())
    if geometric and not log:
        first, last = (float(np.log10(max(value, 1e-300))) for value in (low, high))
    elif log and not geometric:
        first, last = 10.0 ** low, 10.0 ** high
    step = max(width, (last - first) / MOST_BINS)
    edges = np.arange(np.floor(first / step) * step, np.ceil(last / step) * step + step, step)
    if geometric and not log:
        edges = 10.0 ** edges
    elif log and not geometric:
        edges = np.log10(edges[edges > 0])
        if len(edges) < 2:
            return np.array([low - 0.5, high + 0.5])
    return edges if len(edges) > 1 else np.array([low - width, high + width])


def shared_edges(groups, width, log=False, geometric=True):
    """The edges of bins for several groups of values, so that their bars can be compared.

    Args:
        groups (Iterable): The values of each group, see :func:`bin_edges`.
        width (float): The width of a bin.
        log (bool): Whether the axis is logarithmic.
        geometric (bool): Whether the bins are even on a logarithmic axis.

    Returns:
        numpy.ndarray | None: The edges, or None without any value.
    """
    groups = [np.asarray(values, dtype=float) for values in groups if values is not None and len(values)]
    return bin_edges(np.concatenate(groups), width, log, geometric) if groups else None
