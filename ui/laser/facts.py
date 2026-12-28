"""The card beside the laser image: what is known about its lines, and what the user can set for them."""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
)

from core.laser.lines import is_even
from tools.theme import theme
from ui.laser.picture import StageSketch
from widget.page_window import label, make_card

WIDTH = 270
NO_LIMIT = -1e12
"""The end of the colour scale while the app chooses it."""

FLATTEST = 6.0
"""An image that is longer than this many times its height is stretched, until the user wants its real shape."""

UNUSUAL_MS = 500
"""A longer time from a shot to its signal is worth a word."""

MANY = 1.02
"""So many times the planned shots are worth telling."""

NAMES = ("Lines", "Shots in a line", "Scan speed", "Spectra per pixel", "SRC gas", "Mean")


class FactsCard(QWidget):
    """The lines on the stage, their numbers, the colour scale, the delay, the pixels and the region."""

    scale_typed = Signal()
    """An end of the colour scale was typed."""

    delay_typed = Signal(float)
    """The time from the laser to the signal, in s."""

    delay_from_file = Signal()
    """The time that is in the files is to be used again."""

    pixel_chosen = Signal(bool)
    """True for a pixel for each shot."""

    square_chosen = Signal()
    """The real shape was switched on or off."""

    region_wanted = Signal(bool)
    """The region was switched on or off."""

    def __init__(self, parent=None):
        """Make the card, still without an image."""
        super().__init__(parent)
        self.setFixedWidth(WIDTH)
        card, inside = make_card("Lines on the stage")
        around = QVBoxLayout(self)
        around.setContentsMargins(0, 0, 0, 0)
        around.addWidget(card)
        self.sketch = StageSketch()
        inside.addWidget(self.sketch)
        self.between = label("", "cardNote", wrap=True)
        inside.addWidget(self.between)
        grid = QGridLayout()
        grid.setVerticalSpacing(6)
        self.told = {}
        for number, name in enumerate(NAMES):
            grid.addWidget(label(name, "pageAbout"), number, 0)
            self.told[name] = label("", "cardTitle", wrap=True)
            self.told[name].setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            grid.addWidget(self.told[name], number, 1)
        inside.addLayout(grid)
        self.pixel = QComboBox()
        self.pixel.setToolTip("A pixel is as wide as the spot, or it is a single shot. It is never shorter than a spectrum.")
        self.pixel.addItems(["–", "–"])
        self.pixel.setFixedWidth(152)
        self.pixel.activated.connect(lambda number: self.pixel_chosen.emit(number == 1))
        row = QHBoxLayout()
        row.addWidget(label("Pixel", "pageAbout"))
        row.addStretch()
        row.addWidget(self.pixel)
        inside.addLayout(row)
        self.low, self.top = _fields(inside, "Colour scale", NO_LIMIT, 1e12, 4, "From and to. “auto” is chosen by the app.", 2)
        for end in (self.low, self.top):
            end.setSpecialValueText("auto")
            end.setValue(NO_LIMIT)
            end.editingFinished.connect(self.scale_typed)
        self.delay, = _fields(inside, "Laser to signal delay", 0, 5000, 1,
                              "Time from a shot until its signal is at the detector.\n“Shots” shows whether it is right.")
        self.delay.setSuffix(" ms")
        self.delay.editingFinished.connect(self._delay_typed)
        self._shown_delay = 0.0
        self.about_delay = label("", "cardNote", wrap=True)
        self.about_delay.linkActivated.connect(lambda _link: self.delay_from_file.emit())
        inside.addWidget(self.about_delay)
        row = QHBoxLayout()
        self.square = QCheckBox("Real shape")
        self.square.setToolTip("A µm is as long down as along the lines")
        self.square.toggled.connect(lambda _on: self.square_chosen.emit())
        row.addWidget(self.square)
        self.region = QCheckBox("Region")
        self.region.setToolTip("A frame on the image that you can move and make larger. The mean in it is shown\n"
                               "below, and the profile takes the lines in it.")
        self.region.toggled.connect(self.region_wanted)
        row.addWidget(self.region)
        row.addStretch()
        inside.addLayout(row)
        self.in_region = label("", "cardNote", wrap=True)
        inside.addWidget(self.in_region)
        inside.addStretch()

    def show_image(self, image, single, typed):
        """Tell about another image.

        Args:
            image (LaserImage | None): The image; None for none.
            single (bool): Whether the user wants a pixel for each shot.
            typed (bool): Whether the delay was typed and is not that of the files.
        """
        for widget in (self.low, self.top, self.delay, self.pixel, self.square, self.region):
            widget.setEnabled(image is not None)
        self.sketch.show_rows(image.rows if image else [])
        if image is None:
            for text in (self.between, self.about_delay, self.in_region):
                text.clear()
            for fact in self.told.values():
                fact.setText("–")
            return
        row, even = image.rows[0], is_even(image.rows)
        self.between.setText(_about_lines(image, row, even))
        self.told["Lines"].setText(f"{len(image.rows)}" + (f", {len(image.lost)} not read" if image.lost else ""))
        self.told["Shots in a line"].setText(_range_of([min(found, line.shots) for found, line in zip(image.shots, image.rows)]))
        self.told["Scan speed"].setText("a spot" if row.is_spot else f"{row.speed:g} µm/s" if row.rate else "not known")
        self.told["Spectra per pixel"].setText(f"{image.spectra:.3g}" if np.isfinite(image.spectra) else "–")
        gases = _gases_of(image)
        self.told["SRC gas"].setText("–" if not gases else f"{gases[0]} mL/min" if len(gases) == 1 else "not the same")
        self._show_pixels(image, row, single)
        self._shown_delay = 1000 * float(np.median(image.delays))
        self.delay.setValue(self._shown_delay)
        self.about_delay.setText(_about_delay(image, typed))
        with QSignalBlocker(self.square):
            self.square.setChecked(even and image.net.shape[1] * image.pixel <= FLATTEST * len(image.rows) * image.spacing)

    def _show_pixels(self, image, row, single):
        """Offer a pixel for each spot or shot, with its size."""
        least = max(1, int(np.ceil(image.dwell * row.rate - 1e-6)))
        wide = 1 if row.is_spot else max(least, round(row.spot / row.step))
        for number, (shots, what) in enumerate(((wide, "spot"), (least, "shot"))):
            size = "" if row.is_spot else f"{shots * row.step:g} µm, "
            self.pixel.setItemText(number, f"{size}{shots} shot{'s' if shots > 1 else ''}")
            self.pixel.setItemData(number, f"One pixel for each {what}" if shots == 1 or what == "spot" else
                                   "A spectrum takes longer than one shot", Qt.ItemDataRole.ToolTipRole)
        self.pixel.setCurrentIndex(int(single))
        self.pixel.setEnabled(least < wide)

    def _delay_typed(self):
        if abs(self.delay.value() - self._shown_delay) > 0.05:
            self.delay_typed.emit(self.delay.value() / 1000)

    @property
    def limits(self):
        """list[float | None]: The typed ends of the colour scale; None for one that the app chooses."""
        return [None if end.value() == NO_LIMIT else end.value() for end in (self.low, self.top)]

    def show_limits(self, limits):
        """Show the typed ends of the colour scale of an image.

        Args:
            limits (Iterable[float | None]): As in :attr:`limits`.
        """
        for end, value in zip((self.low, self.top), limits):
            end.setValue(NO_LIMIT if value is None else value)


