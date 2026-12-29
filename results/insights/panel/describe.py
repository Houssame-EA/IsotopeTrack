"""The words of the panel: headings, isotopes with a raised mass, and which samples a finding is about."""

from __future__ import annotations

import re

from results.cluster.output import UNCLASSIFIED
from results.insights.canvas_nodes import CLUSTER_SEP, MAX_SELECTOR_NODES
from results.insights.isotope_names import mass_symbol
from results.insights.scope import AnalysisScope
from results.insights.suggestion import Suggestion
from results.particle_reader import isotope_labels

SECTIONS: tuple[tuple[str, frozenset], ...] = (
    ("Data quality", frozenset({"quality", "time", "enough"})),
    ("Clusters", frozenset({"clusters"})),
    ("Whole samples", frozenset({"alike", "two_samples", "number_mass"})),
    ("Interferences", frozenset({"interference"})),
    ("Isotope ratios", frozenset({"isotope", "isotope_saturation", "third_element"})),
    ("Differences between groups", frozenset({"comparison", "signature"})),
    ("Series of samples", frozenset({"series"})),
    ("Runs", frozenset({"replicate"})),
    ("Fixed ratios and co-occurrence", frozenset({"stoichiometry", "ratio_split",
                                                  "cooccurrence", "two_kinds"})),
    ("Correlations", frozenset({"correlation"})),
    ("Composition", frozenset({"composition"})),
    ("Particle types", frozenset({"types"})),
    ("Amounts and rare particles", frozenset({"distribution", "outlier", "rare"})),
)
"""Card sections in the order the panel lists them.

Findings that affect whether the data can be trusted come first, then what
the data says about isotopes, groups and composition.
"""

_ISOTOPE_IN_TEXT = re.compile(r"(?<![\w.])(\d{1,3})([A-Z][a-z]?)(?![a-z])")


def isotope_markup(text: str) -> str:
    """Write isotope labels in text with a superscript mass number.

    ``"206Pb/207Pb"`` becomes ``"<sup>206</sup>Pb/<sup>207</sup>Pb"``; the rest
    of the text is escaped so it displays as written.

    Args:
        text: Plain text from a finding.

    Returns:
        Rich text for a ``QLabel``.
    """
    import html
    escaped = html.escape(text, quote=False)
    return _ISOTOPE_IN_TEXT.sub(r"<sup>\1</sup>\2", escaped)


def section_of(category: str) -> str:
    """Return the section heading a finding of *category* is listed under."""
    for title, categories in SECTIONS:
        if category in categories:
            return title
    return SECTIONS[-1][0]


def strength_label(confidence: float) -> tuple[str, int]:
    """Word and number of filled dots describing how strong a finding is."""
    if confidence >= 0.75:
        return "Strong", 3
    if confidence >= 0.45:
        return "Moderate", 2
    return "Weak", 1


OWN_SELECTOR_CATEGORIES = frozenset({"replicate", "time"})
"""Findings that need each replicate on its own, so their plots get their own selector.

A selector node pools each sum group into one sample; a replicate check or a
particle rate per run has to see the replicates apart.
"""


def node_units(scope: AnalysisScope) -> list[tuple[str, tuple[str, ...]]]:
    """The samples a node sends on, grouped the way it pools them: one unit per group."""
    return [(g.name, tuple(g.members)) for g in scope.groups]


def selection_units(s: Suggestion, scope: AnalysisScope | None) -> list[tuple[str, tuple[str, ...]]]:
    """Group a suggestion's samples the way its selector will treat them.

    Args:
        s: The suggestion.
        scope: The scope it was found in, used when the suggestion names no
            samples of its own.

    Returns:
        ``(label, members)`` pairs. A label shared by several members is a
        replicate group the selector pools; a lone member keeps its own name.
    """
    if s.samples:
        samples = list(s.samples)
        groups = dict(s.sample_groups)
    elif scope is not None:
        samples = list(scope.sample_names)
        groups = {}
        for g in scope.groups:
            for m in g.members:
                groups[m] = g.name if g.is_replicated else ""
    else:
        return []
    units: dict[str, list[str]] = {}
    for m in samples:
        label = groups.get(m) or m
        units.setdefault(label, []).append(m)
    return [(label, tuple(members)) for label, members in units.items()]


