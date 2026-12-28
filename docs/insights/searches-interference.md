# `searches/interference.py`

Signals that are not the element but an oxide, a hydroxide, a doubly charged ion or a neighbour of another one.

---

## Constants

| Name | Value |
|------|-------|
| `INTERFERENCE_MIN_OVERLAP` | `10` |
| `INTERFERENCE_MIN_SHARE` | `0.7` |
| `INTERFERENCE_MIN_SHARE_PARTIAL` | `0.2` |
| `INTERFERENCE_MAX_RATIO` | `0.2` |
| `INTERFERENCE_MAX_SPREAD` | `0.3` |
| `INTERFERENCE_MAX_RATIO_NEIGHBOUR` | `0.02` |
| `INTERFERENCE_MAX_SLOPE_NEIGHBOUR` | `2.0` |
| `INTERFERENCE_CLEAR_FACTOR` | `3.0` |
| `INTERFERENCE_MIN_CLEAR` | `15` |
| `INTERFERENCE_MAX_SLOPE` | `1.6` |
| `INTERFERENCE_EXCESS_FACTOR` | `2.0` |
| `INTERFERENCE_SIBLING_REAL` | `0.3` |
| `INTERFERENCE_MIN_PLAUSIBLE` | `0.3` |
| `_SUPERSCRIPT_PLUS` | `'⁺'` |
| `_SUPERSCRIPT_TWO_PLUS` | `'²⁺'` |
| `_RATE_KINDS` | `('oxide', 'hydroxide', 'doubly charged ion')` |
| `INTERFERENCE_KIND_RANK` | `{'oxide': 0, 'doubly charged ion': 0, 'hydroxide': 1, 'hy…` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_interference_targets` | `(mass: int, symbol: str) → list[tuple[int, str, str, bool]]` | List the masses an ion of *symbol* at *mass* can appear on. |
| `isotope_abundances` | `() → dict[str, dict[int, float]]` | Natural isotope abundances of every element, ``{symbol: {mass number: fraction}}``. |
| `_run_masses` | `(ctx) → dict[int, np.ndarray]` | Signal per particle at masses that were not selected but read from the run. |
| `_signal_by_mass` | `(ctx, run: dict) → dict[int, tuple[np.ndarray, np.ndarray]]` | Every mass on hand as ``{mass: (values, known)}``. |
| `_plausibility` | `(symbol: str, mass: int, values, detected, masses) → float` | How well an element's main isotope backs it as the parent at *mass*. |
| `_pair_stats` | `(ctx, values, detected, child: str, neighbour: bool, slope_values=None` | Measure how much *child* behaves like an interference from a parent signal. |
| `_interference_stats` | `(ctx, parent: str, child: str, neighbour: bool=False) → dict \| None` | Measure how much *child* behaves like an interference from a selected *parent*. |
| `interference_flags` | `(ctx) → list[dict]` | Decide, for every suspect mass, whether it is an interference and from what. |
| `_excess_over_oxide` | `(ctx, parents, f: dict, symbol: str, rate: float) → None` | Mark a suspect as holding a real element when even an oxide could not explain it. |
| `_sibling_check` | `(ctx, masses, parents, f: dict) → None` | Look for the suspect element on one of its isotopes the parent cannot reach. |
| `interference_pair` | `(ctx, a: str, b: str) → bool` | Return whether one of two masses behaves like an interference from the other. |
