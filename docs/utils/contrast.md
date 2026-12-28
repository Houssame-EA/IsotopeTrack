# `contrast.py`

Whether a colour can be seen on another one, and a colour close to it that can.

---

## Constants

| Name | Value |
|------|-------|
| `VISIBLE` | `3.0` |
| `STEP` | `0.03` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `brightness` | `(color)` | How bright a colour looks, from 0 to 1. |
| `contrast` | `(one, other)` | The contrast between two colours, from 1 to 21. |
| `visible_on` | `(color, ground, least=VISIBLE)` | A colour as it is, or darker or lighter until it can be seen on a background. |
