# `shares.py`

The shares of a whole that the slices of a pie stand for.

---

## Constants

| Name | Value |
|------|-------|
| `REST` | `'Others'` |

## Classes

### `Share`

A part of a whole.

Attributes:
    value (float): How much it is; it decides the size of the slice.
    particles (int): The number of its particles.
    amount (float | None): How much these particles hold, in the kind of
        data of the figure; None when the figure counts particles.
    per_ml (float): The number of its particles in a mL of the sample.
    parts (dict): How much of it each isotope is.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__add__` | `(self, other)` | Both parts together. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `together` | `(shares)` | The shares of several samples as those of one. |
| `largest_first` | `(shares, least)` | The shares by their size, and at the end those that are too small, taken together. |
| `slices_of` | `(shares, config, name_of, colors, per_ml=False)` | The slices for the shares of a pie. |
| `_largest_parts` | `(parts, config, name_of)` | The three isotopes that a share holds most of, such as ``"Fe 60%, Ti 40%"``. |
| `amount_text` | `(amount, kind)` | An amount with its unit, such as ``"12.3 fg"``. |
