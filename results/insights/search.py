"""All searches: which there are, in which order they run, and which findings are shown."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from core.sample_names import shortened
from results.insights import robustness as _robustness
from results.insights import series as _series
from results.insights.context import AnalysisContext
from results.insights.isotope_names import symbol_of
from results.insights.replicates import ReplicateGroup
from results.insights.searches.clusters import analyse_clusters
from results.insights.searches.company import (
    analyse_cooccurrence,
    analyse_network,
    analyse_rare,
)
from results.insights.searches.comparison import analyse_comparison
from results.insights.searches.composition import (
    analyse_composition,
    analyse_single_multi,
    analyse_ternary,
)
from results.insights.searches.correlation import analyse_correlation
from results.insights.searches.differences import said_again
from results.insights.searches.distribution import analyse_distribution
from results.insights.searches.interference_cards import analyse_interference
from results.insights.searches.isotope_ratios import (
    analyse_isotope_groups,
    analyse_isotope_ratios,
)
from results.insights.searches.isotope_saturation import analyse_isotope_saturation
from results.insights.searches.merge import merge_group_findings
from results.insights.searches.outliers import analyse_outliers
from results.insights.searches.particle_types import analyse_particle_types
from results.insights.searches.populations import analyse_populations
from results.insights.searches.ratio_split import analyse_ratio_split
from results.insights.searches.replicate_checks import analyse_replicates
from results.insights.searches.signature import analyse_signature
from results.insights.searches.sizes import (
    analyse_detection_limit,
    analyse_size_composition,
)
from results.insights.searches.stoichiometry import analyse_stoichiometry
from results.insights.searches.third_element import analyse_third_element
from results.insights.searches.time import analyse_time
from results.insights.suggestion import (
    CATEGORY_META,
    NODE_TYPE_META,
    Suggestion,
    is_warning,
    shows_in,
)

_itk_log = logging.getLogger("IsotopeTrack.results.insights")


@dataclass(frozen=True)
class InsightCategory:
    """One detector in the discovery engine.

    Attributes:
        key: Identifier, and the default ``category`` of its suggestions.
        label: Human-readable name.
        icon: Glyph shown on cards of this kind.
        run: Callable taking ``(ctx, progress)`` and returning suggestions.
        kind: ``"within"`` for detectors that look inside one material and are
            run once per replicate group; ``"across"`` for detectors that
            compare samples or groups and see the whole scope.
        node_types: Plot nodes the detector can propose. Ticking a node type
            in the panel runs every detector that can feed it.
    """

    key: str
    label: str
    icon: str
    run: object
    kind: str = "within"
    node_types: frozenset = frozenset()


_SEARCHES = (
    ("clusters", analyse_clusters, "across", {"figure_builder"}),
    ("interference", analyse_interference, "within", {"interference", "correlation_plot"}),
    ("isotope", analyse_isotope_ratios, "within", {"isotopic_ratio_plot"}),
    ("isotope_groups", analyse_isotope_groups, "across", {"isotopic_ratio_plot"}),
    ("third_element", analyse_third_element, "across", {"isotopic_ratio_plot"}),
    ("isotope_saturation", analyse_isotope_saturation, "across",
     {"isotopic_ratio_plot", "figure_builder"}),
    ("comparison", analyse_comparison, "across", {"concentration_comparison"}),
    ("signature", analyse_signature, "across",
     {"element_composition_plot", "pie_chart_plot"}),
    ("replicate", analyse_replicates, "across",
     {"concentration_comparison", "box_plot", "figure_builder"}),
    ("time", analyse_time, "across", {"figure_builder"}),
    ("series", _series.analyse_series, "across", {"figure_builder"}),
    ("stoichiometry", analyse_stoichiometry, "within",
     {"molar_ratio_plot", "correlation_plot"}),
    ("ratio_split", analyse_ratio_split, "within", {"figure_builder"}),
    ("two_kinds", analyse_populations, "across", {"figure_builder"}),
    ("cooccurrence", analyse_cooccurrence, "within", {"heatmap_plot"}),
    ("rare", analyse_rare, "within", {"heatmap_plot"}),
    ("quality", analyse_detection_limit, "within", {"histogram_plot"}),
    ("ternary", analyse_ternary, "within", {"triangle_plot"}),
    ("single_multi", analyse_single_multi, "within", {"single_multiple_element_plot"}),
    ("composition", analyse_composition, "within",
     {"element_bar_chart_plot", "pie_chart_plot"}),
    ("size", analyse_size_composition, "within", {"figure_builder"}),
    ("outlier", analyse_outliers, "within", {"heatmap_plot", "correlation_plot"}),
    ("correlation", analyse_correlation, "within", {"correlation_plot", "correlation_matrix"}),
    ("network", analyse_network, "within", {"network_diagram"}),
    ("distribution", analyse_distribution, "within", {"histogram_plot", "box_plot"}),
    ("types", analyse_particle_types, "across", {"figure_builder"}),
)
"""Detectors in run order, fastest and most specific first, so the panel fills
with interference, isotope and group findings before the slower passes finish."""

DETECTORS: dict[str, InsightCategory] = {
    key: InsightCategory(key, CATEGORY_META[key]["label"], CATEGORY_META[key]["icon"], fn,
                         kind, frozenset(types))
    for key, fn, kind, types in _SEARCHES
}


def category_keys() -> list[str]:
    """List the detectors in the order they run.

    Returns:
        Detector keys, suitable for indexing :data:`DETECTORS`.
    """
    return list(DETECTORS)


def node_type_keys() -> list[str]:
    """List the plot nodes Insights can propose, in panel order."""
    return list(NODE_TYPE_META)


def analysers_for(node_types) -> list[str]:
    """Return the detectors needed to fill the given node types.

    Args:
        node_types: Node type keys, or ``None`` for all of them.

    Returns:
        Detector keys, in run order.
    """
    if node_types is None:
        return category_keys()
    wanted = set(node_types)
    return [k for k, a in DETECTORS.items() if a.node_types & wanted]


_NODE_TYPE_CARD_LIMITS: dict[str, int] = {
    "correlation_plot": 4,
    "histogram_plot": 3,
    "heatmap_plot": 3,
    "concentration_comparison": 4,
    "figure_builder": 4,
    "interference": 6,
    "isotopic_ratio_plot": 3,
    "molar_ratio_plot": 3,
    "box_plot": 2,
    "element_composition_plot": 2,
    "pie_chart_plot": 2,
}
"""Node types allowed more than one card, because each says something new.

