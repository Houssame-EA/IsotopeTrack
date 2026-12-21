"""The particle matrix that ② Cluster, ③ Clusters and the sweep all start from."""
from __future__ import annotations

import numpy as np

from results.isotope_values import IsotopeValues

ELEMENT_SHARES = ('Element Mass %', 'Element Mole %')
"""Data types given as a share of the particle's chosen elements."""

PARTICLE_SHARES = ('Particle Mass %', 'Particle Mole %')
"""Data types that are offered but cannot be computed yet."""


def particle_matrix(particles, data_type, data_key, elements):
    """One row per particle and one column per element.

    Args:
        particles (list[dict]): The particles.
        data_type (str): Quantity as shown to the user, such as ``Counts`` or
            ``Element Mass %``.
        data_key (str): Particle key holding that quantity per isotope.
        elements (list[str]): Element columns, in order.

    Returns:
        np.ndarray: The values, 0 where a particle does not hold the element.

    Raises:
        ValueError: For the data types in :data:`PARTICLE_SHARES`.
    """
    if data_type in PARTICLE_SHARES:
        raise ValueError(f"{data_type} cannot be calculated yet, please choose another data type")
    held = (p.get(data_key) for p in particles)
    matrix = IsotopeValues((d if isinstance(d, dict) else {} for d in held), elements).matrix()
    if data_type not in ELEMENT_SHARES:
        return matrix
    totals = np.fromiter((sum(row.tolist()) for row in matrix), float, len(matrix))
    known = totals > 0
    matrix[~known] = 0
    matrix[known] = matrix[known] / totals[known, None] * 100
    return matrix


def common_types(matrix, min_count):
    """Which particles have a combination of elements that is common enough.

    A particle's combination is the set of elements above 0.

    Args:
        matrix (np.ndarray): One row per particle, one column per element.
        min_count (int): Particles that must share the combination.

    Returns:
        np.ndarray: True for each particle to keep.
    """
    if not len(matrix) or not matrix.shape[1]:
        return np.full(len(matrix), len(matrix) >= min_count)
    present = np.packbits(matrix > 0, axis=1)
    combination = np.ascontiguousarray(present).view(f'V{present.shape[1]}').ravel()
    _, which, counts = np.unique(combination, return_inverse=True, return_counts=True)
    return counts[which] >= min_count
