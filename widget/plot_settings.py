"""The window in which the user changes how a plot looks: its texts, its grid, its lines and points."""
from __future__ import annotations

import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFontDatabase
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from tools.theme import theme
from widget.page_window import ColorField, PageWindow, button, label, make_card
from widget.plot_look import (
    LINE_STYLES,
    SAME_LINE,
    SYMBOLS,
    USUAL,
    keep_changes,
    name_of,
)
from widget.windows import release_window

PREFERRED = ("Times New Roman", "Arial", "Helvetica", "Helvetica Neue", "Calibri", "Verdana", "Georgia", "Cambria",
             "Palatino", "Garamond", "Book Antiqua", "Courier New", "Consolas", "DejaVu Sans")
"""Fonts that are often used in papers; those that are installed come first in the list."""


def get_system_font_families():
    """The fonts that are installed.

    Returns:
        list[str]: Their names, those of :data:`PREFERRED` first.
    """
    installed = QFontDatabase.families()
    first = [family for family in PREFERRED if family in installed]
    return first + sorted(set(installed) - set(first))


def open_plot_settings(plot, part=None):
    """Open the window for a plot.

    Args:
        plot (widget.plot_look.Dressed): The plot.
        part (str | None): What the user pointed at: ``"title"``, ``"left"``,
            ``"bottom"``, ``"legend"``, ``"background"``, or the name of a
            line or of points.
    """
    dialog = PlotSettingsDialog(plot, plot.window())
    dialog.go_to(part)
    dialog.exec()
    release_window(dialog)


