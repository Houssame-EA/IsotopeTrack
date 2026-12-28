# `per_ml.py`

Numbers of particles in a mL of the sample.

The canvas gives them with the particles, as ``concentration_meta``: the volume
of each sample that was measured and its dilution.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `conc_meta_available` | `(input_data)` | Whether the volume that was measured is known for any sample, from its transport rate. |
| `per_ml_active` | `(config, input_data)` | Whether a figure shows particles per mL: the user chose it, and it is known. |
| `per_ml_factor` | `(input_data, sample)` | How many particles in a mL of the sample one particle stands for. |
| `format_per_ml` | `(value, renderer=Renderer.HTML, config=None)` | Write a number of particles per mL with a power of ten, in the font of the figure. |
