# `catalog.py`

The list of the figures that can be put on the results canvas.

The canvas makes its palette, its icons and its windows from this list, and a
project file is read with it. A new figure needs one entry here.

---

## Constants

| Name | Value |
|------|-------|
| `FIGURES` | `{figure.node_type: figure for figure in (Figure('histogra…` |

## Classes

### `Figure`

A figure of the results canvas.

Attributes:
    node_type (str): The kind of figure, as it stands in a project file.
    node (type): Its node.
    window (type): Its window.
    name (str): Its name in the palette and in the menu of the canvas.
    short_name (str): Its name under the icon on the canvas.
    icon (str): Its icon, by the name in Font Awesome.
    colors (tuple[str, str]): The two colours of the icon.
    several (bool): Whether every double-click opens one more window, with
        settings of its own.