class PlotSettingsDialog(PageWindow):
    """Changes the look of a plot while the user looks at it.

    Attributes:
        parts (dict[str, _PartRow]): The rows of the lines and points, by
            their name in the look.
    """

    def __init__(self, plot, parent=None):
        """Build the window, with the look that the plot has now.

        Args:
            plot (widget.plot_look.Dressed): The plot.
            parent (QWidget | None): The window that it is shown over.
        """
        super().__init__("Plot Settings", "Changes show in the plot right away. They stay when you open another "
                         "sample or isotope, and when you start the app again.", parent)
        self._plot, self._before = plot, dict(plot.changes)
        self._changes = dict(plot.changes)
        self.parts, self._filling = {}, False
        self.resize(660, 780)
        self.setMinimumSize(640, 420)
        inside = QWidget()
        inside.setObjectName("pageInside")
        self._cards = QVBoxLayout(inside)
        self._cards.setContentsMargins(0, 0, 8, 0)
        self._cards.setSpacing(10)
        self._scroll = QScrollArea()
        self._scroll.setObjectName("pageScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setWidget(inside)
        self._build_names()
        self._build_text()
        self._build_back()
        self._build_parts()
        self._cards.addStretch(1)
        self.page.addWidget(self._scroll, 1)
        self.reset_button = button("Back to default", self._reset, tip="Take back everything that you changed here")
        self.add_buttons([self.reset_button],
                         [button("Cancel", self.reject), button("Done", self.accept, "primaryBtn")])
        self._fill()

    # ── The cards ──────────────────────────────────────────────────────

    def _card(self, title):
        card, inside = make_card(title)
        self._cards.addWidget(card)
        return inside

    def _build_names(self):
        """The title and the names of the axes."""
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setColumnStretch(1, 1)
        inside = self._card("Title and axes")
        inside.addLayout(grid)
        self.title = _line("No title", self)
        self.title.setVisible(bool(self._plot.title_kind))
        self.title.textEdited.connect(self._title_changed)
        self.axes = {}
        rows = [("Title", (self.title,))] if self._plot.title_kind else []
        for side, text in (("left", "Vertical axis"), ("bottom", "Horizontal axis")):
            name, unit = _line("No name"), _line("Unit")
            unit.setFixedWidth(90)
            for field in (name, unit):
                field.textEdited.connect(lambda _text, side=side: self._axis_changed(side))
            self.axes[side] = name, unit
            rows.append((text, (name, unit)))
        for row, (text, fields) in enumerate(rows):
            grid.addWidget(QLabel(text), row, 0)
            for column, field in enumerate(fields, 1):
                grid.addWidget(field, row, column, 1, 3 - len(fields))
        if self._plot.title_kind:
            inside.addWidget(label("The name of the sample or of the isotope in a text changes with the plot.",
                                   "cardNote", wrap=True))

    def _build_text(self):
        """Font, sizes and colour of all texts, and the legend."""
        inside = self._card("Text")
        self.family = QComboBox()
        self.family.addItems(get_system_font_families())
        self.family.setMaxVisibleItems(20)
        self.family.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.family.currentTextChanged.connect(lambda text: self._change("family", text))
        self.bold, self.italic = _toggle("B", "Bold"), _toggle("I", "Italic")
        self.bold.setStyleSheet("font-weight: 700;")
        self.italic.setStyleSheet("font-style: italic;")
        for toggle, key in ((self.bold, "bold"), (self.italic, "italic")):
            toggle.toggled.connect(lambda on, key=key: self._change(key, on))
        self.color = _OwnColor("Text Color", lambda color: self._change("color", color))
        inside.addLayout(_row(self.family, self.bold, self.italic, 8, QLabel("Color"), self.color))
        self.sizes = {}
        fields = []
        for key, text in (("size", "Axes"), ("title_size", "Title"), ("legend_size", "Legend")):
            size = QSpinBox()
            size.setRange(6, 72)
            size.setSuffix(" pt")
            size.setFixedWidth(76)
            size.valueChanged.connect(lambda value, key=key: self._change(key, value))
            self.sizes[key] = size
            fields += [QLabel(text), size, 6]
        self.legend = QCheckBox("Show the legend")
        self.legend.toggled.connect(lambda on: self._change("legend", on))
        inside.addLayout(_row(*fields, None, self.legend))

    def _build_back(self):
        """The background and the grid."""
        inside = self._card("Background and grid")
        self.background = _OwnColor("Background Color", lambda color: self._change("background", color))
        self.x_grid, self.y_grid = QCheckBox("Vertical lines"), QCheckBox("Horizontal lines")
        for box, key in ((self.x_grid, "x_grid"), (self.y_grid, "y_grid")):
            box.toggled.connect(lambda on, key=key: self._change(key, on))
        inside.addLayout(_row(QLabel("Background"), self.background, None, self.x_grid, self.y_grid))
        self.grid_color = _OwnColor("Grid Color", lambda color: self._change("grid_color", color))
        self.grid_style = QComboBox()
        self.grid_style.addItems(["Solid", "Dash", "Dot"])
        self.grid_style.currentTextChanged.connect(lambda text: self._change("grid_style", text))
        self.grid_strength = QSlider(Qt.Orientation.Horizontal)
        self.grid_strength.setRange(5, 100)
        self.grid_strength.setMinimumWidth(90)
        self.grid_strength.valueChanged.connect(lambda value: self._change("grid_strength", value))
        self._grid_row = QWidget()
        self._grid_row.setObjectName("pageInside")
        self._grid_row.setLayout(_row(QLabel("Grid"), self.grid_color, self.grid_style, 8, QLabel("Strength"),
                                      self.grid_strength))
        self._grid_row.layout().setContentsMargins(0, 0, 0, 0)
        inside.addWidget(self._grid_row)

    def _build_parts(self):
        """A row for each line and for the points."""
        inside = self._card("Lines and points")
        for item in self._plot._parts():
            part = self._plot.part_of(item)
            if part in self.parts:
                continue
            row = _PartRow(item, part, self)
            self.parts[part] = row
            inside.addWidget(row)
        if not self.parts:
            inside.addWidget(label("Double-click a bar to change its color." if hasattr(self._plot, "set_bar_meta")
                                   else "Nothing is drawn yet.", "cardNote"))

    # ── What it shows ──────────────────────────────────────────────────

    def _fill(self):
        """Show the look that the plot has now."""
        self._filling = True
        look, p = self._plot.look, theme.palette
        self.title.setText(self._plot._written(look["title"].get(self._plot.title_kind, "")))
        for side, (name, unit) in self.axes.items():
            text, units = self._plot.axis_name(side)
            name.setText(text)
            unit.setText(units or "")
        self.family.setCurrentText(look["family"])
        self.bold.setChecked(look["bold"])
        self.italic.setChecked(look["italic"])
        for key, size in self.sizes.items():
            size.setValue(int(look[key]))
        self.color.show_color(look["color"], p.plot_fg)
        self.background.show_color(look["background"], p.plot_bg)
        self.grid_color.show_color(look["grid_color"], look["color"] or p.plot_fg)
        for key in ("x_grid", "y_grid", "legend"):
            getattr(self, key).setChecked(look[key])
        self.grid_style.setCurrentText(look["grid_style"])
        self.grid_strength.setValue(int(look["grid_strength"]))
        for row in self.parts.values():
            row.fill(look)
        self._filling = False
        self._show_state()

    def _show_state(self):
        look = self._plot.look
        self._grid_row.setVisible(look["x_grid"] or look["y_grid"])
        self.reset_button.setEnabled(bool(self._changes))

    def go_to(self, part):
        """Show the place where something is changed.

        Args:
            part (str | None): See :func:`open_plot_settings`.
        """
        fields = {"title": self.title, "legend": self.sizes["legend_size"], "background": self.background,
                  "left": self.axes["left"][0], "bottom": self.axes["bottom"][0]}
        field = self.parts[part].first if part in self.parts else fields.get(part)
        if field is not None:
            field.setFocus(Qt.FocusReason.OtherFocusReason)
            if isinstance(field, QLineEdit):
                field.selectAll()
            self.ensurePolished()
            self.layout().activate()
            self._scroll.ensureWidgetVisible(field, 0, 60)

    # ── What the user changes ──────────────────────────────────────────

    def _change(self, key, value):
        """Give the plot another value of the look."""
        if self._filling:
            return
        usual = {**USUAL, **self._plot.usual}
        self._changes = {name: old for name, old in self._changes.items() if name != key}
        if value != usual[key]:
            self._changes[key] = value
        self._plot.change_look(self._changes)
        self._show_state()

    def change_part(self, key, part, value):
        """Give a line, points or an axis another look.

        Args:
            key (str): Such as ``"lines"``, see :data:`widget.plot_look.USUAL`.
            part (str): Its name.
            value: The look, None for the usual one.
        """
        now = {name: old for name, old in self._plot.look[key].items() if name != part}
        self._change(key, now if value is None else {**now, part: value})

    def _title_changed(self, text):
        self.change_part("title", self._plot.title_kind, self._plot.pattern_of(text.strip()) or None)

    def _axis_changed(self, side):
        """Give an axis another name; its own one again when both fields are empty."""
        usual = self._plot._axis_names.get(side, ("", None))
        text, unit = (field.text().strip() for field in self.axes[side])
        same = (text, unit) in ((usual[0], usual[1] or ""), ("", ""))
        self.change_part("axes", usual[0], None if same else {"text": text, "units": unit})

    def _reset(self):
        """Take back every change."""
        self._changes = {}
        self._plot.change_look({})
        self._fill()

    def accept(self):
        """Keep the look, also for the next start of the app."""
        if self._plot.look_kind:
            keep_changes(self._plot.look_kind)
        super().accept()

    def reject(self):
        """Go back to the look that the plot had before."""
        self._plot.change_look(self._before)
        super().reject()


class _PartRow(QWidget):
    """Colour, width or size, style or symbol, name and visibility of a line or of points."""

    def __init__(self, item, part, dialog):
        super().__init__()
        self.setObjectName("pageInside")
        self._item, self._part, self._dialog = item, part, dialog
        self._points = isinstance(item, pg.ScatterPlotItem)
        self._own_names = not getattr(item, "part", None)
        self._look_part = part if self._points else SAME_LINE.get(part, part)
        self.shown = QCheckBox()
        self.shown.setToolTip("Show it in the plot")
        self.shown.toggled.connect(self._shown_changed)
        self.color = self.first = ColorField(title="Color of the Points" if self._points else "Color of the Line")
        self.color.picked.connect(lambda _color: self._changed())
        self.name = _line("Name in the legend")
        self.name.setEnabled(self._own_names)
        self.name.textEdited.connect(self._name_changed)
        self.size_box = QSpinBox() if self._points else QDoubleSpinBox()
        self.size_box.setRange(*((2, 30) if self._points else (0.5, 10)))
        self.size_box.setSingleStep(1 if self._points else 0.5)
        if not self._points:
            self.size_box.setDecimals(1)
        self.size_box.setSuffix(" px")
        self.size_box.setFixedWidth(82)
        self.size_box.setToolTip("Size of the points" if self._points else "Width of the line")
        self.style_box = QComboBox()
        self.style_box.addItems(list(SYMBOLS if self._points else LINE_STYLES))
        self.style_box.setFixedWidth(126)
        self.size_box.valueChanged.connect(lambda _value: self._changed())
        self.style_box.currentTextChanged.connect(lambda _text: self._changed())
        layout = _row(self.shown, self.color, self.name, self.size_box, self.style_box)
        layout.setContentsMargins(0, 0, 0, 0)
        self.setLayout(layout)
        self._filling = False

    def fill(self, look):
        """Show the look that it has now."""
        self._filling = True
        opts = self._item.opts
        self.shown.setChecked(self._part not in look["hidden"])
        self.name.setText(opts.get("name") or self._part)
        if self._points:
            self.color.show_color(_solid(pg.mkBrush(opts.get("brush")).color()))
            self.size_box.setValue(int(opts.get("size") or 6))
            self.style_box.setCurrentText(name_of(SYMBOLS, opts.get("symbol"), "Circle"))
        else:
            pen = pg.mkPen(opts.get("pen"))
            self.color.show_color(_solid(pen.color()))
            self.size_box.setValue(pen.widthF() or 1.0)
            self.style_box.setCurrentText(name_of(LINE_STYLES, pen.style(), "Solid"))
        self._filling = False

    def _changed(self):
        if self._filling:
            return
        value = {"color": self.color.color, "size" if self._points else "width": self.size_box.value(),
                 "symbol" if self._points else "style": self.style_box.currentText()}
        self._dialog.change_part("points" if self._points else "lines", self._look_part, value)

    def _name_changed(self, text):
        """Keep the name for all isotopes when it has the name of the open one in it, else for this one."""
        plot, text = self._dialog._plot, text.strip()
        isotope = plot.names_now().get("isotope") or ""
        pattern = plot.pattern_of(text)
        everywhere = "{isotope}" in pattern or "{isotope}" not in self._part
        own = f"{self._part}|{isotope}"
        names = {key: name for key, name in plot.look["names"].items() if key not in (own, self._part)}
        if text and pattern != self._part:
            names[self._part if everywhere else own] = pattern
        self._dialog._change("names", names)

    def _shown_changed(self, on):
        if self._filling:
            return
        hidden = [part for part in self._dialog._plot.look["hidden"] if part != self._part]
        self._dialog._change("hidden", hidden if on else [*hidden, self._part])


class _OwnColor(QWidget):
    """A colour that is that of the theme until the user chooses another one."""

    def __init__(self, title, changed):
        super().__init__()
        self.setObjectName("pageInside")
        self._changed, self._usual = changed, "#000000"
        self._field = ColorField(title=title)
        self._field.picked.connect(self._picked)
        self._back = button("As in the theme", self._take_back, "linkBtn")
        layout = _row(self._field, self._back)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.setLayout(layout)
        self.setFocusProxy(self._field)

    def show_color(self, own, usual):
        """Show the colour of the user, or that of the theme when it is None."""
        self._usual = usual
        self._field.show_color(own or usual)
        self._back.setVisible(own is not None)

    def _picked(self, color):
        self._back.show()
        self._changed(color)

    def _take_back(self):
        self.show_color(None, self._usual)
        self._changed(None)


def _solid(color):
    """A colour without its transparency."""
    return QColor(color).name()


def _line(hint, parent=None):
    """A field for a text, with a hint while it is empty."""
    field = QLineEdit(parent)
    field.setPlaceholderText(hint)
    return field


def _toggle(text, tip):
    """A small button that stays pressed."""
    made = QToolButton()
    made.setObjectName("pageToggle")
    made.setText(text)
    made.setToolTip(tip)
    made.setCheckable(True)
    made.setFixedSize(30, 28)
    return made


def _row(*widgets):
    """Widgets next to each other; a number is a gap of so many pixels, None takes the free width."""
    row = QHBoxLayout()
    row.setSpacing(8)
    for widget in widgets:
        if widget is None:
            row.addStretch(1)
        elif isinstance(widget, int):
            row.addSpacing(widget)
        else:
            row.addWidget(widget)
    return row