def _fields(inside, name, low, high, digits, tip, count=1):
    """Add a row with a name and one or more fields for a number."""
    row, made = QHBoxLayout(), []
    row.addWidget(label(name, "pageAbout"))
    row.addStretch()
    for _ in range(count):
        field = QDoubleSpinBox()
        field.setRange(low, high)
        field.setDecimals(digits)
        field.setKeyboardTracking(False)
        field.setToolTip(tip)
        field.setFixedWidth(112 if count == 1 else 74)
        if count > 1:
            field.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
        row.addWidget(field)
        made.append(field)
    inside.addLayout(row)
    return made


def _range_of(numbers):
    low, high = min(numbers), max(numbers)
    return f"{low:,}" if low == high else f"{low:,} to {high:,}"


def _about_lines(image, row, even):
    """How the lines lie, and whether the laser shot more often than planned."""
    if row.is_spot:
        text = "The laser stays at one place. The pixels are its shots."
    elif len(image.rows) < 2:
        text = ""
    elif not even:
        text = "The lines are not at the same distance."
    else:
        gap = image.spacing - row.spot
        text = (f"The spot is {row.spot:g} µm wide and the lines are {image.spacing:g} µm apart"
                + (f": the {gap:g} µm between two lines are not measured." if gap > 0.5 else "."))
    more = [found for found, line in zip(image.shots, image.rows) if found > MANY * line.shots]
    if more:
        text += (f" {len(more)} of the lines {'have' if len(more) > 1 else 'has'} more shots than planned, up to {max(more):,}. "
                 "Only the planned ones are in the image.")
    gases = _gases_of(image)
    if len(gases) > 1:
        text += (f" The SRC gas is not the same for all lines ({', '.join(gases)} mL/min), "
                 "so their signals cannot be compared.")
    return text.strip()


def _gases_of(image):
    """The flows of the gases in the reaction cell, once for each setting."""
    return list(dict.fromkeys(" + ".join(f"{flow:g}" for flow in row.cell_gas) for row in image.rows if row.cell_gas))


def _about_delay(image, typed):
    """Where the delay is from."""
    known = [row.transit for row in image.rows if row.transit is not None]
    if not known:
        return "There is no Transit 1 in the files."
    low, high = 1000 * min(known), 1000 * max(known)
    there = f"{low:g} ms" if low == high else f"{low:g} to {high:g} ms"
    if typed:
        return f"Transit 1 in the file: {there}. <a style='color:{theme.palette.accent}' href='file'>Use it</a>"
    text = "It is Transit 1 in the file" + ("." if low == high else f", {there}.")
    if any(row.changes for row in image.rows):
        text += " The file is set to “Non-uniform”, but Transit 2 is not used here."
    return text if high <= UNUSUAL_MS else (f"{text} That is very long. Each new file copies the last value, "
                                            "so it can be an old mistake.")
