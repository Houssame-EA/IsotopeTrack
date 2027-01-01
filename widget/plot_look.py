"""How the user wants the plots of the main windows to look.

What the user changes in :mod:`widget.plot_settings` is kept for every sample
and isotope, for all plots of the same kind, and for the next start of the app.
Only what was changed is kept; the rest follows the theme and the plot itself.
"""
from __future__ import annotations

import json
import logging
import weakref

import pyqtgraph as pg
from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QColor

from tools.theme import theme
from utils.notation import kind_of_name
from widget.plot_text import SIDES, TextStyle
from widget.windows import widgets_of_app

_itk_log = logging.getLogger("IsotopeTrack.widget.plot_look")

USUAL = {
    "family": "Times New Roman", "size": 20, "title_size": 20, "legend_size": 16, "bold": True, "italic": False,
    "color": None, "background": None, "legend": True,
    "x_grid": False, "y_grid": False, "grid_color": None, "grid_style": "Solid", "grid_strength": 20,
    "title": {}, "axes": {}, "names": {}, "lines": {}, "points": {}, "bars": {}, "hidden": [],
}
"""What a plot looks like until the user changes it. A colour that is None is
that of the theme.

``title`` is by the plot, ``axes`` by the name that an axis has by itself, and
``names``, ``lines``, ``points``, ``bars`` and ``hidden`` are by the part of the
plot, see :meth:`Dressed.part_of`.
"""

LINE_STYLES = {
    "Solid": Qt.PenStyle.SolidLine, "Dash": Qt.PenStyle.DashLine, "Dot": Qt.PenStyle.DotLine,
    "Dash-Dot": Qt.PenStyle.DashDotLine, "Dash-Dot-Dot": Qt.PenStyle.DashDotDotLine,
}

SYMBOLS = {
    "Circle": "o", "Square": "s", "Triangle Up": "t", "Triangle Down": "t1", "Diamond": "d", "Plus": "+",
    "Cross": "x", "Star": "star", "Pentagon": "p", "Hexagon": "h",
}

SAME_LINE = {"Raw Signal {isotope}": "Mass {isotope}"}
"""Lines that look the same: a signal keeps its colour when it is detected."""

_kept = {}
_plots = {}


def redraw_axes():
    """Write the numbers at the axes of every open plot again, after the notation changed."""
    for plot in widgets_of_app(windows_only=False):
        if isinstance(plot, pg.PlotWidget):
            for side in SIDES:
                axis = plot.getPlotItem().getAxis(side)
                axis.picture = None
                axis.update()


def make_trace_pen(color, width, style=Qt.PenStyle.SolidLine):
    """Build a pen for a line of a plot.

    Args:
        color: Any colour of pyqtgraph.
        width (float): Width in pixels of the screen, whatever the zoom.
        style (Qt.PenStyle): Style of the line.

    Returns:
        QPen: The pen.
    """
    pen = pg.mkPen(color, width=width, style=style)
    pen.setCosmetic(True)
    return pen


def name_of(names, value, usual):
    """The name that a table such as :data:`SYMBOLS` has for a value."""
    return next((name for name, other in names.items() if other == value), usual)


def _settings():
    return QSettings("IsotopeTrack", "IsotopeTrack")


def changes_of(kind):
    """What the user changed for the plots of a kind.

    Args:
        kind (str): Such as ``"signal"``.

    Returns:
        dict: Some of :data:`USUAL`, with other values.
    """
    if kind not in _kept:
        try:
            saved = json.loads(_settings().value(f"plot_look/{kind}") or "{}")
            _kept[kind] = {key: value for key, value in saved.items() if type(value) in _types_of(key)}
        except (TypeError, ValueError, AttributeError):
            _itk_log.warning("The saved look of the %s plots cannot be read", kind)
            _kept[kind] = {}
    return _kept[kind]


def _types_of(key):
    """The types that a setting can have, none for one that is not known."""
    if key not in USUAL:
        return ()
    usual = USUAL[key]
    return (str,) if usual is None else (int, float) if type(usual) is int else (type(usual),)


def show_changes(kind, changes):
    """Let all plots of a kind look like this.

    Args:
        kind (str): The kind.
        changes (dict): See :func:`changes_of`.
    """
    _kept[kind] = changes
    for plot in list(_plots.get(kind, ())):
        try:
            plot.wear_look()
        except RuntimeError:
            _plots[kind].discard(plot)


def keep_changes(kind):
    """Keep the look of a kind for the next start of the app."""
    _settings().setValue(f"plot_look/{kind}", json.dumps(_kept.get(kind, {})))


