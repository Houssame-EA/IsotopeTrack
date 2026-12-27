"""The figures about types of particles and about clusters."""

from __future__ import annotations

from results.insights.figures.context import FigureContext
from results.insights.figures.panels import (
    can_check,
    detail_of,
    detection_box,
    detection_caption,
    figure_panel,
    minerals_for,
    significance_sentence,
    significance_settings,
    with_and_without,
)


def _type_definition(s) -> dict:
    """The particle-type definition carried by a types card."""
    for panel in (s.config or {}).get("panels") or []:
        if (panel.get("types") or {}).get("types"):
            return panel["types"]
    return {}


def _type_panels(s, definition, title):
    """The card's own PCA panel, retitled for the story."""
    base = dict(((s.config or {}).get("panels") or [{}])[0])
    for k in ("id", "rect"):
        base.pop(k, None)
    base["title"] = title
    return base


def left_out(ctx: FigureContext) -> list[str]:
    """The groups of particles a Clustering node left out, hidden from cluster figures."""
    from results.cluster.output import UNCLASSIFIED, unclassified
    names = ctx.table.samples() if ctx.table is not None and len(ctx.table) else []
    return unclassified(names) or [UNCLASSIFIED]


def cluster_word(ctx: FigureContext) -> str:
    """What one group of a cluster figure is: a cluster, or a cluster in one sample."""
    return "cluster in one sample" if ctx.by_sample else "cluster"


def clusters_story(s, ctx):
    """How a Clustering node made its clusters: its own map and tree, their make-up and size."""
    hide = {"hidden_groups": left_out(ctx)}
    method = detail_of(s, "Reduction")
    story = []
    if method in ("PCA", "t-SNE", "UMAP"):
        story.append((figure_panel("pca", f"Map of the clustering ({method})", group_by="sample",
                                   marker_size=8, alpha=0.6, **hide),
                      f"Every clustered particle on the {method} the clustering ran in, coloured "
                      f"by its {cluster_word(ctx)}" + ("; arrows are the loadings of the isotopes."
                                           if method == "PCA" else ".")))
    if detail_of(s, "Dendrogram") == "yes":
        story.append((figure_panel("cluster_tree", "Dendrogram of the hierarchical fit"),
                      "The top of the tree the hierarchical clustering built; the dashed line is "
                      "where it is cut into the clusters."))
    story.append((figure_panel("composition", "Average make-up of each cluster", group_by="sample",
                               horizontal=True, **hide),
                  f"The average share of each element in a particle of each {cluster_word(ctx)}."))
    story.append((figure_panel("bar", "Particles in each cluster", value="n_elements", agg="count",
                               group_by="sample", bar_rep_dots=True, xtick_rotation=30, legend=False),
                  f"How many particles each {cluster_word(ctx)} holds; each dot is one of its "
                  f"{'replicates' if ctx.by_sample else 'real samples'}."))
    return story


def types_overview_story(s, ctx):
    definition = _type_definition(s)
    if not definition:
        return []
    basis = "mass" if definition.get("prefix") == "mass" else "counts"
    els = ", ".join(f"{definition['prefix']}:{e}" for e in definition["elements"])
    common = {"group_by": "types", "types": definition, "show_other": False}
    return [
        (_type_panels(s, definition, "Compositions on two principal components"),
         "Each dot is a particle with two or more elements, placed by its composition as centred "
         "log-ratios, so its size does not matter; arrows show which elements pull particles "
         "apart. Colours are the types that passed every check."),
        (figure_panel("composition", "Average make-up of each type", isotopes=els, horizontal=True,
                      **common),
         f"The average share of each element in a particle of each type, by {basis}."),
        (figure_panel("strip", "Particle size by type, coloured by sample", value="total",
                      strip_horizontal=True, strip_color="sample", log_y=True, strip_summary="median_iqr",
                      marker_size=8, alpha=0.55, filter="n_elements >= 2", **common),
         f"The total {basis} of every typed particle, coloured by the sample it came from: which "
         "samples hold each type, and whether its particles are large or small."),
        (figure_panel("pie", "Share of each type", pie_mode="groups", pie_labels="name_pct",
                      filter="n_elements >= 2", **common),
         "How the typed particles split between the types; particles too far from every type "
         "are left out."),
    ]


def particle_type_story(s, ctx):
    definition = _type_definition(s)
    name = detail_of(s, "Type")
    if not definition or not name:
        return []
    prefix = definition.get("prefix") or "mass"
    basis = "mass" if prefix == "mass" else "counts"
    main = s.elements[0]
    only = {"types": definition, "type_only": name}
    entry = next((t for t in definition["types"] if t.get("name") == name), {})
    present = entry.get("present") or {}
    inside = [e for e in definition["elements"] if present.get(e, 1.0) >= 0.1]
    els = ", ".join(f"{prefix}:{e}" for e in definition["elements"])
    story = [
        (_type_panels(s, definition, f"{name} among all particle types"),
         f"The {name} particles (coloured) against the other types (grey) on the first two "
         "principal components of composition."),
        (figure_panel("composition", "Average make-up of each type", isotopes=els, horizontal=True,
                      group_by="types", types=definition, show_other=False),
         f"The make-up of {name} next to the other types, by {basis}."),
        (figure_panel("corr_matrix", f"Which elements move together in {name}",
                      isotopes=", ".join(f"{prefix}:{e}" for e in inside),
                      corr_method="spearman", log_values=True, **only),
         "Rank correlations inside this type only. Elements that rise together here belong to "
         "the same phase; inside a type, correlations are no longer driven by mixing different "
         "kinds of particles."),
    ]
    if ctx.multi_sample:
        tests = significance_settings(ctx.groups)
        story.append((figure_panel("box", f"{main} per particle of {name}, by sample",
                                   value=f"{prefix}:{main}", group_by="sample", log_y=True, **only,
                                   **tests),
                      f"How much {main} a {name} particle holds in each sample."
                      + significance_sentence(ctx.groups, f"{main} {basis}")))
    else:
        story.append((figure_panel("histogram", f"{main} per particle of {name}", value=f"{prefix}:{main}",
                                   log_x=True, bins=40, **only),
                      f"How much {main} a {name} particle holds."))
    partial = sorted((e for e in inside if e != main and 0.1 <= present.get(e, 1.0) < 0.95),
                     key=lambda e: present[e])
    minor = next((m for m in partial if can_check(ctx, main, m)), None)
    if minor:
        story.append((detection_box(ctx, main, minor, f"Could {minor} be seen in {name}?",
                                    **with_and_without(main, minor), **only),
                      f"Only {100 * present[minor]:.0f}% of {name} particles show {minor}. "
                      + detection_caption(main, minor)
                      + f" If the {name} particles without {minor} sit below the line, they are "
                        f"probably the same type with {minor} too small to detect."))
    if len(s.elements) >= 3:
        a, b, c = s.elements[:3]
        molar = "moles" in ctx.quantities
        refs = minerals_for([a, b, c]) if molar else []
        corner = (lambda e: f"moles:{e}") if molar else (lambda e: e)
        story.append((figure_panel("ternary", f"{a}–{b}–{c} in {name}" + (" (moles)" if molar else ""),
                                   a=corner(a), b=corner(b), c=corner(c),
                                   tern_refs=", ".join(refs + ["upper crust"]) if refs else "", **only),
                      f"The {a}–{b}–{c} make-up of each {name} particle"
                      + ("; diamonds mark ideal mineral formulas and the upper crust, for "
                         "orientation." if refs else ".")))
    return story
