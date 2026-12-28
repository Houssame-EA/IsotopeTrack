"""Whether a colour can be seen on another one, and a colour close to it that can."""
from __future__ import annotations

from PySide6.QtGui import QColor

VISIBLE = 3.0
"""Least contrast of a line or a point with what is behind it; black on white has 21."""

STEP = 0.03


def brightness(color):
    """How bright a colour looks, from 0 to 1."""
    red, green, blue = (part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4
                        for part in QColor(color).getRgbF()[:3])
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(one, other):
    """The contrast between two colours, from 1 to 21."""
    low, high = sorted((brightness(one), brightness(other)))
    return (high + 0.05) / (low + 0.05)


def visible_on(color, ground, least=VISIBLE):
    """A colour as it is, or darker or lighter until it can be seen on a background.

    Args:
        color: Any colour of Qt.
        ground: What is behind it.
        least (float): The contrast that it needs.

    Returns:
        QColor: A colour of the same hue, as opaque as the first one.
    """
    color = QColor(color)
    hue, strength, light, opacity = color.getHslF()
    by = -STEP if brightness(ground) > 0.18 else STEP
    while contrast(color, ground) < least and 0 < light + by < 1:
        light += by
        color = QColor.fromHslF(max(hue, 0.0), strength if hue >= 0 else 0.0, light, opacity)
    return color
