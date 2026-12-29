"""A finding of the Insights, and the kinds of findings and plots there are."""

from __future__ import annotations

from dataclasses import dataclass, field

CATEGORY_META: dict[str, dict] = {
    "correlation":  {"icon": "⬡", "label": "Correlation"},
    "isotope":      {"icon": "⚛", "label": "Isotope Ratio"},
    "distribution": {"icon": "▦", "label": "Distribution"},
    "composition":  {"icon": "◔", "label": "Composition"},
    "comparison":   {"icon": "⇄", "label": "Comparison"},
    "signature":    {"icon": "⌘", "label": "Signature"},
    "outlier":      {"icon": "↑", "label": "Outlier"},
    "interference": {"icon": "⚡", "label": "Interference"},
    "stoichiometry": {"icon": "⚖", "label": "Stoichiometry"},
    "cooccurrence": {"icon": "⊕", "label": "Co-occurrence"},
    "ratio_split":  {"icon": "⇅", "label": "Ratio split"},
    "two_kinds":    {"icon": "◑", "label": "Two kinds of particles"},
    "rare":         {"icon": "✧", "label": "Rare find"},
    "quality":      {"icon": "⚠", "label": "Data quality"},
    "time":         {"icon": "⏱", "label": "Time"},
    "replicate":    {"icon": "≡", "label": "Replicates"},
    "network":      {"icon": "⋈", "label": "Network"},
    "ternary":      {"icon": "△", "label": "Ternary"},
    "single_multi": {"icon": "◐", "label": "Single vs multiple"},
    "size":         {"icon": "⤢", "label": "Size trend"},
    "isotope_groups": {"icon": "⚛", "label": "Isotope ratio between groups"},
    "third_element": {"icon": "⚛", "label": "Lead isotopes and other elements"},
    "isotope_saturation": {"icon": "⚛", "label": "Isotope ratio saturation"},
    "types":        {"icon": "◈", "label": "Particle types"},
    "series":       {"icon": "▤", "label": "Series"},
    "clusters":     {"icon": "◎", "label": "How the clusters were made"},
}

NODE_TYPE_META: dict[str, str] = {
    "correlation_plot": "Correlation",
    "correlation_matrix": "Correlation matrix",
    "network_diagram": "Network",
    "isotopic_ratio_plot": "Isotopic ratio",
    "molar_ratio_plot": "Molar ratio",
    "histogram_plot": "Histogram",
    "box_plot": "Box plot",
    "concentration_comparison": "Concentration",
    "heatmap_plot": "Heatmap",
    "element_bar_chart_plot": "Element bar chart",
    "pie_chart_plot": "Pie chart",
    "element_composition_plot": "Element composition",
    "triangle_plot": "Ternary",
    "single_multiple_element_plot": "Single vs multiple",
    "figure_builder": "Figure Builder",
    "interference": "Interference",
}
"""Plot nodes Insights can propose, in the order the panel lists them.

``interference`` is not a node: it gathers the interference findings, whose
cards add a correlation plot; see :data:`FILTER_CATEGORIES`.

The Clustering node is not proposed. Particle types are found inside Insights
with strict checks (see :func:`~results.insights.searches.particle_types.find_particle_types`)
and shown in a Figure Builder figure; exploring them further is the
Clustering node's job.
"""

FILTER_CATEGORIES: dict[str, frozenset] = {
    "interference": frozenset({"interference"}),
}
"""List entries that gather cards by kind of finding as well as by plot node."""


def shows_in(s, key: str) -> bool:
    """Whether a card belongs under the list entry *key*.

    Args:
        s: The card's :class:`Suggestion`.
        key: A key of :data:`NODE_TYPE_META`.
    """
    return s.node_type == key or s.category in FILTER_CATEGORIES.get(key, ())


@dataclass
class Suggestion:
    """One proposed plot node, rendered as a card in the panel.

    Attributes:
        title: Short headline shown on the card, e.g. ``"56Fe vs 55Mn"``.
        reasoning: Sentence explaining why this was surfaced, including the
            statistics behind it.
        category: Key into :data:`CATEGORY_META`, controlling the card's icon and
            label.
        confidence: Ranking weight in ``0.0`` to ``1.0``. This is a heuristic
            priority score used for sorting and deduplication, not a
            statistical confidence level.
        node_type: Key into ``results.canvas.kinds.NODE_KINDS``, naming
            the node to create when the card's Add button is pressed.
        config: Pre-set configuration merged into the new node, such as the
            elements to plot on each axis.
        elements: The elements this insight is actually about. Adding the card
            builds a sample selector narrowed to these, so the new branch
            carries only the relevant data. Left empty for insights that need
            the full element set to mean anything, such as the composition
            breakdown or the full correlation matrix.
        samples: The samples where the finding holds. Adding the card builds a
            selector over these samples only. Empty means every sample in scope.
        sample_groups: Sample to replicate group label for *samples*. A label
            makes the new selector pool that sample with the rest of its group;
            an empty label keeps it separate, as replicate checks need.
        explain_key: Which explanation in :mod:`results.insights.explain`
            describes this finding; the category when empty.
        details: ``(label, value)`` pairs with the numbers behind the finding,
            shown in the card's details section.
        facts: Numbers behind the finding in machine-readable form, for the
            explained figure, such as ``{"ratio_cut": ("208Pb", 45.0, 900.0)}``
            for the signal window an isotope ratio was measured in.
        evidence: How well the finding holds up, measured after the detector
            ran (see :mod:`results.insights.robustness`): its effect, evidence,
            per-replicate checks and chance coincidence. ``None`` for kinds of
            finding that are not measured.
    """

    title: str
    reasoning: str
    category: str
    confidence: float
    node_type: str
    config: dict = field(default_factory=dict)
    elements: tuple[str, ...] = ()
    samples: tuple[str, ...] = ()
    sample_groups: dict = field(default_factory=dict)
    explain_key: str = ""
    details: list = field(default_factory=list)
    facts: dict = field(default_factory=dict)
    evidence: object = None


WARNING_CATEGORIES = frozenset({"quality", "time"})
"""Findings about whether the data can be trusted."""

WARNING_KEYS = frozenset({"replicate_flag", "isotope_saturation"})
"""Explain keys of other findings that question the data."""


def is_warning(s) -> bool:
    """Whether a card warns about the data, and so is never cut by a card limit."""
    return s.category in WARNING_CATEGORIES or s.explain_key in WARNING_KEYS
