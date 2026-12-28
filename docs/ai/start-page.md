# `start_page.py`

What an empty conversation shows: the connected data, and questions to begin with.

---

## Constants

| Name | Value |
|------|-------|
| `WIDTH` | `760` |

## Classes

### `QuestionCard` *(extends `QFrame`)*

A question that is asked with a click.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, title, question)` |  |
| `mouseReleaseEvent` | `(self, event)` | Ask it. |
| `keyPressEvent` | `(self, event)` | Ask it with Enter or Space. |

### `StartPage` *(extends `QScrollArea`)*

The page of a conversation without messages.

Attributes:
    asked (Signal): A question was chosen.
    model_wanted (Signal): The user wants to choose a model.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self)` |  |
| `show_icon` | `(self, icon)` | Show another picture above the title, such as after the theme changed. |
| `show_data` | `(self, about, questions, ready, local=True)` | Show other data. |
