"""One finding instead of several, when groups of replicates show the same."""

from __future__ import annotations

from results.insights.searches.common import config_key
from results.insights.suggestion import Suggestion


def merge_group_findings(items, scope_order, n_groups: int) -> list:
    """Merge the same finding reported by several replicate groups into one card.

    Two findings are the same when they would build the same node, for the same
    elements and settings. The merged card keeps the strongest version's
    wording, covers every sample where the finding held, and says where it was
    seen when more than one group was searched.

    Args:
        items: ``(suggestion, group)`` pairs from a within-group detector.
        scope_order: Sample names in scope order, used to order the merged
            sample list.
        n_groups: How many groups were searched.

    Returns:
        The merged suggestions.
    """
    buckets: dict[tuple, list] = {}
    order: list[tuple] = []
    for s, group in items:
        key = (s.node_type, s.category, tuple(sorted(s.elements)), config_key(s.config))
        if key not in buckets:
            buckets[key] = []
            order.append(key)
        buckets[key].append((s, group))

    rank = {name: i for i, name in enumerate(scope_order)}
    merged = []
    for key in order:
        entries = buckets[key]
        best, _ = max(entries, key=lambda e: e[0].confidence)
        groups = []
        for _s, g in entries:
            if g is not None and g not in groups:
                groups.append(g)
        samples: list[str] = []
        sample_groups: dict[str, str] = {}
        for g in groups:
            for member in g.members:
                if member not in sample_groups:
                    samples.append(member)
                    sample_groups[member] = g.name if g.is_replicated else ""
        samples.sort(key=lambda m: rank.get(m, len(rank)))
        reasoning = best.reasoning
        if n_groups > 1 and groups:
            if len(groups) == n_groups:
                reasoning += " Seen in every group."
            elif len(groups) == 1:
                reasoning += f" Only in {groups[0].name}."
            else:
                reasoning += f" Seen in {', '.join(g.name for g in groups)}."
        merged.append(Suggestion(
            title=best.title,
            reasoning=reasoning,
            category=best.category,
            confidence=best.confidence,
            node_type=best.node_type,
            config=best.config,
            elements=best.elements,
            samples=tuple(samples) if groups else best.samples,
            sample_groups=sample_groups if groups else dict(best.sample_groups),
            explain_key=best.explain_key,
            details=list(best.details) + ([("Seen in", ", ".join(g.name for g in groups))]
                                          if n_groups > 1 and groups else []),
            facts=dict(best.facts),
        ))
    return merged
