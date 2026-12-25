# `no_wheel.py`

Widgets that do not change when the user scrolls the page they are on.

---

## Classes

### `_NoWheel`

Leaves the mouse wheel to the page.

| Method | Signature | Description |
|--------|-----------|-------------|
| `wheelEvent` | `(self, event)` | Let the page scroll. |

### `NoWheelSpinBox` *(extends `_NoWheel, QDoubleSpinBox`)*

A box for a number with decimals.

### `NoWheelIntSpinBox` *(extends `_NoWheel, QSpinBox`)*

A box for a whole number.

### `NoWheelComboBox` *(extends `_NoWheel, QComboBox`)*

A list of choices.
