# `names.py`

How isotopes, combinations, samples and numbers are written in a figure.

---

## Constants

| Name | Value |
|------|-------|
| `LABEL_MODES` | `['Symbol', 'Mass + Symbol', 'Atomic Notation']` |

## Classes

### `Renderer` *(extends `enum.Enum`)*

What draws a text, and so how raised digits are written in it.

``MATHTEXT`` is Matplotlib, which writes them as a formula, and ``HTML`` is
pyqtgraph and Qt.

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `parse_element_label` | `(label)` | The symbol and the mass number of an isotope. |
| `format_element_label` | `(key, mode, renderer=Renderer.HTML, config=None)` | Write an isotope, or several with a comma between them, as the user wants. |
| `format_combination_label` | `(label, mode, renderer=Renderer.HTML, config=None)` | Write the isotopes of a combination and keep what stands between them, such as ``", "`` or ``" + "``. |
| `get_display_name` | `(name, config)` | What a sample is called in a figure. |
| `isotope_name` | `(isotope, config, renderer=Renderer.MATHTEXT)` | An isotope as the user wants it written, or the name that the user gave it. |
| `combination_name` | `(combination, config, renderer=Renderer.MATHTEXT)` | The isotopes of a combination as the user wants them written, by mass. |
| `count_of` | `(number, what)` | A number of things, such as ``"1 edge"`` or ``"1,420 particles"``. |
| `chosen_number` | `(value, kind, usual, renderer=Renderer.MATHTEXT)` | An amount with the decimals and the notation of the Settings. |
| `short_number` | `(value, kind=None)` | A number with three digits that count, such as ``"1,420"`` or ``"0.0123"``. |
| `_three_digits` | `(value)` | A number with three digits that count, see :func:`short_number`. |
