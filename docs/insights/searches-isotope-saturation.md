# `searches/isotope_saturation.py`

Isotope ratios that change at high signals, because the detector stops counting all ions.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `saturation_classes` | `(ctx, num: str, den: str) → list[dict] \| None` | The signal classes the saturation check compared, as Figure Builder rules. |
| `_saturation_finding` | `(ctx, symbol: str, num: str, den: str)` | A card saying the biggest particles exceed the detector's linear range, when found. |
| `analyse_isotope_saturation` | `(ctx, progress=None) → list` | Say when the biggest particles' isotope ratio saturates, and why they are left out. |
