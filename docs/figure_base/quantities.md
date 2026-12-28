# `quantities.py`

The kinds of data that a figure can show of the particles.

A kind goes by its name in the unit it is stored in, such as
``"Element Mass (fg)"``, which also stands in the project files. The name is
shown in the unit that the user chose with ``units.relabel``.

---

## Constants

| Name | Value |
|------|-------|
| `FIELDS` | `{'Counts': 'elements', 'Element Mass (fg)': 'element_mass…` |
| `AMOUNTS` | `('Counts', 'Element Mass (fg)', 'Particle Mass (fg)', 'El…` |
| `ABSOLUTE` | `(*AMOUNTS, 'Element Diameter (nm)', 'Particle Diameter (n…` |
| `SHARES` | `('Element Mass %', 'Particle Mass %', 'Element Mole %', '…` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `field_of` | `(config)` | The field of the particles that holds the kind of data chosen for a figure. |
| `axis_label` | `(kind)` | What stands at an axis with a kind of data. |
