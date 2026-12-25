# `attention.py`

Soft pulsing glow that marks a button the user should click next.

A widget is given an amber glow that grows and fades in a loop until the
reason for it is gone, e.g. Detect Peaks while some isotopes have changed
settings, or Results while fresh results are waiting.

---

## Constants

| Name | Value |
|------|-------|
| `ATTENTION_COLOR` | `(243, 156, 18)` |
| `PULSE_MS` | `1400` |

## Classes

### `AttentionPulse` *(extends `QObject`)*

Amber glow around one widget, pulsing while it is on.

Args:
    widget (QWidget): Widget to mark.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, widget)` |  |
| `is_on` | `(self)` | Whether the glow is showing. |
| `set_on` | `(self, on)` | Start or stop the glow. |
| `_step` | `(self, value)` |  |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `set_attention` | `(widget, on)` | Turn the pulsing glow of *widget* on or off, creating it when first needed. |