A second correlation plot is a different element pair, and a second histogram
is a different element or a different unit. Everything else repeats itself.
"""

_DEFAULT_CARD_LIMIT = 1

FOCUSED_CARD_LIMIT = 12
"""Cards allowed per node type when the panel shows a single node type."""

CLUSTER_SKIPPED = frozenset({"quality", "time", "types", "comparison", "signature"})
"""Detectors that are not run on the clusters of a Clustering node.

The data quality checks (detection limit, arrival in bursts) belong to the
samples and are searched there, from a sample node or All. Particle types
would cluster the clusters a second time. Comparing how much of an element,
or which elements, each cluster holds tests what the clustering was built
from, so it always finds a difference.
"""


def _same_place(one, other):
    """Whether the samples of one finding are among those of the other. No samples means all."""
    return (not one.samples or not other.samples or set(one.samples) <= set(other.samples)
            or set(other.samples) <= set(one.samples))


def best_findings(suggestions: list[Suggestion], per_type_limit: int | None = None
                  ) -> list[Suggestion]:
    """Rank suggestions and drop the ones that repeat each other.

    Two cards are treated as the same idea when they would build the same node
    over the same elements, samples and unit. A finding that says the same of
    another isotope of an element (47Ti after 48Ti) is dropped too, unless it
    is about isotopes or warns of a problem. Beyond that, each node type is
    capped so that one prolific analysis cannot crowd out the rest. Two things
    are shown on top of the caps: every warning about the data (see
    :func:`~results.insights.suggestion.is_warning`), and the best card of any kind of finding the caps
    left out altogether.

    Args:
        suggestions: Suggestions from one or more analysers.
        per_type_limit: Cap applied to every node type instead of the defaults,
            used when the panel focuses on a single node type.

    Returns:
        The surviving suggestions, most confident first.
    """
    seen: set[tuple] = set()
    unique: list[Suggestion] = []
    of_elements: dict[tuple, list[Suggestion]] = {}
    for s in sorted(suggestions, key=lambda x: -x.confidence):
        signature = (s.node_type, tuple(sorted(s.elements)), tuple(s.samples),
                     s.config.get("data_type_display", ""), s.category,
                     "" if s.elements else s.title)
        loose = (s.node_type, tuple(sorted(s.elements)), tuple(s.samples),
                 s.config.get("data_type_display", ""))
        if signature in seen or (s.elements and loose in seen and not is_warning(s)):
            continue
        symbols = tuple(sorted(symbol_of(e) for e in s.elements))
        others = of_elements.setdefault(
            (s.node_type, s.category, s.explain_key, s.config.get("data_type_display", ""), symbols), [])
        if (symbols and len(set(symbols)) == len(symbols) and not is_warning(s)
                and any(_same_place(s, other) for other in others)):
            continue
        others.append(s)
        seen.add(signature)
        seen.add(loose)
        unique.append(s)

    kept: set[int] = set()
    counts: dict[str, int] = {}
    for s in unique:
        limit = (per_type_limit if per_type_limit is not None
                 else _NODE_TYPE_CARD_LIMITS.get(s.node_type, _DEFAULT_CARD_LIMIT))
        if is_warning(s):
            kept.add(id(s))
        elif counts.get(s.node_type, 0) < limit:
            kept.add(id(s))
            counts[s.node_type] = counts.get(s.node_type, 0) + 1
    shown = {s.category for s in unique if id(s) in kept}
    for s in unique:
        if s.category not in shown:
            shown.add(s.category)
            kept.add(id(s))
    return [s for s in unique if id(s) in kept]


MIN_WITHIN_GROUP_PARTICLES = 20
"""Particles a replicate group needs before within-group detectors search it."""


def _within_units(ctx: AnalysisContext) -> list[tuple[AnalysisContext, ReplicateGroup | None]]:
    """Split the scope into the per-group contexts within-group detectors search.

    Searching each group on its own keeps a pattern that exists in one
    material from being diluted by the others, and keeps a difference between
    materials from masquerading as a pattern inside one. With a single group
    the whole context is searched as it is.

    The split is cached on the context, so every detector reuses it.

    Args:
        ctx: Context over the whole scope.

    Returns:
        ``(context, group)`` pairs; *group* is ``None`` when the scope has no
        grouping at all.
    """
    cache_key = ("within_units", ctx.focus)
    cached = ctx.cache.get(cache_key)
    if cached is not None:
        return cached
    groups = list(ctx.scope.groups)
    if len(groups) <= 1:
        units = [(ctx, groups[0] if groups else None)]
    else:
        units = []
        for group in groups:
            mask = ctx.group_mask(group)
            if int(mask.sum()) >= MIN_WITHIN_GROUP_PARTICLES:
                units.append((ctx.subset(mask, group.name), group))
    ctx.cache[cache_key] = units
    return units


def run_detector(ctx: AnalysisContext, analyser: InsightCategory, progress=None,
                 should_stop=None) -> list[Suggestion]:
    """Run one detector the way its kind requires.

    Within-group detectors run once per replicate group and their findings are
    merged, so a card records every sample where it held. Across-group
    detectors run once over the whole scope.

    Args:
        ctx: Context over the whole scope.
        analyser: The detector to run.
        progress: Optional callable receiving status strings.
        should_stop: Optional callable returning ``True`` to abandon the run.

    Every finding is then checked against each replicate and for chance
    coincidence (:func:`results.insights.robustness.attach`), which can lower
    its ranking score.

    Detectors in :data:`CLUSTER_SKIPPED` find nothing in the clusters of a
    Clustering node.

    Returns:
        The detector's suggestions, each carrying its samples.
    """
    if ctx.scope.clusters and analyser.key in CLUSTER_SKIPPED:
        return []
    found = _run_detector(ctx, analyser, progress, should_stop)
    return _readable(ctx, found if ctx.scope.clusters else said_again(ctx, found))


def _readable(ctx, found):
    """Write short names of the samples in the texts of findings, see :mod:`core.sample_names`."""
    names = ctx.scope.short
    for s in found:
        s.title, s.reasoning = shortened(s.title, names), shortened(s.reasoning, names)
        s.details = [(shortened(str(label), names), shortened(value, names) if isinstance(value, str) else value)
                     for label, value in s.details]
    return found


def _run_detector(ctx, analyser, progress, should_stop):
    """See :func:`run_detector`."""
    if analyser.kind != "within":
        return _robustness.attach(ctx, _about_focus(ctx, list(analyser.run(ctx, progress))))
    units = _within_units(ctx)
    items = []
    for sub, group in units:
        if should_stop is not None and should_stop():
            return []
        for s in analyser.run(sub, progress):
            items.append((s, group))
        if sub is not ctx:
            sub.forget()
    if all(group is None for _s, group in items):
        return _robustness.attach(ctx, _about_focus(ctx, [s for s, _g in items]))
    merged = merge_group_findings(items, ctx.sample_names, len(units))
    return _robustness.attach(ctx, _about_focus(ctx, merged))


def _about_focus(ctx: AnalysisContext, found: list[Suggestion]) -> list[Suggestion]:
    """Keep only findings naming the focused element; everything without a focus."""
    if not ctx.focus:
        return found
    return [s for s in found if s.elements and ctx.involves(*s.elements)]


def findings_by_search(ctx: AnalysisContext, categories=None, node_types=None, progress=None,
                       should_stop=None):
    """Run the searches one after the other.

    A search that fails is logged and finds nothing; the others go on.

    Args:
        ctx: The shared analysis context.
        categories: Detector keys to run. All of them when omitted.
        node_types: Only run the detectors that can feed these plot nodes, and
            only keep what is shown under them. Every node type when omitted.
        progress: Optional callable receiving status strings.
        should_stop: Optional callable returning ``True`` to end the run.

    Yields:
        ``(key, findings)`` for each detector that ran. Nothing more once
        *should_stop* says so.
    """
    allowed = set(analysers_for(node_types))
    for key in categories or category_keys():
        if should_stop is not None and should_stop():
            return
        detector = DETECTORS.get(key)
        if detector is None:
            _itk_log.debug(f"[Insights] unknown category: {key}")
            continue
        if key not in allowed:
            continue
        try:
            found = run_detector(ctx, detector, progress, should_stop)
        except Exception:
            _itk_log.exception(f"[Insights] {key} analysis failed")
            found = []
        if should_stop is not None and should_stop():
            return
        if node_types is not None:
            found = [s for s in found if any(shows_in(s, k) for k in node_types)]
        ctx.forget()
        yield key, found


def analyse(ctx: AnalysisContext, categories=None, progress=None,
            should_stop=None, node_types=None, dedupe: bool = True,
            per_type_limit: int | None = None) -> list[Suggestion]:
    """Run detectors over *ctx* and collect their suggestions.

    Args:
        ctx: The shared analysis context.
        categories: Detector keys to run. All of them when omitted.
        progress: Optional callable receiving status strings.
        should_stop: Optional callable returning ``True`` to abandon the run
            between detectors.
        node_types: Only keep suggestions for these plot nodes, and only run
            the detectors able to produce them. Every node type when omitted.
        dedupe: Rank and de-duplicate the result. The panel turns this off and
            de-duplicates itself, because its limits depend on the view.
        per_type_limit: Passed to :func:`best_findings`.

    Returns:
        The suggestions, most confident first when deduplicated. Empty if the
        context is too small to analyse or the run was stopped.
    """
    if ctx.n < 5 or not ctx.matrix:
        return []

    found = [s for _key, some in findings_by_search(ctx, categories, node_types, progress, should_stop)
             for s in some]
    if should_stop is not None and should_stop():
        return []
    return best_findings(found, per_type_limit) if dedupe else found
