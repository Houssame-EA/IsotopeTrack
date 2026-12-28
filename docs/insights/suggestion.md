# `suggestion.py`

A finding of the Insights, and the kinds of findings and plots there are.

---

## Constants

| Name | Value |
|------|-------|
| `WARNING_CATEGORIES` | `frozenset({'quality', 'time'})` |
| `WARNING_KEYS` | `frozenset({'replicate_flag', 'isotope_saturation'})` |

## Classes

### `Suggestion`

One proposed plot node, rendered as a card in the panel.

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

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `shows_in` | `(s, key: str) → bool` | Whether a card belongs under the list entry *key*. |
| `is_warning` | `(s) → bool` | Whether a card warns about the data, and so is never cut by a card limit. |
