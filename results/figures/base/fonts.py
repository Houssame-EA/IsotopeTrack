"""The font that the user chose for a figure."""

import matplotlib
from matplotlib.font_manager import FontProperties

from results.figures.base.defaults import FONT
from widget.plot_text import TextStyle

FAMILIES = (
    "Times New Roman", "Arial", "Helvetica", "Calibri", "Verdana",
    "Tahoma", "Georgia", "Trebuchet MS", "Comic Sans MS", "Impact",
    "Lucida Console", "Courier New", "Palatino", "Garamond", "Book Antiqua",
)
"""The fonts to choose from."""


def font_of(config):
    """The font that the user chose, with its size and colour.

    Args:
        config (dict | None): The settings of the figure.

    Returns:
        TextStyle: The font; what an older project does not say is as in
        :class:`~widget.plot_text.TextStyle`.
    """
    config = config or {}
    return TextStyle(**{key.removeprefix("font_"): config[key] for key in FONT if key in config})


def text_style(config, **other):
    """How the texts of a Matplotlib figure look.

    Args:
        config (dict): The settings of the figure.
        **other: What is different for some texts, such as ``fontsize``.

    Returns:
        dict: ``fontfamily``, ``fontsize``, ``fontweight``, ``fontstyle`` and
        ``color``, for the texts of Matplotlib.
    """
    font = font_of(config)
    return {"fontfamily": font.family, "fontsize": font.size, "color": font.color,
            "fontweight": "bold" if font.bold else "normal", "fontstyle": "italic" if font.italic else "normal",
            **other}


def font_properties(config):
    """The font for the parts of Matplotlib that take one as a whole, such as a legend.

    Args:
        config (dict): The settings of the figure.
    """
    font = font_of(config)
    return FontProperties(family=font.family, size=font.size, weight="bold" if font.bold else "normal",
                          style="italic" if font.italic else "normal")


def formula_command(config=None):
    """What a formula of Matplotlib begins with to be written in the font of the figure.

    Matplotlib writes formulas, such as raised mass numbers, in a font of its
    own unless it is told another one.

    Args:
        config (dict | None): The settings of the figure, or None to keep the
            font that Matplotlib uses at the moment.
    """
    if not config:
        return r"\mathrm"
    font = font_of(config)
    matplotlib.rcParams.update({
        "mathtext.fontset": "custom", "mathtext.rm": font.family, "mathtext.it": f"{font.family}:italic",
        "mathtext.bf": f"{font.family}:bold"})
    return r"\mathbf" if font.bold else r"\mathit" if font.italic else r"\mathrm"
