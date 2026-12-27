"""The isotopes that are mixed in one image, each with a colour that the user can change."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QToolButton, QWidget

from core.model import Isotope
from widget.color_picker import pick_color_hex

COLORS = ("#ff0000", "#00ff00", "#0000ff", "#ffff00", "#ff00ff", "#00ffff")
"""The colours of the isotopes, in the order in which they are taken."""

MOST = len(COLORS)


def _dot(color):
    """A round icon in a colour."""
    picture = QPixmap(32, 32)
    picture.fill(QColor(0, 0, 0, 0))
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor(color))
    painter.setPen(QColor(128, 128, 128))
    painter.drawEllipse(3, 3, 26, 26)
    painter.end()
    return QIcon(picture)


class MixRow(QWidget):
    """A button for each isotope; a click changes its colour."""

    changed = Signal()
    """An isotope has another colour."""

    def __init__(self, parent=None):
        """Make the row, still empty."""
        super().__init__(parent)
        self.colors = {}
        self.buttons = {}
        self._row = QHBoxLayout(self)
        self._row.setContentsMargins(0, 0, 0, 0)
        self._row.setSpacing(4)

    def show_isotopes(self, names):
        """Show other isotopes. Those that stay keep their colour.

        Args:
            names (list[str]): At most :data:`MOST` isotopes.
        """
        names = names[:MOST]
        if list(self.buttons) == names:
            return
        kept = {name: self.colors[name] for name in names if name in self.colors}
        free = [color for color in COLORS if color not in kept.values()]
        self.colors = {name: kept[name] if name in kept else free.pop(0) for name in names}
        for gone in self.buttons.values():
            gone.hide()
            gone.deleteLater()
        self.buttons = {}
        for name, color in self.colors.items():
            made = QToolButton()
            made.setText(Isotope.named(name).superscript)
            made.setIcon(_dot(color))
            made.setIconSize(QSize(14, 14))
            made.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            made.setToolTip("Click to change the colour")
            made.clicked.connect(lambda _checked=False, name=name: self.choose_color(name))
            self._row.addWidget(made)
            self.buttons[name] = made

    def choose_color(self, name):
        """Let the user choose the colour of an isotope.

        Args:
            name (str): The isotope.
        """
        color = pick_color_hex(self.colors[name], self, f"Colour of {Isotope.named(name).superscript}")
        if color:
            self.colors[name] = color
            self.buttons[name].setIcon(_dot(color))
            self.changed.emit()
