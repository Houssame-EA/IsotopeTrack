# `network/data.py`

What the Network shows, worked out from the particles.

---

## Constants

| Name | Value |
|------|-------|
| `AMOUNTS` | `('Sum', 'Mean')` |
| `GROWTH_LIMITS` | `(1.5, 5.0)` |
| `DEFAULT_CONFIG` | `{'data_type_display': 'Counts', 'r_threshold': 0.3, 'min_…` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `networks` | `(input_data, config)` | The isotopes of each sample and which of them go together. |
| `network` | `(name, particles, elements, config)` | The isotopes of one sample and which of them go together. |
| `links` | `(particles, elements, field, threshold, needed)` | The pairs of isotopes that go together. |
| `amounts` | `(particles, elements, field, kind='Sum')` | How much there is of each isotope. |
| `amount_kind` | `(config)` | What the size of a node stands for, one of :data:`AMOUNTS`. |
| `growth_limit` | `(config)` | How much larger than the smallest node a node can get. |
| `smallest_amount` | `(network)` | The smallest amount above 0 among the isotopes of a sample, or None. |
| `radii` | `(network, config)` | How large the nodes are. |
