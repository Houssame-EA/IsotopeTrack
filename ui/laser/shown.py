"""What the laser window shows, ready to be drawn, copied and saved."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from core.model import Isotope
from ui.laser.look import Look
from utils.unit import units

ALONG, ACROSS, SHOT = "Distance along the line (µm)", "Across the lines (µm)", "Shot"
SHORT_NAMES = {ALONG: "Along (µm)", ACROSS: "Across (µm)"}
"""The names of the axes for one of several panels, which have less room."""


@dataclass
class Layer:
    """An isotope, or the ratio of two.

    Attributes:
        isotopes (list[str]): The isotope, or the two of a ratio.
        values (np.ndarray): Row and pixel; not a number where nothing was measured.
        low (float): Lower end of the colour scale.
        top (float): Upper end of it.
    """

    isotopes: list
    values: np.ndarray
    low: float
    top: float

    @property
    def name(self):
        """str: Such as ``"88Sr"`` or ``"88Sr / 43Ca"``."""
        return " / ".join(self.isotopes)

    @property
    def title(self):
        """str: The name with raised mass numbers."""
        return " / ".join(Isotope.named(name).superscript for name in self.isotopes)


@dataclass
class Shown:
    """An image, or the curves of several isotopes.

    Attributes:
        layers (list[Layer]): One for an image, or one for each curve.
        unit (str): Unit of the values, empty for a ratio.
        pixel (float): Width of a pixel in µm.
        spacing (float | None): Distance between the lines in µm; None when they
            are not evenly spaced, then the lines have their names.
        rows (list[str]): Name of each line.
        square (bool): Whether a µm is as long in both directions.
        look (Look): The colours and the scale.
        spot (bool): Whether the laser stayed at one place, so that the pixels are shots.
    """

    layers: list
    unit: str
    pixel: float
    spacing: float | None
    rows: list
    square: bool = False
    look: Look = field(default_factory=Look)
    spot: bool = False

    @property
    def along(self):
        """str: What the horizontal axis shows."""
        return SHOT if self.spot else ALONG

    def place(self, column):
        """str: The middle of a pixel in µm, or its shots."""
        first, last = column * self.pixel, (column + 1) * self.pixel
        if self.spot:
            return f"shot {last:g}" if self.pixel == 1 else f"shots {first + 1:g} to {last:g}"
        return f"{(first + last) / 2:g} µm"

    @property
    def title(self):
        """str: What is shown, with raised mass numbers."""
        return ", ".join(layer.title for layer in self.layers)

    @property
    def shape(self):
        """tuple[int, int]: Number of rows and of pixels in a row."""
        return self.layers[0].values.shape

    @property
    def width(self):
        """float: Length of the rows in µm."""
        return self.shape[1] * self.pixel

    @property
    def height(self):
        """float: Height of all rows in µm, or their number when they have no distance."""
        return self.shape[0] * (self.spacing or 1.0)


def kind_of_unit(unit):
    """What the Settings call a unit: amounts follow the decimals and the notation there, others do not."""
    return "counts" if unit.startswith("counts") else None


def amount(value, unit):
    """A value with the decimals and the notation of the Settings."""
    return units.text(value, kind_of_unit(unit), ",.0f" if abs(value) >= 1000 else ".3g")


def written(value, unit):
    """A value with its unit."""
    return f"{amount(value, unit)} {unit}".strip()
