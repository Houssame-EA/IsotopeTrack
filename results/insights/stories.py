"""Ready pages about the groups of a Clustering node, for a Figure Builder that is connected to it."""

from __future__ import annotations

import numpy as np

from results.insights.figures.context import FigureContext
from results.insights.figures.groups import group_figure, groups_figure
from results.insights.figures.short import left_out
from results.insights.suggestion import Suggestion


def groups_in(table) -> list[str]:
    """The groups that a page can be made about, those with the most particles first.

    Args:
        table: The particles of the Figure Builder.

    Returns:
        list[str]: Empty when the node is not behind a Clustering node.
    """
    if table is None or not len(table):
        return []
    out = left_out(table)
    counts = {name: int(np.count_nonzero(table.having("cluster", name))) for name in table.clusters() if name not in out}
    return sorted((name for name in counts if counts[name]), key=lambda name: -counts[name])


def page_about(table, group: str | None = None) -> dict | None:
    """The page about all groups, or the story of one.

    Args:
        table: The particles of the Figure Builder.
        group: The name of a group; all of them when it is not given.

    Returns:
        A Figure Builder spec, or None when there is nothing to show.
    """
    counted, source = table.view("counts"), table.cluster_source or {}
    weighed = bool(np.any(table.view("mass").column("total") > 0))
    ctx = FigureContext({"counts", "mass"} if weighed else {"counts"}, table=counted, clusters=True)
    facts = {"tree": bool(source.get("tree")), "map": bool(source.get("map")), "group": group,
             "how": str(source.get("algorithm") or "")}
    about = Suggestion(title="", reasoning="", category="clusters", confidence=1.0, node_type="figure_builder", facts=facts)
    return groups_figure(about, ctx) if group is None else group_figure(about, ctx)
