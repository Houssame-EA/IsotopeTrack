"""How the laser images look: what is shown, the colours and the scale, and the row where the user chooses them."""
from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from functools import lru_cache

import numpy as np
from PySide6.QtCore import QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QIcon, QImage, QPixmap
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QSizePolicy, QWidget

from core.model import Isotope
from results.figure_builder.core.styles import COLORMAPS
from ui.laser.mix import MixRow
from widget.page_window import label

ONE, RATIO, MIX = "One isotope", "Ratio of two", "Mix"
"""What an image shows."""

USUAL_COLORS = "inferno"


@dataclass
class Look:
    """How the images are drawn.

    Attributes:
        colors (str): Name of the colour map.
        reverse (bool): Whether it goes the other way round.
        log (bool): Whether the scale is a log one.
        smooth (bool): Whether the colours go smoothly from pixel to pixel.
    """

    colors: str = USUAL_COLORS
    reverse: bool = False
    log: bool = False
    smooth: bool = False

    @property
    def map_name(self):
        """str: Name of the colour map for Matplotlib."""
        return f"{self.colors}_r" if self.reverse else self.colors

    def save(self, settings):
        """Keep it for the next start.

        Args:
            settings (QSettings): Where it is kept.
        """
        for name, value in asdict(self).items():
            settings.setValue(f"laser/{name}", value)

    @classmethod
    def saved(cls, settings):
        """The look of the last time.

        Args:
            settings (QSettings): Where it is kept.
        """
        look = cls(**{one.name: settings.value(f"laser/{one.name}", one.default, type=type(one.default))
                      for one in fields(cls)})
        look.colors = look.colors if look.colors in COLORMAPS else USUAL_COLORS
        return look


@lru_cache(maxsize=64)
def color_table(name):
    """The 256 colours of a colour map, as red, green and blue.

    Args:
        name (str): Name for Matplotlib.
    """
    import matplotlib
    return (matplotlib.colormaps[name](np.linspace(0, 1, 256))[:, :3] * 255).round().astype(np.uint8)


def _strip(name):
    """A colour map as an icon."""
    table = color_table(name)[None]
    image = QImage(np.repeat(table, 1, axis=0).tobytes(), 256, 1, 3 * 256, QImage.Format.Format_RGB888)
    return QIcon(QPixmap.fromImage(image.scaled(72, 14, Qt.AspectRatioMode.IgnoreAspectRatio)))


class LookRow(QWidget):
    """What is shown, and in which colours."""

    shown = Signal()
    """Something else is to be shown."""

    changed = Signal()
    """The same is to be drawn in another way."""

    def __init__(self, look, parent=None):
        """Make the row.

        Args:
            look (Look): What is chosen; it is changed in place.
            parent (QWidget | None): Parent widget.
        """
        super().__init__(parent)
        self.look = look
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.kind = QComboBox()
        self.kind.addItems([ONE, RATIO, MIX])
        self.kind.setToolTip("What the large image shows. A mix has several isotopes over each other,\neach in its colour.")
        self.kind.currentIndexChanged.connect(self._kind_chosen)
        row.addWidget(self.kind)
        self._between = label("", "pageAbout")
        row.addWidget(self._between)
        self.other = QComboBox()
        self.other.currentIndexChanged.connect(lambda _index: self.shown.emit())
        self.other.setMinimumContentsLength(6)
        row.addWidget(self.other)
        self.mix = MixRow()
        self.mix.changed.connect(self.changed)
        row.addWidget(self.mix)
        row.addStretch()
        self.colors = QComboBox()
        self.colors.setIconSize(QSize(72, 14))
        self.colors.setToolTip("Colours of the images")
        for name in COLORMAPS:
            self.colors.addItem(_strip(name), name)
        self.colors.setCurrentText(look.colors)
        self.colors.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.colors.currentTextChanged.connect(lambda name: self._set("colors", name))
        row.addWidget(self.colors)
        self.boxes = {}
        for name, text, tip in (("reverse", "Reverse", "The colours the other way round"),
                                ("log", "Log", "A log colour scale, to see weak and strong pixels together"),
                                ("smooth", "Smooth", "Colours go smoothly from pixel to pixel. The values stay the same.")):
            box = QCheckBox(text)
            box.setToolTip(tip)
            box.setChecked(getattr(look, name))
            box.toggled.connect(lambda on, name=name: self._set(name, on))
            row.addWidget(box)
            self.boxes[name] = box
        self._kind_chosen(tell=False)

    @property
    def shows(self):
        """str: :data:`ONE`, :data:`RATIO` or :data:`MIX`."""
        return self.kind.currentText()

    def _set(self, name, value):
        setattr(self.look, name, value)
        self.changed.emit()

    def _kind_chosen(self, _index=0, tell=True):
        kind = self.shows
        self._between.setText("over" if kind == RATIO else "")
        self._between.setVisible(kind == RATIO)
        self.other.setVisible(kind == RATIO)
        self.mix.setVisible(kind == MIX)
        for widget in (self.colors, self.boxes["reverse"]):
            widget.setVisible(kind != MIX)
        if tell:
            self.shown.emit()

    def list_isotopes(self, names, first):
        """Offer the isotopes for a ratio. What the user chose stays chosen.

        Args:
            names (list[str]): The isotopes of the image.
            first (str | None): The isotope that is shown.
        """
        if [self.other.itemData(place) for place in range(self.other.count())] == names:
            return
        before = self.other.currentData()
        with QSignalBlocker(self.other):
            self.other.clear()
            for name in names:
                self.other.addItem(Isotope.named(name).superscript, name)
            wanted = before if before in names else next((name for name in names if name != first), first)
            self.other.setCurrentIndex(max(0, self.other.findData(wanted)))

    @property
    def below(self):
        """str | None: The isotope that the signal is divided by; None without a ratio."""
        return self.other.currentData() if self.shows == RATIO else None
