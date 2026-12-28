# `palette.py`

The colours that figures give to isotopes, combinations and samples.

---

## Constants

| Name | Value |
|------|-------|
| `COLORS` | `('#3B82F6', '#10B981', '#F59E0B', '#EF4444', '#8B5CF6', '…` |
| `OTHERS` | `'#9CA3AF'` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `give_color` | `(item, setting, key='')` | Tell where the colour of an item is kept, so that a double-click on it can change the colour. |
| `color_at` | `(place)` | The colour of the thing at a place of a list; after the last colour comes the first again. |
| `get_sample_color` | `(name, place, config)` | The colour of a sample: the one that the user chose, or that of its place among all samples. |
| `isotope_colors` | `(names, input_data, config, chosen=True)` | The colour of each isotope, the same in all figures and for all samples. |
