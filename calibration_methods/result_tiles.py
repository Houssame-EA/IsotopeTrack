"""The results of a transport rate calculation, as a row of cards."""
from __future__ import annotations

import math

from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from utils.unit import units

LEAST_PLAIN, MOST_PLAIN = 1e-3, 1e6
"""Numbers between these are written without a power of ten."""


def number_text(value, digits=4, kind=None):
    """A number that can be read at once, such as ``"19,320"``, ``"0.2322"`` or ``"1.234e-05"``.

    Args:
        value (float | None): The number.
        digits (int): Digits that count, at least; whole numbers keep all of theirs.
        kind (str | None): What it is, when it follows the decimals and the
            notation of the Settings, see :meth:`utils.unit.ExportUnits.form`.

    Returns:
        str: The number, ``"—"`` when there is none.
    """
    if value is None or not math.isfinite(value):
        return "—"
    if value == 0:
        return "0"
    if not LEAST_PLAIN <= abs(value) < MOST_PLAIN:
        return units.text(value, kind, f".{digits - 1}e")
    return units.text(value, kind, f",.{max(digits - 1 - math.floor(math.log10(abs(value))), 0)}f")


class ResultTiles(QWidget):
    """Cards with a title and a value; the first one is the result that matters.

    Nothing is shown until there is a result.
    """

    def __init__(self, parent=None):
        """Build it, still without cards.

        Args:
            parent (QWidget | None): Parent widget.
        """
        super().__init__(parent)
        self._row = QHBoxLayout(self)
        self._row.setContentsMargins(0, 0, 0, 0)
        self._row.setSpacing(10)
        self._cards = []
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        self.hide()

    def show_results(self, results):
        """Show results instead of those that are there.

        Args:
            results (list[tuple[str, str, str]]): Title, value and unit of
                each; nothing is shown without any.
        """
        while len(self._cards) < len(results):
            self._cards.append(self._new_card(main=not self._cards))
        for number, card in enumerate(self._cards):
            card.setVisible(number < len(results))
            if number < len(results):
                for part, text in zip(card.parts, results[number]):
                    part.setText(text)
        self.setVisible(bool(results))

    def texts(self):
        """What the cards say.

        Returns:
            list[tuple[str, str, str]]: Title, value and unit of each.
        """
        return [tuple(part.text() for part in card.parts) for card in self._cards if not card.isHidden()] \
            if not self.isHidden() else []

    def _new_card(self, main):
        card = QFrame()
        card.setObjectName("resultMain" if main else "resultCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 10, 14, 12)
        layout.setSpacing(3)
        card.parts = title, value, unit = QLabel(), QLabel(), QLabel()
        for part, name in ((title, "resultTitle"), (value, "resultValue"), (unit, "resultUnit")):
            part.setObjectName(name)
        layout.addWidget(title)
        below = QHBoxLayout()
        below.setSpacing(6)
        below.addWidget(value)
        below.addWidget(unit)
        below.addStretch()
        layout.addLayout(below)
        self._row.addWidget(card, 3 if main else 2)
        return card
