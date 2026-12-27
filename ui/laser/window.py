"""The window with the images of a laser: import its lines, look at each isotope, copy and save the images."""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.laser.image import build, same_masses, spread_of
from core.laser.lines import images_of, is_even, row_names
from core.laser.shots import delay_from
from core.model import Isotope
from loading.nu_laser import laser_folders, read_line, read_lines
from results.figure_builder.core.images import limits
from tools.theme import theme, view_switch_qss
from ui.busy_lock import busy
from ui.dialogs.open_data import choose_folders
from ui.laser import share
from ui.laser.facts import FactsCard
from ui.laser.look import MIX, RATIO, Look, LookRow
from ui.laser.mix import MOST
from ui.laser.picture import LargeImage, SmallImage
from ui.laser.profile import ProfilePlot
from ui.laser.shots import ShotsView
from ui.laser.shown import Layer, Shown, amount, written
from ui.progress import each_in_background
from utils.unit import units
from widget.page_window import PageWindow, button, label, make_card

_itk_log = logging.getLogger("IsotopeTrack.ui.laser.window")

COUNTS, SHARE = "Counts/s", "% of total signal"
WITH_SIGNAL, ONE_EACH, EVERY = "With a signal", "One for each element", "All measured"
"""Which isotopes are shown."""

IMAGE, PROFILE, SHOTS = "Image", "Profile", "Shots"
"""What is in the middle: the pixels, the mean of the lines as curves, or the signal with a mark for each shot."""

FIRST_MIX = 3
"""A mix begins with so many elements."""

TO_MEASURE = 12
"""So many isotopes are used to measure the time from a shot to its signal."""

MOST_TOLD = 6
"""So many isotopes are listed for the region."""

CLICK, CLICK_MIX = ("Click one to see it large, Cmd- or Ctrl-click for several",
                    f"Click to put one in the mix or to take it out, {MOST} at most")


def _settings():
    return QSettings("IsotopeTrack", "IsotopeTrack")


def rounded_up(value):
    """The next round number above a value, for the top of the colour scale."""
    if not value or not np.isfinite(value) or value <= 0:
        return 1.0
    power = 10.0 ** np.floor(np.log10(value))
    return float(next(step for step in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10) if step * power >= value * 0.999) * power)


