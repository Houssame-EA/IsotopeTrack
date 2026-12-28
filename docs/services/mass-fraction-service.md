# `mass_fraction_service.py`

This file contains code that help the Mass Fraction Calculator to share its
data with other parts of the code.

---

## Classes

### `MassFractionService`

Is the manager and provider for Mass Fractions data.

The values of a sample are used before those of all samples. The formulas
are only kept to show the user which compound the values are from.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, periodic_table_info: PeriodicTableInfo)` |  |
| `set_element_infos` | `(self, mass_fractions: dict, densities: dict, molecular_weights: dict,` | Updates the information of all samples. |
| `set_sample_infos` | `(self, mass_fractions: dict, densities: dict, molecular_weights: dict,` | Updates sample level information for selected samples |
| `get_formula` | `(self, element, sample_name=None)` | The compound that the values of an element are from. |
| `get_mass_fraction` | `(self, element, sample_name=None)` | Get mass fraction for element in compound. |
| `get_molecular_weight` | `(self, element: str, sample_name: str \| None=None) → float \| None` | Get molecular weight for element compound. |
| `get_element_density` | `(self, element: str, sample_name: str \| None=None) → float \| None` | Get density for element compound. |
| `reset` | `(self)` | Resets all data structures of the service. |
| `add_fingerprint_to` | `(self, crypto)` | Adds the mass fraction's fingerprint to the updatable hash |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_replace` | `(kept, values, elements)` | Give some elements new values; one without a new value loses its old one. |
