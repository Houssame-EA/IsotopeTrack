# `power_ticks.py`

Axes of Matplotlib that follow the notation of the Settings.

---

## Classes

### `PowerTicks` *(extends `ScalarFormatter`)*

The numbers of an axis, with a power of ten when its name says that it shows an amount.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_is_amount` | `(self)` | Whether the axis shows an amount, such as a mass. |
| `get_offset` | `(self)` | The factor at the end of the axis, which amounts do not need. |
| `__call__` | `(self, value, pos=None)` | The number at a tick. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `write_powers` | `(axis)` | Let the numbers of an axis follow the notation that the user chose. |
| `with_power` | `(value, digits)` | A number with a power of ten, in the font of the other numbers. |
