# `searches/interference_cards.py`

The findings about interferences, written from the flags of the search.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `analyse_interference` | `(ctx, progress=None) → list` | Flag masses whose particles may be an interference from another element. |
| `_join` | `(items: list[str]) → str` | Join words as ``"a"``, ``"a and b"`` or ``"a, b and c"``. |
| `_flag_notes` | `(f: dict, said: set) → str` | Sentences about how one flag was reached, each said once per card. |
| `_interference_card` | `(parent_symbol: str, child_symbol: str, flags: list[dict])` | Build one card for every mass of *child_symbol* explained by *parent_symbol*. |
| `_excess_card` | `(child_symbol: str, flags: list[dict])` | Card for suspect masses that carry an interference and a real element as well. |
