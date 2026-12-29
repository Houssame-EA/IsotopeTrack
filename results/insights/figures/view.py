"""The particles of a finding as plain arrays, the same for the search and for the figure.

What a card says and what its figure says are worked out by the same functions. The search has the particles in an
:class:`~results.insights.context.AnalysisContext`, the figure in the table of the Figure Builder; both give a :class:`View`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from results.cluster.output import UNCLASSIFIED
from results.insights import evidence as ev
from results.insights.canvas_nodes import CLUSTER_SEP, cluster_of
from results.insights.figures.context import FigureContext, expression_of, unit_of
from results.insights.figures.short import left_out
from results.insights.searches.common import arrival_times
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
        run_names (dict[str, list[str]]): Sample -> the names of its runs, in the order of ``runs``.
        places (dict[str, tuple[str, str]]): For the groups of a Clustering node, the name of a run -> the real sample
            and run that it is.
    """

    prefix: str
    samples: dict
    runs: dict
    isotopes: tuple = ()
    run_names: dict = field(default_factory=dict)
    places: dict = field(default_factory=dict)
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

    def times(self):
        """When each particle arrived, in seconds; not a number where it is not known."""
        if "time" not in self._known:
            self._known["time"] = np.asarray(self._read(None, "time"), dtype=float)
        return self._known["time"]

    def _values(self, isotope, prefix):
        key = (isotope, prefix)
        if key not in self._known:
            found = self._read(isotope, prefix)
            self._known[key] = np.nan_to_num(np.asarray(found, dtype=float))
        return self._known[key]


def view_of_table(ctx: FigureContext) -> View:
    """The particles that a figure draws."""
    table = ctx.table
    groups = ctx.clusters and table.clusters()
    sample, run = table.column("cluster" if groups else "sample"), table.column("replicate")
    out = left_out(table) if ctx.clusters else ()
    samples = {str(name): sample == name for name in groups or table.samples() if name not in out}
    called = {name: list(dict.fromkeys(run[mine].tolist())) for name, mine in samples.items()}
    runs = {name: [mine & (run == one) for one in called[name]] for name, mine in samples.items()}

    def read(isotope, prefix):
        if prefix == "time":
            return ev._eval(table, "time")
        return ev._eval(table, expression_of(prefix, isotope)) if isotope in table.labels else np.zeros(len(table))
    return View(unit_of(ctx), samples, runs, tuple(table.labels), called, _places(zip(table.column("sample").tolist(), run.tolist())) if ctx.clusters else {}, read)


def view_of_search(ctx) -> View:
    """The particles that a search looks at, with the replicate groups as samples.

    Args:
        ctx (AnalysisContext): Context over the whole scope.
    """
    masses, _detected = ctx.matrix_for(MASS)
    place = {name: index for index, name in enumerate(ctx.sample_names)}
    called = {}
    for group in ctx.scope.groups:
        name = cluster_of(group.name) if ctx.scope.clusters else group.name
        if not ctx.scope.clusters or name != UNCLASSIFIED:
            called.setdefault(name, []).extend(member for member in group.members if member in place)
    called = called or {name: [name] for name in place}
    runs = {name: [ctx.sample_idx == place[member] for member in members] for name, members in called.items()}
    samples = {name: np.logical_or.reduce(masks) for name, masks in runs.items() if masks}

    def read(isotope, prefix):
        if prefix == "time":
            return arrival_times(ctx)
        if prefix == "counts":
            return ctx.matrix[isotope] if isotope in ctx.matrix else np.zeros(ctx.n)
        return units.convert(masses[isotope], "mass") if isotope in masses else np.zeros(ctx.n)
    return View("mass" if len(masses) else "counts", samples, {name: runs[name] for name in samples},
                tuple(ctx.matrix), {name: called[name] for name in samples}, _places(
                    (group.name, member) for group in ctx.scope.groups for member in group.members) if ctx.scope.clusters else {}, read)


def _places(pairs) -> dict:
    """The real sample and run behind the names that a Clustering node sends on.

    Args:
        pairs: ``(group, run)`` names, such as ``("Fe · A6", "Fe · A6 · A6_1")`` or ``("Fe · A6", "A6_1")``. The group has
            no sample in its name when the node was fed with one.
    """
    return {run: (str(group).partition(CLUSTER_SEP)[2], str(run).rsplit(CLUSTER_SEP, 1)[-1]) for group, run in set(pairs)}
