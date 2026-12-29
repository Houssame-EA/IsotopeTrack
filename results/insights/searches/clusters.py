"""The groups of a Clustering node: all of them, and the ones worth a story of their own."""

from __future__ import annotations

from results.insights.context import AnalysisContext
from results.insights.figures.groups import about_group, groups_said
from results.insights.figures.view import view_of_search
from results.insights.searches.common import figure_spec, say
from results.insights.suggestion import Suggestion

MOST_STORIES = 4
"""How many groups get a card of their own: those that differ between samples first, then the largest."""

SMALLEST_STORY = 0.01
"""Share of the particles that a group needs for its own card, unless it differs between samples."""


def analyse_clusters(ctx: AnalysisContext, progress=None) -> list[Suggestion]:
    """Say which groups the Clustering node has, and tell the story of the most important ones.

    A PCA that kept every component only turns the data, so its groups are those of no PCA; the card says so.

    Args:
        ctx: Context over the whole scope. Only that of a Clustering node gives cards.
        progress: Optional callable receiving status strings.

    Returns:
        list[Suggestion]: One card about all groups and up to :data:`MOST_STORIES` about one group each.
    """
    info = dict(ctx.scope.clustering) if ctx.scope.clusters else {}
    if not info:
        return []
    say(progress, "Describing the groups…")
    view, drawn = view_of_search(ctx), {"tree": info.get("tree"), "map": info["method"] != "None"}
    how = _how(info)
    said = groups_said(view, how)
    if said is None:
        return []
    spec = figure_spec("Counts", kind="bar", title="Particles in each group", value="n_elements", agg="count", group_by="sample", legend=False)
    out = [Suggestion(
        title=said.headline, reasoning=said.measured + _note(info), category="clusters", confidence=0.99, node_type="figure_builder",
        config=spec, explain_key="clusters", facts={**drawn, "how": how},
        details=[("Algorithm", info["algorithm"]), ("Groups", str(info["clusters"])), ("Particles", f"{info['particles']:,}"),
                 ("Scaling", info["scaling"]), ("Reduction", info["method"]), ("Dendrogram", "yes" if info.get("tree") else "no")])]
    total = sum(int(mine.sum()) for mine in view.samples.values())
    stories = [(name, story) for name in view.samples if (story := about_group(view, name)) and (
        story.blue or view.samples[name].sum() >= SMALLEST_STORY * total)]
    stories.sort(key=lambda one: (not one[1].blue, -one[1].value))
    for place, (name, story) in enumerate(stories[:MOST_STORIES]):
        out.append(Suggestion(
            title=story.headline, reasoning=story.measured, category="clusters", confidence=0.95 - 0.02 * place, explain_key="cluster_group",
            node_type="figure_builder", config=spec, facts={**drawn, "group": name},
            details=[("Group", name), ("Part of all particles", f"{story.value:.1f}%")]))
    return out


def _how(info) -> str:
    """How the groups were made, in a few words: ``K-Means on PCA``."""
    where = info["method"] if info["method"] != "None" else "the " + info["scaling"] + " values"
    return f"{info['algorithm']} on {where}"


def _note(info) -> str:
    """A warning when the PCA changed nothing."""
    kept, inputs = info.get("components"), info.get("inputs")
    if info["method"] != "PCA" or not kept or not inputs or kept < inputs:
        return ""
    return (" The PCA kept every component, so the groups are the same as without PCA. Keep 2, 3 or 0.95 of the variance in the "
            "Clustering node to change them.")
