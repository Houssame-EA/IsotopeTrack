# `effort.py`

How much work the model puts into an answer, from Low to Extra.

---

## Constants

| Name | Value |
|------|-------|
| `EFFORTS` | `{level.name: level for level in (Effort(LOW, 'Fastest, fo…` |
| `CHECK_PREFIX` | `'[CHECK]'` |

## Classes

### `Effort`

What a level means.

Attributes:
    name (str): As it is shown.
    about (str): What the user gets, in a few words.
    thinks (bool): The model reasons before it answers, when it can.
    thought_tokens (int): Room for that, beside the answer.
    least_context (int): Tokens that the context window needs for it.
    fixes (int): Times that failing code goes back to the model.
    figure_fixes (int): Times that a figure with problems goes back.
    checks (bool): The model checks its answer with other code before it ends.

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `effort_of` | `(cfg)` | The level that is chosen. |
| `context_for` | `(cfg)` | The context window that a question gets. |
| `room_for_reply` | `(cfg, reply)` | Tokens that a reply may have, with the thinking before it. |
| `check_request` | `()` | str: Asks the model to test its own answer, for the level Extra. |
