# `figures/correlation.py`

The figures about elements that go together: a pair, an interference, all pairs, the network.

---

## Constants

| Name | Value |
|------|-------|
| `POPULATION_COLORS` | `('#2563eb', '#7c3aed')` |
| `LINKED` | `0.5` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `interference_story` | `(s, ctx)` |  |
| `_populations` | `(ratio: str, both: str, a: str, b: str, peaks: dict) → dict` | Grouping rules splitting particles at the valley between two ratio peaks. |
| `_population_fits` | `(ctx: FigureContext, xa: str, xb: str, ratio: str, both: str, peaks: d` | Measured sentence giving each population's own slope and rank correlation. |
| `correlation_story` | `(s, ctx)` |  |
| `_two_populations` | `(ctx, a, b, xa, xb, name, both, ratio, peaks, rho_p, fits, peaks_text,` | The correlation story when the ratio falls into two populations. |
| `network_story` | `(s, ctx)` |  |
| `_matrix_elements` | `(s) → list[str]` | The elements of a correlation-matrix finding, from the finding itself or its details. |
| `_pair_correlations` | `(ctx: FigureContext, els, quantity: str) → list[tuple[str, str, float,` | Rank correlation of every pair of *els* among the particles carrying both. |
| `matrix_story` | `(s, ctx)` |  |
