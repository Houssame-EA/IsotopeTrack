# `isotope_names.py`

What the name of an isotope says: its mass, its element, and which isotopes belong together.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `symbol_of` | `(label: str) → str` | Element symbol of an isotope label such as ``"56Fe"`` or ``"Fe56"``. |
| `mass_symbol` | `(label: str) → tuple[int \| None, str \| None]` | Split an isotope label into mass number and symbol. |
| `same_element` | `(a: str, b: str) → bool` | Return whether two labels are isotopes of one element. |
| `mass_related` | `(a: str, b: str) → bool` | Return whether two masses could be an oxide, hydroxide or M²⁺ of each other. |
