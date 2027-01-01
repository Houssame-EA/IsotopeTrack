# `particles.py`

The samples and isotopes among the particles that reach a figure.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `is_multi` | `(input_data)` | Whether the particles are those of several samples. |
| `sample_names` | `(input_data)` | The names of the samples when there are several, else an empty list. |
| `single_sample_name` | `(input_data)` | The name of the sample when there is only one, else None. |
| `by_sample` | `(input_data)` | The particles of each sample, in the order of the samples. |
| `isotopes` | `(input_data, raw=False)` | The chosen isotopes by mass, or without a choice those that the particles hold. |
| `is_still_there` | `(input_data, name)` | Whether a figure can still show an isotope that was chosen in it before, also when no particle holds it now. |
| `about_removed` | `(input_data, names)` | What to write in an empty figure whose isotopes were taken out of the project, or an empty text. |