def describe_samples(s: Suggestion, scope: AnalysisScope | None) -> str:
    """Describe the samples a card covers in a few words.

    Args:
        s: The suggestion.
        scope: The scope it was found in.

    Returns:
        Text such as ``"liver (3 replicates), kidney"``.
    """
    units = selection_units(s, scope)
    if not units:
        return ""
    if scope is not None and len(units) > 4 and (
            {m for _label, members in units for m in members} >= set(scope.sample_names)):
        return f"All {len(scope.sample_names)} samples"
    parts, names = [], scope.short if scope is not None else {}
    for label, members in units[:4]:
        if len(members) > 1:
            parts.append(f"{names.get(label, label)} ({len(members)} replicates)")
        else:
            parts.append(names.get(members[0], members[0]))
    text = ", ".join(parts)
    if len(units) > 4:
        text += f" and {len(units) - 4} more"
    return text


def describe_scope(scope: AnalysisScope) -> tuple[str, str]:
    """Two plain sentences describing what Insights searches.

    Args:
        scope: The resolved scope.

    Returns:
        ``(samples_sentence, replicates_sentence)``.
    """
    n = len(scope.sample_names)
    elements = (f"{len(scope.labels)} element{'s' if len(scope.labels) != 1 else ''}"
                if scope.labels else "every element")
    first = (f"{n} sample{'s' if n != 1 else ''} and {scope.total_particles:,} particles, "
             f"{elements}")
    if scope.clusters:
        groups = [g.name for g in scope.groups if g.name.split(CLUSTER_SEP)[0] != UNCLASSIFIED]
        clusters = {g.split(CLUSTER_SEP)[0] for g in groups}
        first = (f"{len(clusters)} cluster{'s' if len(clusters) != 1 else ''} and "
                 f"{scope.total_particles:,} particles from the Clustering node "
                 f"{scope.node_number}")
        if len(groups) > len(clusters):
            first += f", split by sample into {len(groups)} groups."
        else:
            first += "; each cluster's real samples are its replicates."
        return first, ("Composition differences between clusters are not tested, since the "
                       "clustering was built from them, and nothing is clustered again. Data "
                       "quality is checked on the samples (Node: a sample node or All).")
    if scope.origin == "node":
        first += f", from node {scope.node_number}."
    elif scope.origin == "canvas":
        first += (f", checked in your {scope.selectors} selector "
                  f"node{'s' if scope.selectors != 1 else ''}.")
    elif scope.selectors > MAX_SELECTOR_NODES:
        first += (f"; all loaded samples, because there are more than {MAX_SELECTOR_NODES} "
                  "selector nodes.")
    else:
        first += "; all loaded samples."
    names = scope.short
    if scope.blanks:
        first += (f" Not searched, blank{'s' if len(scope.blanks) != 1 else ''} by name: "
                  f"{', '.join(names[blank] for blank in scope.blanks[:4])}"
                  f"{' and more' if len(scope.blanks) > 4 else ''}.")
    count = len(scope.groups)
    groups = f"{count} group{'s' if count != 1 else ''}"
    replicated = [g for g in scope.groups if g.is_replicated]
    if not replicated:
        return first, f"{groups}, no replicates found."
    shown = ", ".join(f"{names.get(g.name, g.name)} ({len(g.members)})" for g in replicated[:4])
    if len(replicated) > 4:
        shown += f" and {len(replicated) - 4} more"
    sources = {g.source for g in replicated}
    origin = ("your selector groups" if sources == {"user"}
              else "sample names" if sources == {"auto"}
              else "your groups and sample names")
    return first, f"{groups}. Replicates: {shown}, from {origin}."


def element_symbols(particles) -> list[str]:
    """Element symbols detected in *particles*, lightest first.

    Args:
        particles: Particle dicts or a table.

    Returns:
        Each symbol once, ordered by the mass of its lightest isotope.
    """
    lightest: dict[str, int] = {}
    for label in isotope_labels(particles):
        mass, symbol = mass_symbol(label)
        if not symbol:
            continue
        lightest[symbol] = min(lightest.get(symbol, 10 ** 6), mass or 10 ** 6)
    return sorted(lightest, key=lambda sym: (lightest[sym], sym))


def card_key(s: Suggestion) -> tuple:
    """Identity of a finding's card, so a card can be kept across refreshes."""
    return (s.node_type, s.category, s.title, tuple(s.samples), tuple(s.elements))
