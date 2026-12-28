# `search.py`

All searches: which there are, in which order they run, and which findings are shown.

---

## Constants

| Name | Value |
|------|-------|
| `_SEARCHES` | `(('clusters', analyse_clusters, 'across', {'figure_builde…` |
| `_DEFAULT_CARD_LIMIT` | `1` |
| `FOCUSED_CARD_LIMIT` | `12` |
| `CLUSTER_SKIPPED` | `frozenset({'quality', 'time', 'types', 'comparison', 'sig…` |
| `MIN_WITHIN_GROUP_PARTICLES` | `20` |

## Classes

### `InsightCategory`

One detector in the discovery engine.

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

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `category_keys` | `() → list[str]` | List the detectors in the order they run. |
| `node_type_keys` | `() → list[str]` | List the plot nodes Insights can propose, in panel order. |
| `analysers_for` | `(node_types) → list[str]` | Return the detectors needed to fill the given node types. |
| `_same_place` | `(one, other)` | Whether the samples of one finding are among those of the other. No samples means all. |
| `best_findings` | `(suggestions: list[Suggestion], per_type_limit: int \| None=None) → lis` | Rank suggestions and drop the ones that repeat each other. |
| `_within_units` | `(ctx: AnalysisContext) → list[tuple[AnalysisContext, ReplicateGroup \| ` | Split the scope into the per-group contexts within-group detectors search. |
| `run_detector` | `(ctx: AnalysisContext, analyser: InsightCategory, progress=None, shoul` | Run one detector the way its kind requires. |
| `_readable` | `(ctx, found)` | Write short names of the samples in the texts of findings, see :mod:`core.sample_names`. |
| `_run_detector` | `(ctx, analyser, progress, should_stop)` | See :func:`run_detector`. |
| `_about_focus` | `(ctx: AnalysisContext, found: list[Suggestion]) → list[Suggestion]` | Keep only findings naming the focused element; everything without a focus. |
| `findings_by_search` | `(ctx: AnalysisContext, categories=None, node_types=None, progress=None` | Run the searches one after the other. |
| `analyse` | `(ctx: AnalysisContext, categories=None, progress=None, should_stop=Non` | Run detectors over *ctx* and collect their suggestions. |
