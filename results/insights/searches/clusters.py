"""How a Clustering node made its clusters."""

from __future__ import annotations

from results.insights.context import AnalysisContext
from results.insights.searches.common import figure_spec
from results.insights.suggestion import Suggestion


def analyse_clusters(ctx: AnalysisContext, progress=None) -> list[Suggestion]:
    """Describe how the Clustering node searched made its clusters, with its own map and tree.

    Only for a Clustering node's scope. A PCA that kept every component
    only turns the data, so its clusters are those of no PCA; the card says
    so.
    """
    info = dict(ctx.scope.clustering) if ctx.scope.clusters else {}
    if not info:
        return []
    algorithm, method = info["algorithm"], info["method"]
    k, n, scaling = info["clusters"], info["particles"], info["scaling"]
    variance = info.get("variance") or ()
    axes = ", ".join(f"PC{i + 1} {v * 100:.0f}%" for i, v in enumerate(variance[:2]))
    title = (f"How the clusters were made: {algorithm} on {method}" if method != "None"
             else f"How the clusters were made: {algorithm} on the {scaling} values")
    reasoning = f"{k} clusters from {n:,} particles, their values scaled by {scaling}"
    kept, inputs = info.get("components"), info.get("inputs")
    if method == "PCA":
        reasoning += (f", then a PCA keeping {kept} of {inputs} components" if kept and inputs
                      else ", then a PCA") + (f" ({axes})." if axes else ".")
        if kept and inputs and kept >= inputs:
            reasoning += (" Keeping every component only turns the data round, so the clusters "
                          "are the same as without PCA. Keep 2, 3 or 0.95 of the variance in "
                          "the Clustering node for the PCA to change them.")
    elif method != "None":
        reasoning += f", then a {method} map in {info['dims']} dimensions."
    else:
        reasoning += (". It ran without PCA, t-SNE or UMAP, so it has no map of its own; "
                      "choose one in the Clustering node to see one.")
    if info.get("tree"):
        reasoning += " The figure draws the dendrogram of the hierarchical fit."
    from results.cluster.output import UNCLASSIFIED, unclassified
    left_out = unclassified(g.name for g in ctx.scope.groups) or [UNCLASSIFIED]
    spec = (figure_spec("Counts", kind="pca", title=f"Map of the clustering ({method})",
                        group_by="sample", hidden_groups=left_out, marker_size=8,
                        alpha=0.6)
            if method != "None" else
            figure_spec("Counts", kind="bar", title="Particles in each cluster",
                        value="n_elements", agg="count", group_by="sample",
                        bar_rep_dots=True, legend=False))
    details = [("Algorithm", algorithm), ("Clusters", str(k)), ("Particles", f"{n:,}"),
               ("Scaling", scaling), ("Reduction", method),
               ("Dendrogram", "yes" if info.get("tree") else "no")]
    if kept and inputs:
        details.append(("Components kept", f"{kept} of {inputs}"))
    return [Suggestion(title=title, reasoning=reasoning, category="clusters", confidence=0.99,
                       node_type="figure_builder", config=spec, elements=(),
                       explain_key="clusters", details=details)]
