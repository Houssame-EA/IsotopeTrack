# `panel/describe.py`

The words of the panel: headings, isotopes with a raised mass, and which samples a finding is about.

---

## Constants

| Name | Value |
|------|-------|
| `_ISOTOPE_IN_TEXT` | `re.compile('(?<![\\w.])(\\d{1,3})([A-Z][a-z]?)(?![a-z])')` |
| `OWN_SELECTOR_CATEGORIES` | `frozenset({'replicate', 'time'})` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `isotope_markup` | `(text: str) → str` | Write isotope labels in text with a superscript mass number. |
| `section_of` | `(category: str) → str` | Return the section heading a finding of *category* is listed under. |
| `strength_label` | `(confidence: float) → tuple[str, int]` | Word and number of filled dots describing how strong a finding is. |
| `node_units` | `(scope: AnalysisScope) → list[tuple[str, tuple[str, ...]]]` | The samples a node sends on, grouped the way it pools them: one unit per group. |
| `selection_units` | `(s: Suggestion, scope: AnalysisScope \| None) → list[tuple[str, tuple[s` | Group a suggestion's samples the way its selector will treat them. |
| `describe_samples` | `(s: Suggestion, scope: AnalysisScope \| None) → str` | Describe the samples a card covers in a few words. |
| `describe_scope` | `(scope: AnalysisScope) → tuple[str, str]` | Two plain sentences describing what Insights searches. |
| `element_symbols` | `(particles) → list[str]` | Element symbols detected in *particles*, lightest first. |
| `card_key` | `(s: Suggestion) → tuple` | Identity of a finding's card, so a card can be kept across refreshes. |
