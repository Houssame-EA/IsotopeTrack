"""How the texts of a pyqtgraph plot look: its title, its axes and its legend."""

import re
from dataclasses import dataclass

import pyqtgraph as pg
from PySide6.QtGui import QColor, QFont

from utils.unit import units

SIDES = ("bottom", "left")
"""The axes that have a name and numbers."""


@dataclass(frozen=True)
class TextStyle:
    """A font with its size and colour.

    Attributes:
        family (str): Name of the font.
        size (float): Its size, in points.
        bold (bool): Whether it is bold.
        italic (bool): Whether it is italic.
        color (str): Its colour, such as ``"#000000"``.
    """

    family: str = "Times New Roman"
    size: float = 18
    bold: bool = False
    italic: bool = False
    color: str = "#000000"

    @classmethod
    def of_axis(cls, axis, **usual):
        """The style that the name of an axis is written in.

        Args:
            axis (pg.AxisItem): The axis.
            **usual: What to take for what the axis does not tell.
        """
        now, found = axis.labelStyle, dict(usual)
        size = re.match(r"([\d.]+)pt", str(now.get("font-size", "")))
        if size:
            found["size"] = float(size[1])
        if now.get("font-family"):
            found["family"] = now["font-family"].strip("\"'")
        if now.get("font-weight"):
            found["bold"] = now["font-weight"] == "bold"
        if now.get("font-style"):
            found["italic"] = now["font-style"] == "italic"
        if now.get("color"):
            found["color"] = QColor(now["color"]).name()
        return cls(**found)

    def font(self):
        """QFont: The font, for what is drawn with Qt."""
        font = QFont(self.family)
        font.setPointSizeF(self.size)
        font.setBold(self.bold)
        font.setItalic(self.italic)
        return font

    def for_label(self):
        """dict: The style of a text in a plot, for ``pyqtgraph.LabelItem.setText``."""
        return {"family": self.family, "size": f"{self.size:g}pt", "bold": self.bold, "italic": self.italic,
                "color": self.color}

    def for_axis(self):
        """dict: The style of the name of an axis, for ``pyqtgraph.AxisItem.setLabel``."""
        return {"color": self.color, "font-size": f"{self.size:g}pt", "font-family": f'"{self.family}"',
                "font-weight": "bold" if self.bold else "normal", "font-style": "italic" if self.italic else "normal"}


def write_title(plot, text, style):
    """Write the title of a plot.

    Args:
        plot (pg.PlotItem): The plot.
        text (str): The title; empty for none.
        style (TextStyle): How it looks.
    """
    plot.setTitle((text or "").strip(), **style.for_label())


def write_axis_name(plot, side, text, style, unit=None):
    """Write what an axis shows, in the units that the user chose.

    Args:
        plot (pg.PlotItem): The plot.
        side (str): The axis, such as ``"bottom"``.
        text (str): What it shows.
        style (TextStyle): How it looks.
        unit (str | None): Its unit, written in parentheses behind the text.
    """
    plot.setLabel(side, units.relabel(text), units=units.relabel(unit) or None, **style.for_axis())


def style_legend(legend, style):
    """Write the names in a legend in another style.

    Args:
        legend (pg.LegendItem | None): The legend.
        style (TextStyle): How its names look.
    """
    if legend is None:
        return
    legend.setLabelTextSize(f"{style.size:g}pt")
    legend.setLabelTextColor(QColor(style.color))
    for _, label in legend.items:
        label.setText(label.text, **style.for_label())
    legend.update()


def style_plot(plot, style, title_style=None, legend_style=None, title=None, names=None):
    """Write all texts of a plot in another style.

    Args:
        plot (pg.PlotItem): The plot.
        style (TextStyle): How the names and numbers of the axes look.
        title_style (TextStyle | None): How the title looks, if not like the axes.
        legend_style (TextStyle | None): How the legend looks, if not like the axes.
        title (str | None): The title, or None for the one that it has.
        names (dict | None): What an axis shows and its unit, by the axis;
            None for what it shows now.
    """
    write_title(plot, plot.titleLabel.text if title is None else title, title_style or style)
    for side in SIDES:
        axis = plot.getAxis(side)
        text, unit = (names or {}).get(side) or (axis.labelText, axis.labelUnits)
        write_axis_name(plot, side, text, style, unit)
        axis.setStyle(tickFont=style.font(), tickTextOffset=10, tickLength=10)
        axis.setTextPen(QColor(style.color))
        axis.setPen(pg.mkPen(style.color, width=1))
    style_legend(plot.legend, legend_style or style)