class Dressed:
    """A ``pg.PlotWidget`` that looks as the user wants it, whatever is drawn on it.

    Attributes:
        look_kind (str | None): Plots of the same kind look the same. The look
            of a plot without a kind is its own and is not kept.
        title_kind (str | None): Under which name the title of the user is
            kept, None when the plot writes its own titles.
        usual (dict): What differs from :data:`USUAL` in this plot.
        tick_share (float): Size of the numbers on the axes, as a part of that
            of their names.
    """

    look_kind = None
    title_kind = None
    usual = {}
    tick_share = 1.0
    ticks_away = 10
    axis_names = {}

    def _begin_look(self):
        """Take part in what the user changes, now and later."""
        self._own_changes = {}
        self._axis_names = dict(self.axis_names)
        self._plain_title, self._legend_shown = None, True
        if self.look_kind:
            _plots.setdefault(self.look_kind, weakref.WeakSet()).add(self)
        self._theme_disconnect = theme.connect_theme(self.apply_theme)
        self.destroyed.connect(lambda *_: self._theme_disconnect())

    # ── What it looks like ─────────────────────────────────────────────

    @property
    def changes(self):
        """dict: What the user changed, see :func:`changes_of`."""
        return changes_of(self.look_kind) if self.look_kind else self._own_changes

    @property
    def look(self):
        """dict: Everything in :data:`USUAL`, as this plot has it now."""
        return {**USUAL, **self.usual, **self.changes}

    def change_look(self, changes, keep=False):
        """Look like this from now on.

        Args:
            changes (dict): Everything that differs from what is usual.
            keep (bool): Keep it for the next start of the app too.
        """
        usual = {**USUAL, **self.usual}
        changes = {key: value for key, value in changes.items() if value != usual[key]}
        if self.look_kind is None:
            self._own_changes = changes
            self.wear_look()
            return
        show_changes(self.look_kind, changes)
        if keep:
            keep_changes(self.look_kind)

    def text_style(self, size="size", share=1.0):
        """The style of a text.

        Args:
            size (str): Which size of the look it has.
            share (float): Part of that size.

        Returns:
            TextStyle: The style, in the colour of the theme or of the user.
        """
        look = self.look
        return TextStyle(look["family"], look[size] * share, look["bold"], look["italic"],
                         QColor(look["color"] or theme.palette.plot_fg).name())

    def names_now(self):
        """dict[str, str]: What is open, such as the sample, for names that change with it."""
        return {}

    def pattern_of(self, text):
        """A name with ``{sample}`` and ``{isotope}`` in place of those that are open now."""
        for key, name in self.names_now().items():
            if name:
                text = text.replace(name, f"{{{key}}}")
        return text

    def _written(self, pattern):
        for key, name in self.names_now().items():
            pattern = pattern.replace(f"{{{key}}}", name or "")
        return pattern

    # ── Putting it on ──────────────────────────────────────────────────

    def apply_theme(self, *_):
        """Use the colours of the current theme."""
        try:
            self.wear_look()
        except RuntimeError:
            self._theme_disconnect()

    @property
    def ground(self):
        """str: The colour behind the lines, of the theme or chosen by the user."""
        return self.look["background"] or theme.palette.plot_bg

    def wear_look(self):
        """Look as the user wants, with what is drawn now."""
        look, plot = self.look, self.getPlotItem()
        self.setBackground(self.ground)
        for item in plot.items:
            by_ground = getattr(item, "by_ground", None)
            if by_ground is not None:
                self.set_usual(item, **by_ground(self.ground))
        for side in SIDES:
            self._write_axis(side)
        self._write_title()
        self._draw_grid(look)
        for item in self._parts():
            self._dress(item, look)
        if plot.legend is not None:
            if self._legend_shown != look["legend"]:
                self._legend_shown = look["legend"]
                plot.legend.setVisible(look["legend"])
            self._style_legend(plot.legend)

    def setLabel(self, side, text=None, units=None, **_):
        """Name an axis, in the style of the user and with the name that the user gave it."""
        self._axis_names[side] = text or "", units
        self._write_axis(side)

    def axis_name(self, side):
        """What an axis shows and its unit, as the user wants it.

        Returns:
            tuple[str, str | None]: The two.
        """
        text, units = self._axis_names.get(side, ("", None))
        own = self.look["axes"].get(text)
        return (own["text"], own["units"] or None) if own else (text, units)

    def _write_axis(self, side):
        """Write the name and the numbers of an axis."""
        axis, (text, units) = self.getPlotItem().getAxis(side), self.axis_name(side)
        axis.amount = kind_of_name(" ".join(filter(None, self._axis_names.get(side, ()))))
        style, numbers = self.text_style(), self.text_style(share=self.tick_share)
        axis.setLabel(text, units=units, **style.for_axis())
        axis.setStyle(tickFont=numbers.font(), tickTextOffset=self.ticks_away, tickLength=self.ticks_away)
        axis.setTextPen(QColor(style.color))
        axis.setPen(pg.mkPen(style.color, width=1))

    def _write_title(self):
        own = self.look["title"].get(self.title_kind)
        text = self._written(own) if own else self._plain_title
        if text or self.getPlotItem().titleLabel.isVisible():
            self.getPlotItem().setTitle(text or None, **self.text_style("title_size").for_label())

    def setTitle(self, title=None, **_):
        """Give the plot a title; one that the user gave stays."""
        self._plain_title = title
        self._write_title()

    def _draw_grid(self, look):
        plot = self.getPlotItem()
        plot.showGrid(x=look["x_grid"], y=look["y_grid"], alpha=look["grid_strength"] / 100)
        own = look["grid_color"] or look["grid_style"] != "Solid"
        for side, shown in zip(("bottom", "left"), (look["x_grid"], look["y_grid"])):
            axis = plot.getAxis(side)
            if shown and own:
                axis.setTickPen(pg.mkPen(look["grid_color"] or axis.pen().color(), width=1,
                                         style=LINE_STYLES.get(look["grid_style"], Qt.PenStyle.SolidLine)))
            else:
                axis.setTickPen()

    def _style_legend(self, legend):
        """Give the legend the colours of the plot."""
        style, back = self.text_style("legend_size"), QColor(self.look["background"] or theme.palette.plot_bg)
        legend.setLabelTextSize(f"{style.size:g}pt")
        legend.setLabelTextColor(QColor(style.color))
        for _, label in legend.items:
            label.setText(label.text, **style.for_label())
        legend.updateSize()
        back.setAlpha(215)
        legend.setBrush(pg.mkBrush(back))
        edge = QColor(style.color)
        edge.setAlpha(120)
        legend.setPen(pg.mkPen(edge, width=1))

    # ── Its lines and points ───────────────────────────────────────────

    def _parts(self):
        """The lines and points that have a name."""
        return [item for item in self.getPlotItem().items
                if isinstance(item, (pg.PlotCurveItem, pg.PlotDataItem, pg.ScatterPlotItem))
                and (item.opts.get("name") or getattr(item, "part", None))]

    def part_of(self, item):
        """Under which name the look of a line or of points is kept.

        Args:
            item: The line or the points.

        Returns:
            str: Their name in the legend, with ``{isotope}`` for the open one,
            or what they have as ``part``.
        """
        return getattr(item, "part", None) or self.pattern_of(self._usual_of(item)["name"])

    @staticmethod
    def _usual_of(item):
        """What a line or points look like by themselves."""
        if not hasattr(item, "_usual_look"):
            item._usual_look = {key: item.opts.get(key) for key in ("name", "pen", "brush", "size", "symbol")}
        return item._usual_look

    def set_usual(self, item, **look):
        """Change what a line or points look like by themselves, such as after another theme.

        What is the same already is left alone: it takes long with many points.

        Args:
            item: The line or the points.
            **look: Their ``pen``, ``brush``, ``size`` or ``symbol``.
        """
        self._usual_of(item).update(look)
        if not getattr(item, "_is_dressed", False):
            for key, value in look.items():
                if item.opts.get(key) != value:
                    getattr(item, f"set{key.capitalize()}")(value)

    def _dress(self, item, look):
        """Give a line or points their look and their name."""
        usual, part = self._usual_of(item), self.part_of(item)
        if isinstance(item, pg.ScatterPlotItem):
            own = look["points"].get(part)
            if own:
                color = QColor(own["color"])
                item.setSymbol(SYMBOLS.get(own["symbol"], "o"))
                item.setSize(own["size"])
                item.setBrush(pg.mkBrush(color))
                item.setPen(pg.mkPen(color.darker(120), width=1))
            elif getattr(item, "_is_dressed", False):
                item.setSymbol(usual["symbol"])
                item.setSize(usual["size"])
                item.setBrush(usual["brush"])
                item.setPen(usual["pen"])
        else:
            own = look["lines"].get(SAME_LINE.get(part, part))
            if own:
                item.setPen(make_trace_pen(own["color"], own["width"], LINE_STYLES.get(own["style"])))
            elif getattr(item, "_is_dressed", False):
                item.setPen(usual["pen"])
        item._is_dressed = bool(own)
        self._name_in_legend(item, usual["name"], self._own_name(part, look), part in look["hidden"])

    def _own_name(self, part, look):
        """The name that the user gave a line or points, for the open isotope or for all."""
        names = look["names"]
        own = names.get(f"{part}|{self.names_now().get('isotope') or ''}", names.get(part))
        return self._written(own) if own else None

    def _name_in_legend(self, item, usual, own, hidden):
        """Show or hide an item, and write its name."""
        legend, name = self.getPlotItem().legend, own or usual
        if hidden == item.isVisible():
            item.setVisible(not hidden)
            if legend is not None and name and hidden:
                legend.removeItem(item)
            elif legend is not None and name:
                legend.addItem(item, name)
        if name and name != item.opts.get("name"):
            item.opts["name"] = name
            label = legend and legend.getLabel(item)
            if label:
                label.setText(name)
