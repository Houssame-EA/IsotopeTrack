# `known_samples.py`

What is known to be in a sample, and which particles it stands for.

---

## Constants

| Name | Value |
|------|-------|
| `EXTERNAL_METRICS` | `{'ARI': {'display': 'Adjusted Rand Index', 'func': lambda…` |
| `DEFAULT_EXTERNAL_METRICS` | `['ARI', 'AMI', 'V-measure']` |
| `PRIMARY_EXTERNAL_METRIC` | `'ARI'` |
| `OTHER_LABEL_NAME` | `'other'` |
| `DEFAULT_COMPOSITION_TOL` | `10.0` |
| `_TOL_RE` | `re.compile('\\s*[~±]\\s*([0-9]*\\.?[0-9]+)\\s*%?\\s*$')` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `v_measure` | `(truth, pred)` | V-measure (harmonic mean of homogeneity and completeness). |
| `homogeneity` | `(truth, pred)` | Homogeneity score: each cluster contains a single truth class. |
| `completeness` | `(truth, pred)` | Completeness score: each truth class falls into a single cluster. |
| `parse_components` | `(text)` | Parse a component string into ``[(name, [elements], spec), ...]``. |
| `_element_symbol` | `(label)` | Bare element symbol from a column or component token. |
| `resolve_components` | `(components, elements)` | Match parsed components to data columns and report what was dropped. |
| `build_ground_truth` | `(raw_matrix, elements, components, other_flags=None, presence_threshol` | Assign each particle to a named component or to ``"other"``. |
