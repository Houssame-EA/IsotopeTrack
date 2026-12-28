# `searches/isotope_combinations.py`

Isotope ratios of particles with and without other elements.

---

## Constants

| Name | Value |
|------|-------|
| `COMBO_MIN_PARTICLES` | `30` |
| `COMBO_MAX` | `6` |
| `COMBO_MAX_ELEMENTS` | `8` |
| `COMBO_SIGNAL_BINS` | `5` |
| `ISOTOPE_COMBO_MIN_GAP` | `0.01` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `combination_labels` | `(ctx, symbol: str) → list[tuple[str, str]]` | The other elements whose presence or absence makes a particle's combination. |
| `combination_rule` | `(num: str, den: str, others, present) → str` | Figure Builder rule keeping the particles of one exact combination. |
| `combination_name` | `(symbol: str, present) → str` | Name of a combination: ``Pb only``, ``Pb + Zn``, ``Pb + Cu + Zn``. |
| `combination_test` | `(ctx, symbol: str, num: str, den: str, use: np.ndarray)` | Test whether an isotope ratio differs between the particles' element combinations. |
| `combination_findings` | `(ctx, tests: list) → list` | Cards for the isotope ratios that differ between element combinations. |
