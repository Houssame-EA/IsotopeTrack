"""The window with the images of a laser: import its lines, look at each isotope, copy and save the images."""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import qtawesome as qta
from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.laser.image import build, one_each, same_masses, spread_of
from core.laser.lines import images_of, is_even, row_names
from core.laser.shots import delay_from
from core.model import Isotope
from loading.nu_laser import laser_folders, read_line, read_lines, why_no_lines
from results.figure_builder.core.images import limits
from save_export import laser_project
from tools.theme import theme, view_switch_qss
from ui import icons
from ui.busy_lock import busy
from ui.dialogs.open_data import choose_folders
from ui.laser import saved, share
from ui.laser.facts import FactsCard
from ui.laser.look import PANEL_COLORS, RATIO, Look, LookRow
from ui.laser.panels import MOST_PANELS, ImagePanels
from ui.laser.picture import SmallImage
from ui.laser.profile import ProfilePlot
from ui.laser.shots import ShotsView
from ui.laser.shown import Layer, Shown, amount, written
from ui.progress import each_in_background
from utils.unit import units
from widget.page_window import PageWindow, button, label, make_card
from widget.periodic_table_widget import IsotopeDisplay

_itk_log = logging.getLogger("IsotopeTrack.ui.laser.window")

FILES = f"Laser project (*{laser_project.ENDING})"

COUNTS, SHARE = "Counts/s", "% of total signal"
ONE_EACH, EVERY = "One for each element", "All measured"
"""Which isotopes are shown."""

IMAGE, PROFILE, SHOTS = "Image", "Profile", "Shots"
"""What is in the middle: the pixels, the mean of the lines as curves, or the signal with a mark for each shot."""

MOST_CURVES = 6
"""So many isotopes are shown with their shots."""

PANELS = ("images", "Images"), ("facts", "Lines on the stage"), ("isotopes", "Isotopes")
"""What is around the large image and can be hidden."""

TO_MEASURE = 12
"""So many isotopes are used to measure the time from a shot to its signal."""

MOST_TOLD = 6
"""So many isotopes are listed for the region."""

