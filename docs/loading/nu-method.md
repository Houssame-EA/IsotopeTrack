# `nu_method.py`

The acquisition method saved in a Nu run folder.

Nu Instruments software puts a copy of the method into every run folder, a
JSON file that ends in ``.method``: the mass range, the settings of the
hexapole, the quadrupole and the autoblanking, and the masses that are skipped.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `read_nu_method` | `(folder)` | Read the method a Nu run was measured with. |
