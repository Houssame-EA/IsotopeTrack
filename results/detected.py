"""What was detected in many particles: every isotope value above 0.

Figures that count, group or sum isotopes all need the same list of values.
:func:`detected` makes it in one pass, and
:class:`Detected` answers the questions the figures ask.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from core.model import GROUPED_FIELDS
from results.particle_reader import as_dicts, isotope_labels, table_of


@dataclass
class Combination:
    """The particles that hold exactly the same isotopes.

    Attributes:
        labels (tuple[str]): The isotopes, as listed by the first such particle.
        values (dict[str, list]): Isotope -> its value in each particle, NaN
            where :func:`detected_amounts` found none.
        sums (dict[str, float]): Isotope -> sum of its values.
        total (float): Sum of all values.
        count (int): Number of particles.
        particles (np.ndarray): Their positions, in order.
    """

    labels: tuple
    values: dict
    sums: dict
    total: float
    count: int
    particles: np.ndarray


class Detected:
    """Every value above 0 of one quantity, particle after particle.

    Attributes:
        count (int): Number of particles, with or without values.
        labels (list[str]): The isotopes found, in the order first met.
        particle (np.ndarray): Position of the particle of each value.
        isotope (np.ndarray): Position in :attr:`labels` of each value.
        value (np.ndarray): The values.
    """

    def __init__(self, count, labels, particle, isotope, value):
        """Keep the values above 0; NaN is left out too.

        Args:
            count (int): Number of particles.
            labels (Sequence[str]): Isotope labels.
            particle (np.ndarray): Position of the particle of each value.
            isotope (np.ndarray): Position in *labels* of each value.
            value (np.ndarray): The values.
        """
        keep = value > 0
        used, first, isotope = np.unique(isotope[keep], return_index=True, return_inverse=True)
        order = np.argsort(first)
        rank = np.empty(len(order), dtype=np.int64)
        rank[order] = np.arange(len(order))
        self.count = count
        self.labels = [labels[i] for i in used[order].tolist()]
        self.particle = particle[keep]
        self.isotope = rank[isotope]
        self.value = value[keep]

    def by_isotope(self):
        """The values of each isotope.

        Returns:
            dict[str, list[float]]: Isotope -> values, in particle order.
        """
        order = np.argsort(self.isotope, kind='stable')
        ends = np.cumsum(np.bincount(self.isotope, minlength=len(self.labels)))
        values = np.split(self.value[order], ends[:-1]) if self.labels else []
        return {label: v.tolist() for label, v in zip(self.labels, values)}

    def particles_per_isotope(self):
        """How many values each isotope has.

        Returns:
            dict[str, int]: Isotope -> number of particles.
        """
        return dict(zip(self.labels, np.bincount(
            self.isotope, minlength=len(self.labels)).tolist()))

    def per_particle(self):
        """The sum of each particle's values.

        Returns:
            np.ndarray: One sum per particle, 0 for those without values.
        """
        return np.bincount(self.particle, weights=self.value, minlength=self.count)

    def grouped(self, group_of):
        """The values of each isotope, with some isotopes added up per particle.

        Args:
            group_of (dict[str, str]): Isotope -> name of the group it is part of.

        Returns:
            dict[str, list[float]]: Isotope or group -> values, in the order
            first met; a particle's groups come after its other isotopes.
        """
        names = [group_of.get(label) for label in self.labels]
        inside = np.array([bool(n) for n in names], dtype=bool)[self.isotope] \
            if self.labels else np.zeros(0, dtype=bool)
        found = []
        alone = Detected(self.count, self.labels, self.particle[~inside],
                         self.isotope[~inside], self.value[~inside])
        for j, (label, values) in enumerate(alone.by_isotope().items()):
            first = int(np.argmax(alone.isotope == j))
            found.append(((int(alone.particle[first]), 0, first), label, values))
        for name in dict.fromkeys(n for n in names if n):
            mine = np.flatnonzero(inside & np.array([n == name for n in names])[self.isotope])
            held, at = np.unique(self.particle[mine], return_inverse=True)
            sums = np.bincount(at, weights=self.value[mine])
            found.append(((int(held[0]), 1, int(mine[0])), name, sums.tolist()))
        out = {}
        for _, name, values in sorted(found, key=lambda item: item[0]):
            out.setdefault(name, []).extend(values)
        return out

    def _sets(self):
        """Which particles hold the same isotopes.

        Returns:
            tuple: Positions of the particles with values, where the values of
            each start, the position in that list for each value, a particle
            of each different set, and the set of each particle.
        """
        held, starts, at = np.unique(self.particle, return_index=True, return_inverse=True)
        present = np.zeros((len(held), len(self.labels)), dtype=bool)
        present[at, self.isotope] = True
        packed = np.ascontiguousarray(np.packbits(present, axis=1))
        _, first, which = np.unique(packed.view(f'V{packed.shape[1]}').ravel(),
                                    return_index=True, return_inverse=True)
        return held, starts, at, first, which

    def names_per_particle(self, separator=' + '):
        """The isotopes of each particle as text, in alphabetical order.

        Args:
            separator (str): Text between two isotopes.

        Returns:
            tuple[np.ndarray, np.ndarray]: The text, empty for the particles
            without values, and the number of isotopes.
        """
        names = np.full(self.count, '', dtype=object)
        if len(self.value):
            held, starts, _, first, which = self._sets()
            ends = np.append(starts[1:], len(self.value))
            texts = np.empty(len(first), dtype=object)
            texts[:] = [separator.join(sorted(self.labels[i] for i in self.isotope[a:b].tolist()))
                        for a, b in zip(starts[first].tolist(), ends[first].tolist())]
            names[held] = texts[which]
        return names, np.bincount(self.particle, minlength=self.count)

    def combinations(self):
        """The particles grouped by the set of isotopes they hold.

        Returns:
            list[Combination]: In the order first met. Particles without any
            value are left out.
        """
        if not len(self.value):
            return []
        held, starts, at, first, which = self._sets()
        known = np.where(np.isnan(self.value), 0.0, self.value)
        sums = np.bincount(at, weights=known)
        totals = np.bincount(which, weights=sums).tolist()
        counts = np.bincount(which).tolist()
        members = np.split(held[np.argsort(which, kind='stable')], np.cumsum(counts)[:-1])
        width = len(self.labels)
        cell = which[at] * width + self.isotope
        order = np.argsort(cell, kind='stable')
        cells, begin, cell_of = np.unique(cell[order], return_index=True, return_inverse=True)
        slot = {c: i for i, c in enumerate(cells.tolist())}
        in_order = self.value[order]
        sums_of = np.bincount(cell_of, weights=known[order]).tolist()
        in_order = in_order.tolist()
        begin = begin.tolist() + [len(in_order)]
        starts = starts.tolist() + [len(self.value)]
        isotope = self.isotope.tolist()
        out = []
        for c, row in sorted(enumerate(first.tolist()), key=lambda item: item[1]):
            slots = {self.labels[i]: slot[c * width + i]
                     for i in isotope[starts[row]:starts[row + 1]]}
            out.append(Combination(
                tuple(slots),
                {label: in_order[begin[k]:begin[k + 1]] for label, k in slots.items()},
                {label: sums_of[k] for label, k in slots.items()},
                totals[c], counts[c], members[c]))
        return out


def detected(particles, field, raw=False):
    """Every value above 0 of one quantity.

    Args:
        particles (ParticleTable): The particles.
        field (str): Quantity, such as ``'elements'`` or ``'element_mass_fg'``.
        raw (bool): Read the real isotopes behind a Particle Classifier's groups.

    Returns:
        Detected: The values.
    """
    table = table_of(particles, raw)
    return Detected(len(table), table.labels, *table.values_in_order(field))


def detected_amounts(particles, field, raw=False):
    """One quantity of every isotope that was detected, which means that it has counts.

    An isotope without a calibration has counts but no mass. It is still in the
    particle, so its value is NaN here, while :func:`detected` leaves it out.

    Args:
        particles (ParticleTable): The particles.
        field (str): Quantity, such as ``'element_mass_fg'``.
        raw (bool): Read the real isotopes behind a Particle Classifier's groups.

    Returns:
        Detected: The values, for the same particles and isotopes whatever the quantity.
    """
    table = table_of(particles, raw)
    found = Detected(len(table), table.labels, *table.values_in_order('elements'))
    if field != 'elements':
        _, _, counts, counted = table.signals('elements')
        _, _, amounts, held = table.signals(field)
        there = counted & (counts > 0)
        amounts = np.asarray(amounts, dtype=float)
        found.value = np.where(held & (amounts > 0), amounts, np.nan)[there]
    return found


def detected_for_role(particles, field, role, scope):
    """Every value above 0, under the names a classifier role gives them.

    Args:
        particles (ParticleTable): The particles.
        field (str): Quantity.
        role (str): Role of the classifier in the figure, see
            :mod:`results.classifier_view`.
        scope (str): What a classifier group adds up.

    Returns:
        Detected: The values, by isotope or by classifier group.
    """
    from results import classifier_view as cv
    if role == cv.ROLE_OFF:
        return detected(particles, field, raw=True)
    if scope == cv.SCOPE_DEFINITION and field in GROUPED_FIELDS:
        return detected(particles, field)
    return _from_pairs(cv.composition_items_for_role(p, field, role, scope)
                       for p in as_dicts(particles, field, *cv.CLASSIFIER_KEYS))


def labels_for_role(particles, field, role, scope):
    """Every name that occurs under a classifier role, whatever its value.

    Args:
        particles (ParticleTable): The particles.
        field (str): Quantity.
        role (str): Role of the classifier in the figure.
        scope (str): What a classifier group adds up.

    Returns:
        set[str]: Isotopes, or classifier groups.
    """
    from results import classifier_view as cv
    if role == cv.ROLE_OFF:
        return isotope_labels(particles, field, raw=True)
    if scope == cv.SCOPE_DEFINITION and field in GROUPED_FIELDS:
        return isotope_labels(particles, field)
    return {label for p in as_dicts(particles, field, *cv.CLASSIFIER_KEYS)
            for label, _ in cv.composition_items_for_role(p, field, role, scope)}


def _from_pairs(rows):
    """Collect ``(label, value)`` pairs, one group of them per particle."""
    position = {}
    particle, isotope, value = [], [], []
    count = 0
    for pairs in rows:
        for label, v in pairs:
            particle.append(count)
            isotope.append(position.setdefault(label, len(position)))
            value.append(v)
        count += 1
    return Detected(count, list(position), np.array(particle, dtype=np.int64),
                    np.array(isotope, dtype=np.int64), np.array(value, dtype=float))
