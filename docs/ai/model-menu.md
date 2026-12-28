# `model_menu.py`

The two small menus beside the question: which model answers, and with how much effort.

---

## Constants

| Name | Value |
|------|-------|
| `GROUPS` | `(('ollama', 'Ollama'), ('mlx', 'MLX'))` |

## Classes

### `ModelFinder` *(extends `QObject`)*

Looks for the models in a thread, so that the window never waits.

Attributes:
    found (Signal): The models, see :func:`find_models`.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` |  |
| `_keep` | `(self, models)` |  |
| `look` | `(self, mlx_host)` | Look for them, unless that is going on already. |

### `_MenuButton` *(extends `QToolButton`)*

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, tip)` |  |

### `ModelButton` *(extends `_MenuButton`)*

Shows the model and lets the user take another one, also in the middle of a conversation.

Attributes:
    chosen (Signal): One of the found models.
    settings_wanted (Signal): The user wants the settings.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, finder)` |  |
| `show_cfg` | `(self, cfg, later=None)` | Show the model of the settings. |
| `_open` | `(self)` |  |
| `_fill` | `(self)` |  |

### `EffortButton` *(extends `_MenuButton`)*

Shows the effort and lets the user take another one.

Attributes:
    chosen (Signal): Its name.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self)` |  |
| `show_cfg` | `(self, cfg)` | Show the effort of the settings. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `short_name` | `(model)` | The last part of a model's name or folder. |
| `find_models` | `(mlx_host)` | Every model on this computer. Takes some seconds when a server does not answer. |
