# `panel/evidence_strip.py`

The line of a card with the effect, the evidence, the replicates and the coincidence.

---

## Constants

| Name | Value |
|------|-------|
| `STRIP_COLUMNS` | `{1: 1, 2: 2, 3: 3, 4: 2}` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `evidence_cells` | `(evidence) → list[tuple[str, str, bool \| None]]` | The evidence strip's cells: ``(heading, value, passed)``. |
| `evidence_strip` | `(evidence) → QFrame \| None` | The strip under a card's text: effect, evidence, replicates and coincidence. |
