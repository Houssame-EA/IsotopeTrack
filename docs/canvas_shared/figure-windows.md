# `figure_windows.py`

The windows of the figures on the results canvas.

A node keeps its figures in ``_figures``, each a :class:`FigureView` with a
window and settings of its own. A node that has only one window, such as the
Figure Builder, keeps it in ``_figure_dialog``.

Closing a window only hides it, so that it opens again as the user left it.
The canvas shows a small picture of every figure while the mouse is on its
node; the last one taken also stands in ``_figure_thumbnail`` of the node.

---

## Constants

| Name | Value |
|------|-------|
| `PICTURE_WIDTH` | `400` |
| `QUIET` | `450` |

## Classes

### `KeptWindow` *(extends `QObject`)*

Hides a figure window when it is closed, and takes a picture of the figure when it changed.

It belongs to the window and goes away with it.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window, node, keep)` | Keep a window. |
| `eventFilter` | `(self, window, event)` | Hide the window in place of closing it, unless it is closed for good. |
| `show` | `(self)` | Show the window in front of the others. |
| `take_picture` | `(self)` | Take a small picture of what is drawn in the window, without its buttons. |

### `FigureView`

One figure of a node: settings of its own, and the data of the node.

The window of the figure gets it in place of the node. The settings that
the user changes stand in ``config``. They take the place of those of the
node while a method of the node runs that is named ``extract_…``,
``classifier_…`` or ``panel_…``. A method with another name sees the
settings of the node, which nobody changes: it would answer as in a new
figure, whatever the user chooses. Everything else is that of the node.

Attributes:
    node (WorkflowNode): The node.
    config (dict): The settings of the figure.
    dialog (QDialog | None): Its window, once it was opened.
    thumbnail (QPixmap | None): The last picture of it.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, node, window_class, main_window, config=None)` | Make a figure, without a window yet. |
| `__setattr__` | `(self, name, value)` | Set what belongs to the figure here, and everything else in the node. |
| `__getattr__` | `(self, name)` | What the node has, with the settings of the figure where they count. |
| `_with_settings` | `(self, method)` | Let a method of the node run with the settings of the figure. |
| `open` | `(self)` | Show the window of the figure, which is made the first time. |
| `_keep_picture` | `(self, picture)` | Keep a picture of the figure, also as that of the node. |
| `close` | `(self)` | Take the figure out of the node and free its window. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `close_for_good` | `(window)` | Close a window of a node, and free it. |
| `add_figure` | `(node, window_class, main_window)` | Open one more figure of a node, with the settings of the one before it. |
| `saved_figures` | `(node)` | What a project keeps of the figures of a node. |
| `restore_figures` | `(node, window_class, main_window, saved)` | Bring the figures of a node back from a project, without opening their windows. |
| `_encoded` | `(picture)` | A picture as a PNG in base64, or None. |
| `_decoded` | `(text)` | The picture that :func:`_encoded` wrote, or None when there is none. |
| `show_only_window` | `(node, make)` | Show the window of a node that has only one. |
| `take_first_picture` | `(node, make)` | Take a picture of the figure of a node that has none open. |
| `free_figures` | `(node)` | Free all figure windows of a node that is taken from the canvas. |
| `_tell_about_classifier` | `(node, window)` | Tell the user once for every kind of figure that it leaves out the groups of a Particle Classifier. |
| `_show_classifier_message` | `(node, window)` | Say that a figure shows the isotopes as if there were no classifier. |
| `_settings` | `()` | Where the app keeps what the user does not want to see again. |
| `_hidden` | `(kind)` | The setting for whether the message is hidden for a kind of figure. |
