# `correlation/equations.py`

Equations of isotopes, such as ``56Fe / 48Ti`` or ``(Fe + Al) / Si``.

---

## Constants

| Name | Value |
|------|-------|
| `OPERATORS` | `{ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: …` |
| `FUNCTIONS` | `{'log': np.log10, 'ln': np.log, 'sqrt': np.sqrt, 'abs': n…` |
| `ISOTOPE` | `re.compile('(?<![\\w.])(\\d{1,3}[A-Z][a-z]?\|[A-Z][a-z]?)(…` |

## Classes

### `EquationError` *(extends `ValueError`)*

An equation that cannot be worked out; the text says why.

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `isotopes_of` | `(equation, known)` | The isotopes in an equation. |
| `work_out` | `(equation, columns)` | The value of an equation for each particle. |
| `_value_of` | `(node, values)` | The value of a part of an equation. |