CLICK = "Click one to see it large, Cmd- or Ctrl-click to see several beside each other"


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
        self.looks, self.typed, self._active = {}, {}, None
        self.path, self.unsaved, self._page_design = None, False, None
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
        self._isotopes_card = self._build_isotopes()
        middle.addWidget(self._isotopes_card, 2)
        body.addLayout(middle, 1)
        self.page.addLayout(body, 1)
        self._around = dict(zip((name for name, _ in PANELS), (self._list_card, self.facts, self._isotopes_card)))
        self.only_figure = False
        hidden = str(_settings().value("laser/hidden", "")).split()
        for name, action in self._panel_actions.items():
            action.setChecked(name not in hidden)
        for keys, action in ((QKeySequence.StandardKey.Save, self.save_project),
                             (QKeySequence.StandardKey.SaveAs, lambda: self.save_project(True)),
                             (QKeySequence.StandardKey.Open, self.open_project)):
            QShortcut(QKeySequence(keys), self).activated.connect(lambda action=action: action())
        units.unitsChanged.connect(self._draw)
        self.apply_theme()
        self._show()

    def _build_list(self):
        card, inside = make_card("Images")
        card.setFixedWidth(220)
        self._list_card = card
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
        row = QHBoxLayout()
        self.open_button = button("Open…", self.open_project, tip="Open a laser project")
        self.keep_button = button("Save project", self.save_project,
                                  tip="Keep all images with their numbers, the colours, the scales and the page of the\n"
                                      "Figure Builder in one file. It opens without the run folders.")
        row.addWidget(self.open_button)
        row.addWidget(self.keep_button, 1)
        inside.addLayout(row)
        return card

    @property
    def isotope(self):
        """str | None: The isotope that is shown large, or that of the panel that was clicked."""
        return self._active if self._active in self.chosen else self.chosen[0] if self.chosen else None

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
        row.addWidget(self._build_panel_button())
        inside.addLayout(row)
        self.look_row = LookRow(self.look)
        self.look_row.shown.connect(self._kind_changed)
        self.look_row.changed.connect(self._look_changed)
        inside.addWidget(self.look_row)
        self.large, self.profile, self.shots = ImagePanels(), ProfilePlot(), ShotsView()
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
        self.large.picked.connect(self._pick)
        row.addWidget(self.status_label, 1)
        self.copy_button = button("Copy", self.copy, tip="Copy what is chosen, then paste it in the Figure Builder, in\n"
                                                         "PowerPoint, Word or anywhere else")
        self.builder_button = button("Open in Figure Builder", self.open_in_figure_builder,
                                     tip="Put what is chosen on a page, to change the texts and the layout")
        self.save_button = button("Save…", self.save, tip="As PNG, SVG, PDF or EPS, or the numbers as CSV")
        for one in (self.copy_button, self.builder_button, self.save_button):
            row.addWidget(one)
        inside.addLayout(row)
        self._below = self.status_label, self.copy_button, self.builder_button, self.save_button
        self.progress_bar = QProgressBar(self)
        self.progress_bar.hide()
        return card

    def _build_panel_button(self):
        """The button that leaves only the figure, with a menu for each panel around it."""
        self.panel_button = QToolButton()
        self.panel_button.setObjectName("panelButton")
        self.panel_button.setCheckable(True)
        self.panel_button.setFixedHeight(30)
        self.panel_button.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.panel_button.setToolTip("Show only the figure; click again or press Esc to go back.\nThe arrow hides single panels.")
        self.panel_button.clicked.connect(self.show_only_figure)
        menu, self._panel_actions = QMenu(self.panel_button), {}
        for name, text in PANELS:
            action = QAction(text, menu, checkable=True, checked=True)
            action.toggled.connect(lambda _on: self._panels_chosen())
            menu.addAction(action)
            self._panel_actions[name] = action
        self.panel_button.setMenu(menu)
        return self.panel_button

    def _panels_chosen(self):
        """Show the panels that are chosen in the menu, and keep that for the next start."""
        _settings().setValue("laser/hidden", " ".join(name for name, one in self._panel_actions.items() if not one.isChecked()))
        self.show_only_figure(False)

    def show_only_figure(self, only):
        """Hide everything around the figure, or show it again.

        Args:
            only (bool): Whether only the figure stays, with its name and the switches.
        """
        self.only_figure = only
        self.panel_button.setChecked(only)
        for name, card in self._around.items():
            card.setVisible(not only and self._panel_actions[name].isChecked())
        for widget in (*self._below, self.page.itemAt(0).widget()):
            widget.setVisible(not only)
        self.look_row.setVisible(not only and self.middle.currentWidget() is not self.shots)

    def keyPressEvent(self, event):
        """Esc shows everything again before it closes the window."""
        if event.key() == Qt.Key.Key_Escape and self.only_figure:
            self.show_only_figure(False)
        else:
            super().keyPressEvent(event)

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
        facts.scale_typed.connect(self._scale_typed)
        facts.square_chosen.connect(self._draw)
        facts.region_wanted.connect(self.large.set_region)
        facts.delay_typed.connect(self._use_delay)
        facts.delay_from_file.connect(lambda: self._use_delay(None))
        facts.pixel_chosen.connect(self._use_pixel)

    def _build_isotopes(self):
        card, inside = make_card()
        row = QHBoxLayout()
        row.addWidget(label("Isotopes", "cardTitle"))
        row.addWidget(label(CLICK, "cardNote"))
        row.addStretch()
        self.which = QComboBox()
        self.which.addItems([ONE_EACH, EVERY])
        self.which.setToolTip("One for each element: the isotope that a click in the periodic table chooses,\n"
                              "with little interference and a high abundance")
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
            self.panel_button.setIcon(qta.icon(icons.WIDE, color=theme.palette.text_primary))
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
            folders (Iterable[str]): Folders of measurements, or folders with many of them. Those without
                a laser line are left out.
        """
        found, told, without = [], [], {}
        for folder in folders:
            try:
                lines = [line for place in laser_folders(folder) for line in read_lines(place)]
                found += lines
                if not lines:
                    without.setdefault(why_no_lines(folder), []).append(Path(folder).name)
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
            self.unsaved = True
            self._list_images(first)
        if found and without:
            number = sum(map(len, without.values()))
            self.status_label.setText(f"{number} folder{'s' if number > 1 else ''} without a laser line left out.")
        elif without:
            told += [f"{names[0] if len(names) == 1 else f'{len(names)} folders'}: {why}" for why, names in without.items()]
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
            self.unsaved = True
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
            if not self._can_read(rows):
                return
            for row in rows:
                self._delays.pop(row.key, None)
                if delay is not None:
                    self._delays[row.key] = delay
            self._made.pop(_key_of(rows), None)
            self.unsaved = True
            self._open()

    def _can_read(self, rows):
        """Whether the run folders of an image are there; tells the user when they are not."""
        gone = [row.path for row in rows if not Path(row.path).is_dir()]
        if gone:
            QMessageBox.information(self, "Laser lines", f"The run folder is not there any more:\n{gone[0]}\n\n"
                                    "The image stays as it is. For another pixel or delay its lines have to be read again.")
            self._show()
        return not gone

    def _use_pixel(self, single):
        """Work all images out again with a pixel for each shot, or for each spot."""
        number = self.list.currentRow()
        if self.single != single and 0 <= number < len(self.images) and self._can_read(self.images[number][1]):
            self.single = single
            self._made = {key: made for key, made in self._made.items() if not all(Path(path).is_dir() for path, _ in key)}
            self.unsaved = True
            self._open()

    def _show(self):
        """Show what is open, or that there is nothing yet."""
        image = self.image
        for widget in (*self._switches, self.look_row, self.remove_button, self.which, self.keep_button,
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
        if self.image is None:
            return {}
        measured = self.image.isotopes
        return measured if self.which.currentText() == EVERY else one_each(measured, IsotopeDisplay.PREFERRED_ISOTOPES)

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
            self.chosen = [max(self._small, key=self._strength)]
        self._draw()

    def _strength(self, name):
        """How strong the signal of an isotope is; one above the gas blank comes before all others."""
        values = self.image.rate(name)
        return name in self.image.with_signal, float(np.nanmean(values)) if np.isfinite(values).any() else -np.inf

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

    def _layer(self, isotopes, values):
        """An isotope or a ratio with the ends of its colour scale."""
        ends = self.typed.get((" / ".join(isotopes), self._unit_text()), (None, None))
        seen = np.nanpercentile(values, 99.5) if np.isfinite(values).any() else 1.0
        low, top = limits(values, ends[0], rounded_up(seen) if ends[1] is None else ends[1], self.look.log)
        return Layer(isotopes, values, low, top)

    def look_of(self, name):
        """How an isotope is drawn: like all, or with colours of its own when several are shown.

        Args:
            name (str): The isotope.

        Returns:
            Look: The colours; what else is chosen is the same for all.
        """
        if len(self.chosen) < 2 or not self.look.own or name not in self.chosen:
            return self.look
        if name not in self.looks:
            taken = [(look.colors, look.reverse) for one, look in self.looks.items() if one in self.chosen]
            free = [colors for colors in PANEL_COLORS if colors not in taken] or PANEL_COLORS
            self.looks[name] = Look(*free[0])
        own = self.looks[name]
        vars(own).update({**vars(self.look), "colors": own.colors, "reverse": own.reverse})
        return own

    def _shown(self, layers, look=None):
        """An image or curves with these layers."""
        image = self.image
        spacing = image.spacing if is_even(image.rows) else None
        return Shown(layers, self._unit_text(), image.pixel, spacing, row_names(image.rows),
                     bool(spacing) and self.facts.square.isChecked(), Look(**vars(look or self.look)), image.rows[0].is_spot)

    def shown(self, name=None):
        """What the large image shows.

        Args:
            name (str | None): One of the chosen isotopes; None for the active one.

        Returns:
            Shown: The image.
        """
        name, below = name or self.isotope, self.look_row.below
        layer = self._layer([name, below], self.image.ratio(name, below)) if below else self._layer([name], self.values_of(name))
        return self._shown([layer], self.look_of(name))

    def all_shown(self):
        """list[Shown]: An image for each chosen isotope; with the same scale when the user wants that."""
        images = [self.shown(name) for name in self.chosen]
        if len(images) > 1 and self.look.same:
            layers = [image.layers[0] for image in images]
            active = layers[self.chosen.index(self.isotope)]
            low, top = self.typed.get((active.name, images[0].unit), (None, None))
            low = min(layer.low for layer in layers) if low is None else active.low
            top = max(layer.top for layer in layers) if top is None else active.top
            for layer in layers:
                layer.low, layer.top = low, top
        return images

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
            about = ("no signal" if name not in self.image.with_signal else "" if spread is None else f"RSD {spread:.0f} %")
            small.show_image(self._layer([name], values), self.look_of(name), about)
            small.setChecked(name in self.chosen)

    def _draw(self, *_):
        """Draw the image, the profile or the shots, and tell about it."""
        image, view = self.image, self.middle.currentWidget()
        for action in (self.copy_button, self.builder_button, self.save_button):
            action.setEnabled(bool(image and self.chosen))
        if image is None or not self.chosen:
            if image is not None:
                self._show_nothing("No isotope", "No isotope of an element was measured.")
                self.facts.told["Mean"].setText("–")
                self.facts.in_region.clear()
            return
        self.look_row.list_isotopes(list(self._small), self.isotope)
        images, active = self.all_shown(), self.chosen.index(self.isotope)
        shown = images[active]
        self.look_row.show_colors(self.look_of(self.isotope), len(self.chosen) > 1)
        self.facts.show_limits(self.typed.get((shown.layers[0].name, shown.unit), (None, None)))
        self.nothing.hide()
        self.middle.show()
        self.large.show_images(images, active)
        if view is self.profile:
            self.profile.show_layers(self.curves(), self.large.region)
        elif view is self.shots:
            self._draw_shots()
        self._tell(shown, view)
        self._draw_small()

    def _tell(self, shown, view):
        """Write what is shown, and set what can be used for it."""
        first = shown.layers[0]
        spread = spread_of(first.values)
        alone = view is not self.shots and (len(self.chosen) == 1 or view is self.large)
        told = np.isfinite(first.values).any()
        self._name.setText(self._title_of(shown, view))
        self._spread.setText("" if spread is None or not alone else f"pixel variation (RSD) {spread:.0f} %")
        self.facts.told["Mean"].setText(written(np.nanmean(first.values), shown.unit) if told else "–")
        self.facts.square.setEnabled(bool(shown.spacing))
        for side in self.units.values():
            side.setEnabled(self.look_row.shows != RATIO and view is not self.shots)
        self.look_row.setVisible(view is not self.shots and not self.only_figure)
        self._tell_region()
        many = len(self.chosen) if view is self.large else 1
        self.copy_button.setText(f"Copy {many} images" if many > 1 else "Copy")

    def _title_of(self, shown, view):
        """What is shown."""
        if view is self.shots:
            return ", ".join(Isotope.named(name).superscript for name in self.chosen[:MOST_CURVES])
        return self.curves().title if view is self.profile else shown.title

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
        self.shots.show_isotopes({name: image.isotopes[name] for name in self.chosen[:MOST_CURVES]})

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
            besides (bool): Whether the others stay chosen; a chosen one is taken out then.
        """
        if not besides:
            self.chosen, self._active = [name], name
        elif name in self.chosen:
            if len(self.chosen) > 1:
                self.chosen.remove(name)
        elif len(self.chosen) < MOST_PANELS:
            self._active = self.isotope
            self.chosen.append(name)
        self._draw()
        if besides and name not in self.chosen and len(self.chosen) == MOST_PANELS:
            self.status_label.setText(f"At most {MOST_PANELS} isotopes can be beside each other.")

    def _pick(self, number):
        """Make a panel the one whose colours and scale the user changes."""
        if number < len(self.chosen) > 1 and self.chosen[number] != self.isotope:
            self._active = self.chosen[number]
            self._draw()

    def _scale_typed(self):
        """Keep the typed ends of the colour scale for what is shown."""
        shown = self.shown()
        self.typed[(shown.layers[0].name, shown.unit)] = tuple(self.facts.limits)
        self._draw()

    def _kind_changed(self):
        """Show isotopes or ratios."""
        if self.image is not None:
            self._draw()

    def show_unit(self, unit):
        """Show the images in another unit.

        Args:
            unit (str): :data:`COUNTS` or :data:`SHARE`.
        """
        self.unit = unit
        self.units[unit].setChecked(True)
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
            self.builder = share.new_builder(self, self._page_design)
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


    # ── The project ────────────────────────────────────────────────────

    def may_go(self):
        """Offer to save the images before they are gone.

        Returns:
            bool: False when the user wants to keep them open.
        """
        if not self.unsaved or not self.images:
            return True
        button_ = QMessageBox.StandardButton
        over = self if self.isVisible() else self.parentWidget()
        answer = QMessageBox.question(over, "Save laser project?", "The laser images are not saved. Do you want to save them?",
                                      button_.Save | button_.Discard | button_.Cancel, button_.Save)
        return self.save_project() if answer == button_.Save else answer != button_.Cancel

    def save_project(self, other=False):
        """Keep all images and how they are shown in a file.

        Args:
            other (bool): Whether to ask for a file although there is one already.

        Returns:
            bool: Whether it is saved.
        """
        path = self.path
        if not self.images:
            return False
        if path is None or other:
            first = str(path or Path.home() / f"{self.images[0][0]}{laser_project.ENDING}".replace("/", "-"))
            path, _ = QFileDialog.getSaveFileName(self, "Save laser project", first, FILES)
            if not path:
                return False
            path = Path(path)
            path = path if path.suffix == laser_project.ENDING else path.with_name(path.name + laser_project.ENDING)
        made, shown = [self._made.get(_key_of(rows)) for _, rows in self.images], saved.state_of(self)
        try:
            with busy(self, "Saving the laser project"):
                each_in_background(lambda _report: iter([laser_project.save(path, self.images, made, shown)]), lambda _: None)
        except OSError as error:
            _itk_log.exception("Could not save the laser project %s", path)
            QMessageBox.warning(self, "Save laser project", f"It could not be saved: {error}")
            return False
        self._is_kept_in(path)
        self.status_label.setText(f"Saved as {path.name}")
        return True

    def open_project(self, path=None):
        """Show the images of a file instead of those that are open.

        Args:
            path (str | Path | None): The file; None to ask for it.
        """
        if not self.may_go():
            return
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, "Open laser project", str(self.path.parent if self.path else Path.home()), FILES)
        if not path:
            return
        found = []
        try:
            with busy(self, "Opening the laser project"):
                each_in_background(lambda _report: iter([laser_project.load(path)]), found.append)
        except (OSError, ValueError) as error:
            _itk_log.warning("Could not open the laser project %s: %s", path, error)
            QMessageBox.warning(self, "Open laser project", str(error))
            return
        images, made, shown = found[0]
        self.images = images
        self._made = {_key_of(rows): image for (_, rows), image in zip(images, made) if image is not None}
        saved.show_state(self, shown)
        self._is_kept_in(Path(path))

    def _is_kept_in(self, path):
        self.path, self.unsaved = path, False
        self.setWindowTitle(f"Laser images: {path.stem}")


def _key_of(rows):
    """Which image it is: the keys of its lines."""
    return tuple(row.key for row in rows)
