"""What lies behind the texts of a figure, and which colours can be read on it."""
from contextlib import contextmanager

from PySide6.QtGui import QColor

READABLE = 3.0
"""Least contrast between a text and its background; black on white has 21."""

DARK, LIGHT = "#000000", "#FFFFFF"


def _light(color):
    """How bright a colour looks, from 0 to 1."""
    red, green, blue = (part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4
                        for part in QColor(color).getRgbF()[:3])
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(one, other):
    """The contrast between two colours, from 1 to 21."""
    low, high = sorted((_light(one), _light(other)))
    return (high + 0.05) / (low + 0.05)


def ground_of(config):
    """The colour behind a figure.

    Args:
        config (dict | None): The settings of the figure.

    Returns:
        str: Its name, such as ``"#ffffff"``.
    """
    return (config or {}).get("bg_color") or LIGHT


def behind_text(config, opacity):
    """The colour of a box behind a text: that of the figure, through which the data can still be seen.

    Args:
        config (dict | None): The settings of the figure.
        opacity (int): From 0 to 255.

    Returns:
        QColor: The colour.
    """
    color = QColor(ground_of(config))
    color.setAlpha(opacity)
    return color


def ink_on(config, usual):
    """A colour for lines and small texts, which is the usual one unless it cannot be seen on the background.

    Args:
        config (dict | None): The settings of the figure.
        usual (str): The colour on a white figure.

    Returns:
        QColor: The usual one, or a dark or light grey.
    """
    ground = ground_of(config)
    if contrast(usual, ground) >= READABLE:
        return QColor(usual)
    return QColor("#d1d5db" if contrast(LIGHT, ground) > contrast(DARK, ground) else "#374151")


@contextmanager
def readable_on(window, background):
    """Draw a figure again for the time that it is saved, when its texts cannot be read on the new background.

    Args:
        window (QWidget): Its window; one that is no figure window stays as it is.
        background (QColor | None): What the user chose; None, or one that is
            transparent, for that of the figure.

    Yields:
        bool: Whether the figure was drawn again.
    """
    config = getattr(getattr(window, "node", None), "config", None)
    text = (config or {}).get("font_color") or DARK
    if (config is None or background is None or not background.alpha() or not hasattr(window, "_view")
            or contrast(text, background) >= READABLE):
        yield False
        return
    before, view = {key: config[key] for key in ("font_color", "bg_color") if key in config}, window._view()
    readable = max((DARK, LIGHT), key=lambda color: contrast(color, background))
    config.update(font_color=readable, bg_color=background.name())
    try:
        window._refresh()
        window._show_view(view)
        yield True
    finally:
        for key in ("font_color", "bg_color"):
            config.pop(key, None)
        config.update(before)
        window._refresh()
        window._show_view(view)
