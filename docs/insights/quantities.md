# `quantities.py`

How the measured quantities are named in the text of a finding, and their units.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `shown_unit` | `(data_key: str) → str` | Unit to write after a value of *data_key* in card text: the app's chosen one. |
| `shown_text` | `(value: float, data_key: str) → str` | A value of *data_key* with its unit, such as ``"1.23 fg"``. |
