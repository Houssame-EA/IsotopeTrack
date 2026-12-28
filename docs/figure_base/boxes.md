# `boxes.py`

Boxes with settings that several figures have.

Each box is made with the settings as they are now; ``build()`` gives the
widget and ``collect()`` what the user chose.

---

## Constants

| Name | Value |
|------|-------|
| `ONLY_GROUPS` | `'Only applies under GROUPS -- every other role already sh…` |

## Classes

### `ColorButton` *(extends `QPushButton`)*

A button that shows a colour and lets the user choose another one.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, color, title='Choose Color', parent=None)` | Show a colour. |
| `color` | `(self)` | str: The colour that the button shows. |
| `color` | `(self, color)` |  |
| `_choose` | `(self)` | Let the user choose another colour. |

### `NameBox`

The names that samples or isotopes have in a figure, and their colours.

Args:
    config (dict): The settings of the figure.
    names (list[str]): What can get another name.
    setting (str): Where the figure keeps the names that the user gave.
    colors (dict | None): The colours that each has: the name of the
        setting and its label.
    default (callable | None): Gives the colour of one for which none was
        chosen, from the setting, the name and its place in *names*. Such a
        colour is not kept, so that it follows the figure.
    title (str): Title of the box.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, config, names, setting, colors=None, default=None, title='')` |  |
| `build` | `(self)` | Make the box, with a row for each name. |
| `collect` | `(self)` | The names and colours that the user chose. |

### `SampleBox` *(extends `NameBox`)*

The names that the samples have in a figure, and their colours.

Args:
    config (dict): The settings of the figure.
    input_data (dict | None): The particles that the figure shows.
    colors (dict | None): See :class:`NameBox`.
    default (callable | None): See :class:`NameBox`.
    title (str): Title of the box.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, config, input_data, colors=None, default=None, title='Samples')` |  |

### `IsotopeBox` *(extends `NameBox`)*

The names that the isotopes have in a figure, and their colours.

Args:
    config (dict): The settings of the figure.
    input_data (dict | None): The particles that the figure shows.
    names (list[str]): The isotopes, or the groups that are shown for them.
    title (str): Title of the box.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, config, input_data, names, title='Isotopes')` |  |

### `SampleOrder`

The order of the samples in a figure.

Args:
    config (dict): The settings of the figure.
    samples (list): The names of the samples.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, config, samples)` |  |
| `build` | `(self)` | Make the box, with a list whose rows can be dragged. |
| `_move` | `(self, step)` | Move the chosen sample up or down. |
| `collect` | `(self)` | The samples in their order. |

### `FontBox`

The font of a figure, with its size and colour.

Args:
    config (dict): The settings of the figure.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, config)` |  |
| `build` | `(self, on_change=None)` | Make the box. |
| `collect` | `(self)` | The font that the user chose. |

### `ExportBox`

The background of a Matplotlib figure, its size, and the kind of file that it is saved in.

Args:
    config (dict): The settings of the figure.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, config)` |  |
| `build` | `(self)` | Make the box. |
| `collect` | `(self)` | What the user chose. |

### `ClassifierBox`

How the groups of a Particle Classifier are shown.

Without a classifier before the figure the box says so, and nothing is
collected, so that the figure keeps what was chosen for the next one.

Args:
    config (dict): The settings of the figure.
    input_data (dict | None): The particles that the figure shows.
    arity (str): What the figure can show, a ``classifier_view.ARITY_…``.
    disabled_roles (dict | None): Ways that it cannot show the groups in
        at the moment, and why; they stay in the list with the reason.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, config, input_data, arity, disabled_roles=None)` |  |
| `build` | `(self)` | Make the box. |
| `_roles` | `(self)` | The field for the way in which the groups are shown. |
| `_scopes` | `(self)` | The field for the isotopes of a particle that count for its group; only the role GROUPS needs it. |
| `collect` | `(self)` | What the user chose, or nothing without a classifier. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `note` | `(text, warning=False)` | A small text that explains a setting, in the colours of the app. |
