"""The particles of a finding as plain arrays, the same for the search and for the figure.

What a card says and what its figure says are worked out by the same functions. The search has the particles in an
:class:`~results.insights.context.AnalysisContext`, the figure in the table of the Figure Builder; both give a :class:`View`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from results.insights import evidence as ev
from results.insights.figures.context import FigureContext, expression_of, unit_of
from utils.unit import units

MASS = "element_mass_fg"


@dataclass
class View:
    """Particles, and which sample and run each belongs to.

    Attributes:
        prefix (str): The quantity of :meth:`amount`: ``"mass"`` in the chosen unit, or ``"counts"``.
        samples (dict[str, np.ndarray]): Sample -> which particles are its own.
        runs (dict[str, list[np.ndarray]]): Sample -> the same for each of its runs.
        isotopes (tuple[str]): All isotopes of the particles.
    """

    prefix: str
    samples: dict
    runs: dict
    isotopes: tuple = ()
    _read: object = field(repr=False, default=None)
    _known: dict = field(repr=False, default_factory=dict)

    def amount(self, isotope):
        """How much of an isotope is in each particle, 0 where it was not found."""
        return self._values(isotope, self.prefix)

    def amount_in_counts(self, isotope):
        """The signal of an isotope in each particle, whatever the quantity of the figure."""
        return self._values(isotope, "counts")

    def has(self, isotope):
        """Which particles have an isotope."""
        return self._values(isotope, "counts") > 0

    def _values(self, isotope, prefix):
        key = (isotope, prefix)
        if key not in self._known:
            found = self._read(isotope, prefix)
            self._known[key] = np.nan_to_num(np.asarray(found, dtype=float))
        return self._known[key]


def view_of_table(ctx: FigureContext) -> View:
    """The particles that a figure draws."""
    table = ctx.table
    sample, run = table.column("sample"), table.column("replicate")
    samples = {str(name): sample == name for name in table.samples()}
    runs = {name: [mine & (run == one) for one in dict.fromkeys(run[mine].tolist())] for name, mine in samples.items()}

    def read(isotope, prefix):
        return ev._eval(table, expression_of(prefix, isotope)) if isotope in table.labels else np.zeros(len(table))
    return View(unit_of(ctx), samples, runs, tuple(table.labels), read)


def view_of_search(ctx) -> View:
    """The particles that a search looks at, with the replicate groups as samples.

    Args:
        ctx (AnalysisContext): Context over the whole scope.
    """
    masses, _detected = ctx.matrix_for(MASS)
    place = {name: index for index, name in enumerate(ctx.sample_names)}
    runs = {group.name: [ctx.sample_idx == place[member] for member in group.members if member in place]
            for group in ctx.scope.groups} or {name: [ctx.sample_idx == index] for name, index in place.items()}
    samples = {name: np.logical_or.reduce(masks) for name, masks in runs.items() if masks}

    def read(isotope, prefix):
        if prefix == "counts":
            return ctx.matrix[isotope] if isotope in ctx.matrix else np.zeros(ctx.n)
        return units.convert(masses[isotope], "mass") if isotope in masses else np.zeros(ctx.n)
    return View("mass" if len(masses) else "counts", samples, {name: runs[name] for name in samples},
                tuple(ctx.matrix), read)
