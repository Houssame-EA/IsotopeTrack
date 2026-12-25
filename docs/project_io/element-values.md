# `element_values.py`

Mass, moles and diameter of the exported signals of one element.

The calibration, mass fraction and density are the same for all the signals of
an element in a sample, so they are looked up once and used on all its counts.

---

## Classes

### `ElementValues`

Turns the counts of one element in one sample into mass, moles and diameter.

Attributes:
    counts_per_fg (float): Counts given by 1 fg of the element.
    atomic_mass (float): Atomic mass, g/mol.
    mass_fraction (float | None): Share of the element in its compound, or
        None when the element itself is reported.
    molecular_weight (float | None): Of the compound, g/mol.
    density (float | None): Of what is reported, g/cm³; no diameter when None.
    to_diameter (callable): ``(mass_fg, density)`` to a diameter in nm.

| Method | Signature | Description |
|--------|-----------|-------------|
| `of` | `(cls, main_window, sample_name, isotope, data_type)` | Look up everything needed for one element of one sample. |
| `mass_and_moles` | `(self, counts)` | Mass and moles of some signals. |
| `diameters` | `(self, mass)` | Diameter of spheres of some masses. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `is_pure_element` | `(mass_fraction)` | Whether a mass fraction means a pure element (effectively 1.0). |
| `counts_by_isotope` | `(particles)` | Counts of each isotope, only from the particles that have it. |
