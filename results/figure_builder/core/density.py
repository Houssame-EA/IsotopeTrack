"""How dense values lie: a Gaussian kernel density that is also fast for many particles.

A few values are worked out as in :class:`scipy.stats.gaussian_kde`. With many,
that would take a term for each pair of a particle and a place. They are
counted on a fine grid instead, the grid is smoothed with the same kernel, and
the density is read from it. Steps are a small part of the width of the kernel,
so the result is the same to about one part in a thousand.
"""

from __future__ import annotations

import numpy as np
from scipy import ndimage, stats

MANY = 2000
"""Values from which the grid is used."""

STEPS = 20
"""Steps of the grid in the width of the kernel; :data:`STEPS_2D` in two directions."""

STEPS_2D = 8

REACH = 5
"""How many widths of the kernel are looked at on each side."""

MOST_2D = 3000
"""Most steps of the grid in each of two directions."""


def density_on(values, at):
    """Density of values at some places.

    Args:
        values (np.ndarray): The values, all finite.
        at (np.ndarray): The places.

    Returns:
        np.ndarray: The density at each place, zeros when all values are the same.
    """
    if values.size < 3 or np.ptp(values) == 0:
        return np.zeros(np.shape(at))
    if values.size <= MANY:
        return stats.gaussian_kde(values)(at)
    width = np.std(values, ddof=1) * values.size ** (-1 / 5)
    step = width / STEPS
    start = values.min() - REACH * width
    counted = _counted([(values - start) / step], [int(np.ptp(values) / step) + 2 * REACH * STEPS + 3])
    smooth = ndimage.gaussian_filter1d(counted, STEPS, mode='constant', truncate=REACH) / (values.size * step)
    return np.interp(at, start + step * np.arange(len(smooth)), smooth, left=0.0, right=0.0)


def density_on_plane(points, at):
    """Density of points at some places of a plane.

    Args:
        points (np.ndarray): The points, ``(2, n)``, all finite and not on one line.
        at (np.ndarray): The places, ``(2, m)``.

    Returns:
        np.ndarray: The density at each place.
    """
    count = points.shape[1]
    if count <= MANY:
        return stats.gaussian_kde(points)(at)
    shape = np.linalg.cholesky(np.cov(points))
    turned, places = (np.linalg.solve(shape, some) for some in (points, at))
    width = count ** (-1 / 6)
    low = turned.min(axis=1) - REACH * width
    size = turned.max(axis=1) + REACH * width - low
    step = max(width / STEPS_2D, size.max() / MOST_2D)
    counted = _counted((turned - low[:, None]) / step, (size / step).astype(int) + 2)
    smooth = ndimage.gaussian_filter(counted, width / step, mode='constant', truncate=REACH)
    found = ndimage.map_coordinates(smooth, (places - low[:, None]) / step, order=3, mode='constant')
    return np.clip(found, 0, None) / (count * step ** 2 * np.linalg.det(shape))


def _counted(places, sizes):
    """Count points on a grid, each shared by the steps around it.

    Args:
        places (Sequence[np.ndarray]): Where each point is, in steps, for each direction.
        sizes (Sequence[int]): Steps of the grid in each direction.

    Returns:
        np.ndarray: The grid.
    """
    whole = [np.floor(place).astype(np.intp) for place in places]
    rest = [place - low for place, low in zip(places, whole)]
    grid = np.zeros(int(np.prod(sizes)))
    for corner in np.ndindex(*(2,) * len(whole)):
        share, index = 1.0, 0
        for low, part, side, size in zip(whole, rest, corner, sizes):
            share = share * (part if side else 1 - part)
            index = index * int(size) + low + side
        grid += np.bincount(index, weights=share, minlength=len(grid))
    return grid.reshape([int(size) for size in sizes])