class LaserWindow(PageWindow):
    """Shows the images of the laser lines that the user imported."""

    def __init__(self, parent=None):
        """Build the window, still without images.

        Args:
            parent (QWidget | None): Parent widget.
        """
        super().__init__("Laser images", "", parent)
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        self.resize(1360, 900)
        self.images, self._made, self._small = [], {}, {}
        self.chosen, self.unit = [], COUNTS
        self.look, self.builder = Look.saved(_settings()), None
        self._delays, self.single, self._read = {}, False, None
        body = QHBoxLayout()
        body.setSpacing(12)
        body.addWidget(self._build_list())
        middle = QVBoxLayout()
        middle.setSpacing(12)
        top = QHBoxLayout()
        top.setSpacing(12)
        top.addWidget(self._build_image(), 1)
        self.facts = FactsCard()
        self._connect_facts()
        top.addWidget(self.facts)
        middle.addLayout(top, 3)
        middle.addWidget(self._build_isotopes(), 2)
        body.addLayout(middle, 1)
        self.page.addLayout(body, 1)
        units.unitsChanged.connect(self._draw)
        self.apply_theme()
        self._show()

    def _build_list(self):
        card, inside = make_card("Images")
        card.setFixedWidth(220)
        self.list = QListWidget()
        self.list.setFrameShape(QFrame.Shape.NoFrame)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.currentRowChanged.connect(lambda _row: self._open())
        inside.addWidget(self.list, 1)
        self.import_button = button("Import laser lines…", self.choose_folders, "primaryBtn",
                                    "Choose one or more run folders with a laser.info file")
        inside.addWidget(self.import_button)
        self.remove_button = button("Remove image", self.remove, tip="Take the image out of the list. No file is changed.")
        inside.addWidget(self.remove_button)
        return card

    @property
    def isotope(self):
        """str | None: The isotope that is shown large."""
        return self.chosen[0] if self.chosen else None

    def _build_image(self):
        card, inside = make_card()
        row = QHBoxLayout()
        self._name = label("", "pageTitle")
        self._spread = label("", "pageAbout")
        row.addWidget(self._name)
        row.addSpacing(8)
        row.addWidget(self._spread)
        row.addStretch()
        self._switches = []
        self.views = self._add_switch(row, self.show_view, (
            (IMAGE, "Every pixel of the lines"),
            (PROFILE, "Mean of the lines, or of the region, as a curve for each chosen isotope"),
            (SHOTS, "Signal over the time with a mark for each shot of the laser, and the mean of all shots")))
        self.units = self._add_switch(row, self.show_unit, (
            (COUNTS, "Signal without the gas blank"),
            (SHARE, "Part of the signal of all isotopes that have one. It takes away how much\n"
                    "material the laser took, which can change along a line.")))
        inside.addLayout(row)
        self.look_row = LookRow(self.look)
        self.look_row.shown.connect(self._draw)
        self.look_row.changed.connect(self._look_changed)
        inside.addWidget(self.look_row)
        self.large, self.profile, self.shots = LargeImage(), ProfilePlot(), ShotsView()
        self.shots.line_chosen.connect(self._draw)
        self.shots.delay_chosen.connect(self._use_delay)
        self.middle = QStackedWidget()
        self.middle.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        for view in (self.large, self.profile, self.shots):
            self.middle.addWidget(view)
        inside.addWidget(self.middle, 1)
        self.nothing = label("", "cardNote", wrap=True)
        self.nothing.setAlignment(Qt.AlignmentFlag.AlignCenter)
        inside.addWidget(self.nothing, 1)
        row = QHBoxLayout()
        self.status_label = label("", "cardNote")
        self.large.pointed.connect(self.status_label.setText)
        self.large.region_changed.connect(self._region_moved)
        row.addWidget(self.status_label, 1)
        self.copy_button = button("Copy", self.copy, tip="Copy what is chosen, then paste it in the Figure Builder, in\n"
                                                         "PowerPoint, Word or anywhere else")
        self.builder_button = button("Open in Figure Builder", self.open_in_figure_builder,
                                     tip="Put what is chosen on a page, to change the texts and the layout")
        self.save_button = button("Save…", self.save, tip="As PNG, SVG, PDF or EPS, or the numbers as CSV")
        for one in (self.copy_button, self.builder_button, self.save_button):
            row.addWidget(one)
        inside.addLayout(row)
        self.progress_bar = QProgressBar(self)
        self.progress_bar.hide()
        return card

    def _add_switch(self, row, choose, sides):
        """Add a switch with two or more sides to a row; the first one is on."""
        switch = QFrame()
        switch.setObjectName("viewSwitch")
        switch.setFixedHeight(30)
        inside = QHBoxLayout(switch)
        inside.setContentsMargins(2, 2, 2, 2)
        inside.setSpacing(2)
        group, made = QButtonGroup(switch), {}
        for name, tip in sides:
            side = QPushButton(name)
            side.setToolTip(tip)
            side.setCheckable(True)
            side.setAutoDefault(False)
            side.setFixedHeight(24)
            side.setChecked(not made)
            side.clicked.connect(lambda _checked=False, name=name: choose(name))
            group.addButton(side)
            inside.addWidget(side)
            made[name] = side
        row.addWidget(switch)
        self._switches.append(switch)
        return made

    def _connect_facts(self):
        """Do what the user sets in the card beside the image."""
        facts = self.facts
        facts.scale_typed.connect(self._draw)
        facts.square_chosen.connect(self._draw)
        facts.region_wanted.connect(self.large.set_region)
        facts.delay_typed.connect(self._use_delay)
        facts.delay_from_file.connect(lambda: self._use_delay(None))
        facts.pixel_chosen.connect(self._use_pixel)

    def _build_isotopes(self):
        card, inside = make_card()
        row = QHBoxLayout()
        row.addWidget(label("Isotopes", "cardTitle"))
        self._how = label(CLICK, "cardNote")
        row.addWidget(self._how)
        row.addStretch()
        self.which = QComboBox()
        self.which.addItems([WITH_SIGNAL, ONE_EACH, EVERY])
        self.which.currentIndexChanged.connect(lambda _index: self._list_isotopes())
        row.addWidget(self.which)
        inside.addLayout(row)
        self._scroll = QScrollArea()
        self._scroll.setObjectName("pageScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        page = QWidget()
        page.setObjectName("pageInside")
        self._grid = QGridLayout(page)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(8)
        self._scroll.setWidget(page)
        inside.addWidget(self._scroll, 1)
        return card

    def apply_theme(self, *_):
        """Use the colours of the current theme."""
        super().apply_theme()
        if hasattr(self, "which"):
            for switch in self._switches:
                switch.setStyleSheet(view_switch_qss(theme.palette))
            self.list.setStyleSheet(
                f"QListWidget {{ background: transparent; color: {theme.palette.text_primary}; outline: none; }}"
                f"QListWidget::item {{ padding: 6px 8px; border-radius: 5px; }}"
                f"QListWidget::item:selected {{ background: {theme.palette.accent}; color: {theme.palette.text_inverse}; }}")
            self.large.apply_theme()
            self.profile.apply_theme()
            self.shots.apply_theme()
            self._draw_small()

    def choose_folders(self):
        """Let the user choose run folders, and add their images."""
        folders = choose_folders(self)
        if folders:
            self.add_runs(folders)

    def add_runs(self, folders):
        """Add the images of run folders.

        Args:
            folders (Iterable[str]): Folders of measurements, with their ``laser.info``.
        """
        found, told = [], []
        for folder in folders:
            try:
                places = laser_folders(folder)
                found += [line for place in places for line in read_lines(place)]
                if not places:
                    told.append(f"{Path(folder).name}: there is no laser.info in it")
            except (OSError, ValueError, KeyError) as error:
                _itk_log.exception("Could not read the laser lines of %s", folder)
                told.append(f"{Path(folder).name}: {error}")
        have = {row.key for _, rows in self.images for row in rows}
        old = [row for _, rows in self.images for row in rows]
        new = [line for line in found if line.key not in have]
        if new:
            before = {_key_of(rows) for _, rows in self.images}
            self.images = images_of(old + new)
            now = {_key_of(rows) for _, rows in self.images}
            self._made = {key: made for key, made in self._made.items() if key in now}
            first = next(number for number, (_, rows) in enumerate(self.images)
                         if _key_of(rows) not in before)
            self._list_images(first)
        if told:
            QMessageBox.information(self, "Laser lines", "\n".join(told))

    def _list_images(self, chosen):
        self.list.blockSignals(True)
        self.list.clear()
        for name, rows in self.images:
            item = QListWidgetItem(f"{name}  ({len(rows)})")
            item.setToolTip(f"{name}\n{len(rows)} line{'s' if len(rows) > 1 else ''}, {rows[0].run}")
            self.list.addItem(item)
        self.list.setCurrentRow(min(chosen, self.list.count() - 1))
        self.list.blockSignals(False)
        self._open()

    def remove(self):
        """Take the open image out of the list."""
        number = self.list.currentRow()
        if 0 <= number < len(self.images):
            _, rows = self.images.pop(number)
            self._made.pop(_key_of(rows), None)
            for row in rows:
                self._delays.pop(row.key, None)
            self._list_images(number)

    @property
    def image(self):
        """LaserImage | None: The image that is open."""
        number = self.list.currentRow()
        if not 0 <= number < len(self.images):
            return None
        return self._made.get(_key_of(self.images[number][1]))

    @property
    def delay(self):
        """float | None: The time from a shot to its signal that was chosen for the open image, in s."""
        number = self.list.currentRow()
        rows = self.images[number][1] if 0 <= number < len(self.images) else ()
        return next((self._delays[row.key] for row in rows if row.key in self._delays), None)

    def _open(self):
        """Read the lines of the chosen image, when that was not done yet, and show it."""
        number = self.list.currentRow()
        if 0 <= number < len(self.images) and self.image is None:
            name, rows = self.images[number]
            delay, single = self.delay, self.single
            try:
                with busy(self, "Reading the laser lines"):
                    def take(step):
                        if isinstance(step, int):
                            self.status_label.setText(f"Line {step} of {len(rows)}")
                            self.progress_bar.setValue(round(100 * step / len(rows)))
                        else:
                            self._made[_key_of(rows)] = step

                    each_in_background(lambda _report: build(name, rows, read_line, delay, single), take)
            except ValueError as error:
                QMessageBox.warning(self, "Laser lines", f"{name}: {error}")
            self.status_label.clear()
        self._show()

    def _use_delay(self, delay):
        """Work the open image out again with another time from a shot to its signal.

        The other images keep theirs, because the time depends on the gas flows of a measurement.

        Args:
            delay (float | None): In s; None for the one in the files.
        """
        number = self.list.currentRow()
        if 0 <= number < len(self.images) and self.delay != delay:
            rows = self.images[number][1]
            for row in rows:
                self._delays.pop(row.key, None)
                if delay is not None:
                    self._delays[row.key] = delay
            self._made.pop(_key_of(rows), None)
            self._open()

    def _use_pixel(self, single):
        """Work all images out again with a pixel for each shot, or for each spot."""
        if self.single != single:
            self.single = single
            self._made.clear()
            self._open()

    def _show(self):
        """Show what is open, or that there is nothing yet."""
        image = self.image
        for widget in (*self._switches, self.look_row, self.remove_button, self.which,
                       self.copy_button, self.builder_button, self.save_button):
            widget.setEnabled(image is not None)
        self.facts.show_image(image, self.single, self.delay is not None)
        if image is None:
            self._show_nothing("No image yet", "Import the run folders of the laser.")
        else:
            self.shots.list_lines(row_names(image.rows), self._line_of_shots(image))
        self._list_isotopes()

    def _show_nothing(self, name, why):
        """Tell in the place of the picture why there is none."""
        self._name.setText(name)
        self._spread.clear()
        self.nothing.setText(why)
        self.middle.hide()
        self.nothing.show()

    def _line_of_shots(self, image):
        """The line that the shots are shown for: the one that is read already, or the one with most shots."""
        keys = [row.key for row in image.rows]
        if self._read is not None and self._read[0] in keys:
            return keys.index(self._read[0])
        return int(np.argmax([min(found, row.shots) for found, row in zip(image.shots, image.rows)]))

    def _places(self):
        """dict[str, int]: The isotopes that are shown, and the place of their mass."""
        image, which = self.image, self.which.currentText()
        if image is None:
            return {}
        if which != ONE_EACH:
            return image.isotopes if which == EVERY else image.with_signal
        best = {}
        for name, place in image.with_signal.items():
            element, rate = Isotope.named(name).element, np.nanmean(image.rate(name))
            if element not in best or rate > best[element][0]:
                best[element] = rate, name, place
        return {name: place for _, name, place in best.values()}

    def _list_isotopes(self):
        """Give every isotope that is shown its small image."""
        while self._grid.count():
            gone = self._grid.takeAt(0).widget()
            gone.hide()
            gone.deleteLater()
        self._small = {}
        for name in self._places():
            small = SmallImage(Isotope.named(name).superscript)
            small.picked.connect(lambda besides, name=name: self.show_isotope(name, besides))
            self._small[name] = small
        self._arrange()
        self.chosen = [name for name in self.chosen if name in self._small]
        if self._small and not self.chosen:
            self.chosen = self._strongest(1)
        self._draw_small()
        self._draw()

    def _strongest(self, count, besides=()):
        """The isotopes with the highest signal, each of another element."""
        found, taken = [], {Isotope.named(name).element for name in besides}
        for name in sorted(self._small, key=lambda name: -np.nan_to_num(np.nanmean(self.image.rate(name)))):
            element = Isotope.named(name).element
            if element not in taken and len(found) < count:
                found.append(name)
                taken.add(element)
        return found

    def _arrange(self):
        """Put the small images in as many columns as there is room for."""
        columns = max(1, self._scroll.viewport().width() // 184)
        for number, small in enumerate(self._small.values()):
            self._grid.addWidget(small, number // columns, number % columns)
        for column in range(self._grid.columnCount()):
            self._grid.setColumnStretch(column, int(column < columns))
        self._grid.setRowStretch(self._grid.rowCount(), 1)

    def resizeEvent(self, event):
        """Use the new room for the small images."""
        super().resizeEvent(event)
        if self._small:
            self._arrange()

    def values_of(self, name):
        """The values of an isotope in the unit that is chosen.

        Args:
            name (str): The isotope.

        Returns:
            np.ndarray: Row and pixel.
        """
        return self.image.rate(name) if self.unit == COUNTS else self.image.share(name)

    def _unit_text(self):
        """The unit of the values, as it stands behind a number."""
        return "" if self.look_row.shows == RATIO else "counts/s" if self.unit == COUNTS else "% of total"

    def _layer(self, isotopes, values, color="", typed=False):
        """An isotope or a ratio with the ends of its colour scale."""
        ends = self.facts.limits if typed else [None, None]
        seen = np.nanpercentile(values, 99.5) if np.isfinite(values).any() else 1.0
        low, top = limits(values, ends[0], rounded_up(seen) if ends[1] is None else ends[1], self.look.log)
        return Layer(isotopes, values, low, top, color)

    def _shown(self, layers):
        """An image with these layers."""
        image = self.image
        spacing = image.spacing if is_even(image.rows) else None
        return Shown(layers, self._unit_text(), image.pixel, spacing, row_names(image.rows),
                     bool(spacing) and self.facts.square.isChecked(), Look(**vars(self.look)), image.rows[0].is_spot)

    def shown(self, name=None):
        """What the large image shows.

        Args:
            name (str | None): The first isotope; None for the one that is chosen.

        Returns:
            Shown: The image.
        """
        name, below = name or self.isotope, self.look_row.below
        if below:
            return self._shown([self._layer([name, below], self.image.ratio(name, below), typed=True)])
        if self.look_row.shows == MIX:
            return self._shown([self._layer([one], self.values_of(one), color)
                                for one, color in self.look_row.mix.colors.items()])
        return self._shown([self._layer([name], self.values_of(name), typed=True)])

    def all_shown(self):
        """list[Shown]: An image for each chosen isotope; a single one for a mix."""
        if self.look_row.shows == MIX:
            return [self.shown()]
        return [self.shown(name) for name in self.chosen]

    def curves(self):
        """Shown: The chosen isotopes together, for the profile."""
        return self._shown([layer for shown in self.all_shown() for layer in shown.layers])

    def _draw_small(self):
        """Draw the small images again."""
        if self.image is None:
            return
        for name, small in self._small.items():
            values = self.values_of(name)
            spread = spread_of(values)
            small.show_image(self._layer([name], values), self.look, "" if spread is None else f"RSD {spread:.0f} %")
            small.setChecked(name in self.chosen)

    def _draw(self, *_):
        """Draw the image, the profile or the shots, and tell about it."""
        image, view, kind = self.image, self.middle.currentWidget(), self.look_row.shows
        for action in (self.copy_button, self.builder_button, self.save_button):
            action.setEnabled(bool(image and self.chosen))
        self._how.setText(CLICK_MIX if kind == MIX else CLICK)
        if image is None or not self.chosen:
            if image is not None:
                self._show_nothing("No signal", "No isotope is above the gas blank. “All measured” shows them anyway.")
                self.facts.told["Mean"].setText("–")
                self.facts.in_region.clear()
                self._fill_mix()
            return
        self.look_row.list_isotopes(list(self._small), self.isotope)
        self._fill_mix()
        shown = self.shown()
        self.nothing.hide()
        self.middle.show()
        self.large.show_image(shown)
        if view is self.profile:
            self.profile.show_layers(self.curves(), self.large.region)
        elif view is self.shots:
            self._draw_shots()
        self._tell(shown, view)
        for name, small in self._small.items():
            small.setChecked(name in self.chosen)

    def _fill_mix(self):
        """Give the isotopes of a mix their colours; a new mix begins with the strongest elements."""
        if self.look_row.shows != MIX:
            return
        if len(self.chosen) == 1 and not self.look_row.mix.buttons:
            self.chosen += self._strongest(FIRST_MIX - 1, self.chosen)
        self.chosen = self.chosen[:MOST]
        self.look_row.mix.show_isotopes(self.chosen)

    def _tell(self, shown, view):
        """Write what is shown, and set what can be used for it."""
        first, one, kind = shown.layers[0], len(shown.layers) == 1, self.look_row.shows
        spread = spread_of(first.values)
        alone = one and view is not self.shots and (len(self.chosen) == 1 or view is self.large)
        told = one and np.isfinite(first.values).any()
        self._name.setText(self._title_of(shown, view))
        self._spread.setText("" if spread is None or not alone else f"pixel variation (RSD) {spread:.0f} %")
        self.facts.told["Mean"].setText(written(np.nanmean(first.values), shown.unit) if told else "–")
        for end in (self.facts.low, self.facts.top):
            end.setEnabled(one)
        self.facts.square.setEnabled(bool(shown.spacing))
        for side in self.units.values():
            side.setEnabled(kind != RATIO and view is not self.shots)
        self.look_row.setVisible(view is not self.shots)
        self._tell_region()
        many = len(self.chosen) if kind != MIX and view is self.large else 1
        self.copy_button.setText(f"Copy {many} images" if many > 1 else "Copy")

    def _title_of(self, shown, view):
        """What is shown; the isotopes of a mix have their names and colours in the row below."""
        if view is self.shots:
            return ", ".join(Isotope.named(name).superscript for name in self.chosen[:MOST])
        if view is self.profile:
            return self.curves().title
        return f"Mix of {len(shown.layers)}" if shown.layers[0].color else shown.title

    # ── The shots ──────────────────────────────────────────────────────

    def _draw_shots(self):
        """Show the shots of the chosen line; it is read again, because an image keeps only its pixels."""
        image, number = self.image, max(0, self.shots.line.currentIndex())
        row, delay = image.rows[number], image.delays[number]
        if self._read is None or self._read[0] != row.key:
            self._read, found = None, []
            try:
                with busy(self, "Reading the shots"):
                    each_in_background(lambda _report: iter([self._read_shots(image, row)]), found.append)
            except (OSError, ValueError, KeyError, IndexError) as error:
                _itk_log.warning("Could not read the shots of %s: %s", row.name, error)
                QMessageBox.warning(self, "Laser lines", f"{row.name}: {error}")
                self.shots.forget()
                return
            self._read = row.key, *found[0]
        _, signal, measured = self._read
        if self.shots.signal is not signal:
            self.shots.show_signal(signal, delay, measured)
        else:
            self.shots.show_delay(delay)
        self.shots.show_isotopes({name: image.isotopes[name] for name in self.chosen[:MOST]})

    @staticmethod
    def _read_shots(image, row):
        """The signal of a line at the masses of the image, and its time from a shot to the signal."""
        masses, signal = read_line(row)
        signal.counts = same_masses(signal.counts, masses, image.masses)
        return signal, delay_from(signal.counts[:, image.clearest(TO_MEASURE)], signal.dwell, signal.shots)

    # ── The region ─────────────────────────────────────────────────────

    def _region_moved(self):
        """Tell about the region at its new place."""
        if self.image is None or not self.chosen:
            return
        self._tell_region()
        if self.middle.currentWidget() is self.profile:
            self.profile.show_layers(self.curves(), self.large.region)

    def _tell_region(self):
        """Write the mean and the spread in the region, for each chosen isotope."""
        region = self.large.region
        if region is None:
            self.facts.in_region.clear()
            return
        shown, texts = self.curves(), []
        for layer in shown.layers[:MOST_TOLD]:
            seen = layer.values[region]
            seen = seen[np.isfinite(seen)]
            if not seen.size:
                texts.append(f"{layer.title}: no signal measured")
                continue
            spread = spread_of(seen)
            texts.append(f"{layer.title}: {amount(seen.mean(), shown.unit)} ± "
                         f"{written(seen.std(ddof=1) if seen.size > 1 else 0.0, shown.unit)}"
                         + ("" if spread is None else f", RSD {spread:.0f} %"))
        rows, columns = (part.stop - part.start for part in region)
        self.facts.in_region.setText("\n".join([f"{rows} × {columns} pixels, mean ± standard deviation", *texts]))

    # ── What the user chooses ──────────────────────────────────────────

    def show_isotope(self, name, besides=False):
        """Show an isotope large.

        Args:
            name (str): The isotope.
            besides (bool): Whether the others stay chosen, as they always do in a mix; a chosen one is
                taken out then.
        """
        mixes = self.look_row.shows == MIX
        if not besides and not mixes:
            self.chosen = [name]
            self.facts.forget_scale()
        elif name not in self.chosen:
            if not mixes or len(self.chosen) < MOST:
                self.chosen.append(name)
        elif len(self.chosen) > 1:
            self.chosen.remove(name)
        self._draw()

    def show_unit(self, unit):
        """Show the images in another unit.

        Args:
            unit (str): :data:`COUNTS` or :data:`SHARE`.
        """
        self.unit = unit
        self.units[unit].setChecked(True)
        self.facts.forget_scale()
        self._draw_small()
        self._draw()

    def show_view(self, view):
        """Show the pixels, the curves or the shots.

        Args:
            view (str): :data:`IMAGE`, :data:`PROFILE` or :data:`SHOTS`.
        """
        self.views[view].setChecked(True)
        self.middle.setCurrentWidget({IMAGE: self.large, PROFILE: self.profile, SHOTS: self.shots}[view])
        if view != SHOTS:
            self._read = None
            self.shots.forget()
        self._draw()

    def _look_changed(self):
        """Draw in the new colours, and keep them."""
        self.look.save(_settings())
        self._draw_small()
        self._draw()

    # ── Other places ───────────────────────────────────────────────────

    def panels(self):
        """list[dict]: What is chosen, as panels of the Figure Builder."""
        if self.middle.currentWidget() is self.profile:
            return [share.profile_panel(self.curves(), self.large.region)]
        if self.middle.currentWidget() is self.shots:
            return [share.shots_panel(self.shots)]
        return [share.image_panel(shown) for shown in self.all_shown()]

    def copy(self):
        """Copy what is chosen."""
        panels = self.panels()
        share.copy(panels)
        self.status_label.setText(f"{'Image' if len(panels) == 1 else f'{len(panels)} images'} copied. "
                                  "Paste in the Figure Builder or in another program.")

    def open_in_figure_builder(self):
        """Put what is chosen on the page of the Figure Builder that belongs to this window."""
        if self.builder is None:
            self.builder = share.new_builder(self)
        self.builder.add_images(self.panels())
        self.builder.show()
        self.builder.raise_()
        self.builder.activateWindow()

    def save(self):
        """Save what is chosen as a picture, or its numbers."""
        name = f"{self.image.name} {' '.join(self.chosen[:3])}".replace("/", "-").strip()
        view = self.middle.currentWidget()
        if view is self.shots:
            table = share.table_of_shots(self.shots)
        else:
            shown = [self.curves()] if view is self.profile else self.all_shown()
            table = share.table_of(shown, [row.across for row in self.image.rows])
        share.save(self, name, self.panels(), table)


def _key_of(rows):
    """Which image it is: the keys of its lines."""
    return tuple(row.key for row in rows)
