"""Pies with their labels beside them, for the figures that show shares."""

import math
from dataclasses import dataclass, field

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import ConnectionStyle, Patch
from matplotlib.path import Path
from matplotlib.text import Text

from results.figures.base.export import export_figure
from results.figures.base.fonts import font_of, font_properties
from results.figures.base.grounds import ground_of
from results.figures.base.matplotlib_window import MatplotlibWindow
from results.figures.base.window import file_name

SMALLER = (1, 0.92, 0.85, 0.78, 0.7, 0.62, 0.55)
"""How much smaller the labels are written when they leave too little room for the pie."""

SMALLEST_LABEL = 7
"""The smallest font in points that labels and titles of crowded pies get."""

EVEN_SMALLER = (0.47, 0.4, 0.34)
"""How much smaller labels in a large font can still be written before slices lose theirs."""

ENOUGH = 0.55
"""A pie of this part of the largest possible size is large enough to keep larger labels."""

CROWDED = 0.32
"""Below this part of the largest possible size, the smallest slices lose their label so that the pies stay visible."""

MOST_LABELS = (12, 8, 6, 4, 3, 2, 0)
"""How many slices of a crowded pie keep a label, the first number that leaves enough room."""

CROWDED_HINT = "only the largest slices have a label"
NO_LABELS_HINT = "choose fewer samples to see the shares"

LEGEND_SIZE = 10
"""The largest font in points of that legend."""

MOST_IN_LEGEND = 24
"""How many colours the legend of crowded pies explains."""

WRITTEN = (("\n", " · "), ("  ", " · "), ("\n", "\n"))
"""The ways to write a label: what stands between the name and the numbers, and between the numbers."""


@dataclass
class Slice:
    """A part of a pie.

    Attributes:
        key (str): What it stands for, such as ``"56Fe"``. The place of a label
            that the user moved is kept under this name.
        name (str): What is written for it.
        value (float): How much it is.
        numbers (list[str]): What is written after the name, such as ``["47.0%", "n = 111"]``.
        color (str): Its colour.
        out (float): How far it stands out, as a part of the radius.
    """

    key: str
    name: str
    value: float
    numbers: list
    color: str
    out: float = 0.0


@dataclass
class Pie:
    """A pie of a figure.

    Attributes:
        key (str): What it shows, such as a sample. The places of its labels
            are kept under this name.
        title (str): What stands above it.
        slices (list[Slice]): Its parts, in the direction of the clock.
    """

    key: str
    title: str
    slices: list


@dataclass
class _Label:
    """The label of a slice on the drawing."""

    part: Slice
    angle: float
    artist: object
    placed: tuple = (0.0, 0.0)


@dataclass
class _Drawn:
    """A pie on the drawing."""

    pie: Pie
    axes: object
    title: object
    labels: list = field(default_factory=list)
    every: list = field(default_factory=list)


@dataclass
class _Fit:
    """How the pies fit on the figure; lengths are in pixels.

    Attributes:
        columns (int): How many stand next to each other.
        room (tuple): Width and height for each with its labels.
        radius (float): Their radius.
        smaller (float): How much smaller than chosen the labels are written.
        texts (list): The labels of each pie.
        sizes (list): Width and height of each label.
        places (list): The middle of each label, from the middle of its pie.
        possible (float): The largest radius that there is room for without labels.
    """

    columns: int
    room: tuple
    radius: float
    smaller: float
    texts: list
    sizes: list
    places: list = field(default_factory=list)
    possible: float = 0.0


class PieDrawing:
    """Pies on a figure, all of the same size and as large as their labels allow.

    A label stands beside its slice. Labels of neighbouring slices are moved
    apart, and a line leads from each to its slice. Coordinates are in radii of
    the pie, with the middle of the pie at 0.
    """

    def __init__(self, figure, pies, config, columns=None, group=1):
        """Draw the pies; :meth:`lay_out` gives them their place.

        Args:
            figure (matplotlib.figure.Figure): An empty figure.
            pies (list[Pie]): The pies.
            config (dict): The settings of the figure. The places of moved
                labels are kept in it under ``label_positions``.
            columns (int | None): How many pies stand next to each other, or
                None for the number that gives the largest pies.
            group (int): How many pies belong together and have to stand next
                to each other.
        """
        self._figure, self._config = figure, config
        self._columns = [columns] if columns else range(group, len(pies) + 1, group)
        self._font = font_properties(config)
        self._ink = font_of(config).color
        self._pies, self._own_legend = pies, bool(config.get("legend_show"))
        self._legend = self._add_legend(pies) if self._own_legend else None
        self._drawn = [self._draw(pie) for pie in pies]
        self._sizes, self._crowded = {}, False

    @property
    def is_crowded(self):
        """bool: Whether some slices have no label, because there is no room for all."""
        return any(len(drawn.labels) < len(drawn.every) for drawn in self._drawn)

    @property
    def movable(self):
        """list: What the user can move: the labels of all pies."""
        return [label.artist for drawn in self._drawn for label in drawn.labels]

    def pie_at(self, x, y):
        """The pie at a place of the figure in pixels, or None."""
        return next((drawn.pie for drawn in self._drawn if drawn.axes.bbox.contains(x, y)), None)

    # ── The drawing ────────────────────────────────────────────────────

    def _draw(self, pie):
        """Draw a pie with its title and its labels, still without a place."""
        config = self._config
        axes = self._figure.add_axes((0, 0, 1, 1), label=pie.key)
        drawn = _Drawn(pie, axes, axes.text(0, 1, pie.title, ha="center", va="bottom", color=self._ink,
                                            fontproperties=self._heading()))
        if not sum(part.value for part in pie.slices) > 0:
            axes.text(0.5, 0.5, "No data", transform=axes.transAxes, ha="center", va="center", color="gray",
                      fontproperties=self._font)
            axes.axis("off")
            return drawn
        look = {"linewidth": config.get("edge_width", 1.5), "edgecolor": config.get("edge_color", "#FFFFFF")}
        if config.get("donut"):
            look["width"] = max(0.05, 1 - config.get("donut_hole_size", 0.4))
            axes.text(0, 0, config.get("donut_center_text", ""), ha="center", va="center", color=self._ink,
                      fontproperties=self._font, zorder=11)
        wedges = axes.pie([part.value for part in pie.slices], colors=[part.color for part in pie.slices],
                          explode=[part.out for part in pie.slices], startangle=config.get("start_angle", 90),
                          shadow=config.get("shadow", False), counterclock=False, wedgeprops=look)[0]
        axes.axis("off")
        moved = self._moved(pie)
        for wedge, part in zip(wedges, pie.slices):
            angle = math.radians((wedge.theta1 + wedge.theta2) / 2)
            right = moved.get(part.key, (math.cos(angle),))[0] >= 0
            drawn.every.append(_Label(part, angle, self._write(axes, part, angle, right)))
        drawn.labels = list(drawn.every)
        return drawn

    def _moved(self, pie):
        """The places of the labels of a pie that the user moved, by what their slices stand for."""
        return (self._config.get("label_positions") or {}).get(pie.key) or {}

    def _write(self, axes, part, angle, right):
        """Write the label of a slice, with a line that leads to the middle of its edge."""
        config, tip = self._config, _at(angle, 1 + part.out)
        line = {"arrowstyle": "-", "color": config.get("connection_line_color", "#888888"), "linewidth": 0.8,
                "linestyle": config.get("connection_line_style", "-"), "shrinkA": 0, "shrinkB": 0,
                "connectionstyle": _Bend(angle), "relpos": (0 if right else 1, 0.5)}
        box = {"boxstyle": "round,pad=0.25", "facecolor": ground_of(config), "alpha": 0.75, "edgecolor": "none"}
        label = axes.annotate(
            part.name, xy=tip, xytext=tip, ha="center", va="center", fontproperties=self._font, color=self._ink,
            zorder=10, annotation_clip=False, bbox=box if config.get("label_bbox", True) else None,
            arrowprops=line if config.get("show_connection_lines", True) else None)
        label.draggable(True)
        return label

    def _add_legend(self, pies, most=None):
        """Explain the colours once for all pies.

        Args:
            pies (list[Pie]): The pies.
            most (int | None): How many colours to explain, those of the largest slices, or None for all.
        """
        entries, largest = {}, {}
        for pie in pies:
            whole = sum(part.value for part in pie.slices) or 1
            for part in pie.slices:
                entries.setdefault(part.key, Patch(facecolor=part.color, label=part.name))
                largest[part.key] = max(largest.get(part.key, 0), part.value / whole)
        if most and len(entries) > most:
            kept = set(sorted(largest, key=lambda key: -largest[key])[:most])
            entries = {key: entry for key, entry in entries.items() if key in kept}
        font = self._font.copy()
        if most:
            font.set_size(min(font.get_size_in_points(), LEGEND_SIZE))
        return self._figure.legend(handles=list(entries.values()), loc=self._legend_place(), prop=font,
                                   labelcolor=self._ink, frameon=False) if entries else None

    def _legend_place(self):
        """Where the legend stands; at the right side when the user leaves it to the figure."""
        chosen = self._config.get("legend_position", "best")
        return {"best": "center right", "center": "lower center"}.get(chosen, chosen)

    def _heading(self):
        """The font of the titles."""
        font = self._font.copy()
        font.set_size(font.get_size_in_points() + 2)
        return font

    # ── The layout ─────────────────────────────────────────────────────

    def lay_out(self):
        """Give every pie its place, and write the labels as large as there is room for.

        With many pies there is no room for the labels of all slices. Then only
        the largest slices keep theirs, and a legend explains the colours.
        """
        whole, count = self._figure.bbox, len(self._drawn)
        best = self._best_fit()
        if best is None:
            return
        area = self._free_room()
        size, radius, gap = self._font.get_size_in_points(), best.radius, self._gap()
        width, height = (area[2] - area[0]) / best.columns, (area[3] - area[1]) / math.ceil(count / best.columns)
        tops = [max([1.04 * radius] + [y + box[1] / 2 for (_, y), box in zip(places, sizes)])
                for places, sizes in zip(best.places, best.sizes)]
        for place, drawn in enumerate(self._drawn):
            row, column = divmod(place, best.columns)
            drawn.axes.set_position(((area[0] + column * width + gap) / whole.width,
                                     (area[3] - (row + 1) * height + gap) / whole.height,
                                     best.room[0] / whole.width, best.room[1] / whole.height))
            drawn.axes.set(xlim=(-best.room[0] / 2 / radius, best.room[0] / 2 / radius),
                           ylim=(-best.room[1] / 2 / radius, best.room[1] / 2 / radius), aspect="auto")
            drawn.title.set_fontsize(self._title_size(best.room[0]) if self._crowded else self._heading().get_size())
            drawn.title.set_y((max(tops[row * best.columns:(row + 1) * best.columns]) + gap) / radius)
            for label, text, (x, y) in zip(drawn.labels, best.texts[place], best.places[place]):
                label.artist.set(text=text, fontsize=best.smaller * size, multialignment="left" if x > 0 else "right")
                label.artist.xyann = label.placed = (x / radius, y / radius)

    def _best_fit(self):
        """How the pies fit best, with the labels of as many slices as there is room for.

        Returns:
            _Fit | None: None when there is no room for any pie.
        """
        if not self._own_legend and self._legend is not None:
            self._legend.remove()
            self._legend = None
        self._crowded = False
        self._keep_labels(None)
        best = self._largest_fit()
        if best is None or best.radius >= CROWDED * best.possible or len(self._drawn) < 2:
            return best
        self._crowded = True
        if self._legend is None:
            self._legend = self._add_legend(self._pies, MOST_IN_LEGEND)
        for most in MOST_LABELS:
            self._keep_labels(most)
            best = self._largest_fit() or best
            if best.radius >= CROWDED * best.possible:
                break
        return best

    def _largest_fit(self):
        """How the pies fit with the labels they have now, in the best number of columns."""
        area = self._free_room()
        fits = [fit for columns in self._columns if (fit := self._fit(area, columns)) is not None]
        return max(fits, key=lambda fit: fit.radius * fit.smaller, default=None)

    def _title_size(self, room):
        """The font size with which every title fits in a width in pixels, at most the usual one."""
        size = self._heading().get_size_in_points()
        widest = max((self._measure([drawn.pie.title])[0][0] for drawn in self._drawn), default=0)
        usual = widest * size / self._font.get_size_in_points()
        return min(size, size * room / usual) if usual > 0 else size

    def _keep_labels(self, most):
        """Show only the labels of the largest slices of every pie, and those that the user moved.

        Args:
            most (int | None): How many, or None for all.
        """
        for drawn in self._drawn:
            moved = self._moved(drawn.pie)
            ranked = sorted(drawn.every, key=lambda label: -label.part.value)
            kept = {id(label) for label in (ranked if most is None else ranked[:most])}
            drawn.labels = [label for label in drawn.every if id(label) in kept or label.part.key in moved]
            shown = {id(label) for label in drawn.labels}
            for label in drawn.every:
                label.artist.set_visible(id(label) in shown)

    def _gap(self):
        """The room that is left between the pies and around them, in pixels."""
        return 0.4 * self._font.get_size_in_points() * self._figure.dpi / 72

    def _free_room(self):
        """The part of the figure that the legend leaves: left, bottom, right and top in pixels."""
        width, height = self._figure.bbox.width, self._figure.bbox.height
        if self._legend is None:
            return 0, 0, width, height
        box, place = self._legend.get_window_extent(self._figure.canvas.get_renderer()), self._legend_place()
        if "right" in place:
            return 0, 0, box.x0, height
        if "left" in place:
            return box.x1, 0, width, height
        return (0, 0, width, box.y0) if place.startswith("upper") else (0, box.y1, width, height)

    def _fit(self, area, columns):
        """Find how large the pies can be next to each other in a number of columns.

        The labels are written in one line or in several, whatever gives the
        larger pie, and then smaller if that is not enough.

        Args:
            area (tuple): Left, bottom, right and top of the room for all pies, in pixels.
            columns (int): How many pies stand next to each other.

        Returns:
            _Fit | None: The pies, or None when there is no room for any.
        """
        line = 1.7 * self._font.get_size_in_points() * self._figure.dpi / 72
        rows = math.ceil(len(self._drawn) / columns)
        room = ((area[2] - area[0]) / columns - 2 * self._gap(),
                (area[3] - area[1]) / rows - 1.2 * line - 2 * self._gap())
        if min(room) <= 0 or (self._crowded and self._title_size(room[0]) < SMALLEST_LABEL):
            return None
        reach = 1.08 + max((label.part.out for drawn in self._drawn for label in drawn.labels), default=0)
        possible, best = min(room[0] / 2, max(0.7 * room[1] / 2, room[1] / 2 - line)) / reach, None
        size = self._font.get_size_in_points()
        steps = SMALLER + tuple(step for step in EVEN_SMALLER if self._crowded and step * size >= SMALLEST_LABEL)
        for smaller in steps:
            for texts, sizes in self._ways():
                sizes = [size * smaller for size in sizes]
                radius = self._largest(room, sizes, possible)
                if best is None or radius > 1.08 * best.radius:
                    best = _Fit(columns, room, radius, smaller, texts, sizes)
            if best.radius >= ENOUGH * possible:
                break
        best.radius, best.possible = max(best.radius, 0.15 * possible), possible
        best.places = [self._place(drawn, size, best.radius, room)[0] for drawn, size in zip(self._drawn, best.sizes)]
        return best

    def _ways(self):
        """The texts of the labels of every pie and their sizes in pixels, for each way to write them."""
        ways = []
        for after_name, between in WRITTEN:
            texts = [[after_name.join(filter(None, (label.part.name, between.join(label.part.numbers))))
                      for label in drawn.labels] for drawn in self._drawn]
            ways.append((texts, [self._measure(names) for names in texts]))
        return ways

    def _measure(self, texts):
        """Width and height of labels in pixels, as an array with a row for each."""
        renderer, found, dpi = self._figure.canvas.get_renderer(), np.zeros((len(texts), 2)), self._figure.dpi
        around = 0.5 * self._font.get_size_in_points() * dpi / 72
        for place, text in enumerate(texts):
            if (dpi, text) not in self._sizes:
                box = Text(0, 0, text, fontproperties=self._font, figure=self._figure).get_window_extent(renderer)
                self._sizes[dpi, text] = box.width + around, box.height + around
            found[place] = self._sizes[dpi, text]
        return found

    def _largest(self, room, sizes, possible):
        """The largest radius in pixels with which the labels of every pie fit."""
        def fits(radius):
            return all(self._place(drawn, size, radius, room)[1] for drawn, size in zip(self._drawn, sizes))

        if fits(possible):
            return possible
        low, high = 0.0, possible
        for _ in range(8):
            middle = (low + high) / 2
            low, high = (middle, high) if fits(middle) else (low, middle)
        return low

    def _place(self, drawn, sizes, radius, room):
        """Put the labels of a pie beside their slices, one below the other on each side.

        Args:
            drawn (_Drawn): The pie.
            sizes (numpy.ndarray): Width and height of its labels, in pixels.
            radius (float): Radius of the pie, in pixels.
            room (tuple): Width and height for the pie with its labels, in pixels.

        Returns:
            tuple: The middle of each label in pixels, and whether they all fit.
        """
        labels, moved = drawn.labels, self._moved(drawn.pie)
        distance = max(1.0, self._config.get("label_distance", 1.25)) * radius
        places = [tuple(value * radius for value in moved.get(label.part.key, (0, 0))) for label in labels]
        fits = True
        for side in (1, -1):
            mine = sorted((k for k, label in enumerate(labels)
                           if label.part.key not in moved and (math.cos(label.angle) >= 0) == (side > 0)),
                          key=lambda k: -math.sin(labels[k].angle))
            middles, enough = apart([distance * math.sin(labels[k].angle) for k in mine],
                                    [sizes[k][1] for k in mine], -room[1] / 2, room[1] / 2)
            fits = fits and enough
            upper = sum(math.sin(labels[k].angle) >= 0 for k in mine)
            order = list(zip(mine, middles))
            for part in (order[:upper], order[upper:][::-1]):
                lines = []
                for k, middle in part:
                    wide, high = sizes[k]
                    x, y = _at(labels[k].angle, (1 + labels[k].part.out) * radius)
                    edge = (1.04 + labels[k].part.out) * radius + 3
                    nearest = max(0.0, abs(middle) - high / 2)
                    inner = max([math.sqrt(max(0.0, edge ** 2 - nearest ** 2)), distance * abs(x) / radius]
                                + [_widest(line, middle, high) + 4 for line in lines])
                    lines.append(((inner, middle), (abs(x), y)))
                    places[k] = side * (inner + wide / 2), middle
                    fits = fits and inner + wide <= room[0] / 2
        return places, fits

    def keep_moved(self):
        """Keep the places of the labels that the user moved since they were laid out."""
        for drawn in self._drawn:
            for label in drawn.labels:
                if math.dist(label.artist.xyann, label.placed) > 1e-6:
                    label.placed = tuple(map(float, label.artist.xyann))
                    places = self._config.setdefault("label_positions", {})
                    places.setdefault(drawn.pie.key, {})[label.part.key] = label.placed


class _Bend(ConnectionStyle._Base):
    """A line that leaves a slice straight outwards and then goes to its label.

    Args:
        angle (float): The direction of the slice, in radians.
    """

    def __init__(self, angle):
        self._way = np.asarray(_at(angle, 1))

    def connect(self, posA, posB):
        """Draw the line from the label at *posA* to the slice at *posB*."""
        start, end = np.asarray(posA), np.asarray(posB)
        out = min(10.0, 0.4 * math.dist(start, end))
        return Path([start, end + out * self._way, end], [Path.MOVETO, Path.LINETO, Path.LINETO])


def _widest(line, middle, high):
    """How far from the middle of the pie a line gets beside a label at the height *middle*."""
    (x, y), (tip_x, tip_y) = line
    if y == tip_y:
        return 0.0
    ends = [min(1.0, max(0.0, (height - y) / (tip_y - y))) for height in (middle - high / 2, middle + high / 2)]
    return 0.0 if ends[0] == ends[1] else max(x + end * (tip_x - x) for end in ends)


def _at(angle, distance):
    """The point in a direction from the middle of the pie."""
    return distance * math.cos(angle), distance * math.sin(angle)


def apart(aims, heights, low, high):
    """Stack boxes so that none covers another, each as near to its aim as it can be.

    Boxes that would touch are joined to a block around the mean of their aims.

    Args:
        aims (list[float]): Where the middle of each box should be, from top to bottom.
        heights (list[float]): The height of each box.
        low (float): Where the lowest box has to end.
        high (float): Where the highest box has to end.

    Returns:
        tuple: The middle of each box, and whether they fit between *low* and *high*.
    """
    blocks = []
    for aim, height in zip(aims, heights):
        blocks.append([1, aim + height / 2, height])
        while len(blocks) > 1 and blocks[-1][1] > blocks[-2][1] - blocks[-2][2]:
            count, top, tall = blocks.pop()
            before = blocks[-1]
            before[1] = (before[0] * before[1] + count * (top + before[2])) / (before[0] + count)
            before[0] += count
            before[2] += tall
    middles, left = [], iter(heights)
    for count, top, _ in blocks:
        for _ in range(count):
            height = next(left)
            middles.append(top - height / 2)
            top -= height
    edge = high
    for k, height in enumerate(heights):
        middles[k] = min(middles[k], edge - height / 2)
        edge = middles[k] - height / 2
    edge = low
    for k in reversed(range(len(heights))):
        middles[k] = max(middles[k], edge + heights[k] / 2)
        edge = middles[k] + heights[k] / 2
    return middles, sum(heights) <= high - low


class PieWindow(MatplotlibWindow):
    """A figure window with pies, which are drawn with :meth:`_draw_pies`.

    The user can move the labels, and the figure remembers their places.
    """

    MIN_SIZE = (1100, 750)
    RESET_HINT = "Resets dragged label positions to default."

    def _begin(self):
        super()._begin()
        self._pies = None

    def _build(self):
        super()._build()
        self.canvas.mpl_connect("button_release_event", lambda _: self._pies and self._pies.keep_moved())

    def _refresh(self):
        self._pies, self.canvas.own_drag = None, []
        super()._refresh()

    def _draw_pies(self, pies, columns=None, group=1):
        """Draw the pies of the figure.

        Args:
            pies (list[Pie]): The pies.
            columns (int | None): How many stand next to each other, or None to
                make them as large as possible.
            group (int): How many belong together and have to stand next to
                each other.
        """
        self._pies = PieDrawing(self.figure, pies, self.node.config, columns, group)
        self.canvas.own_drag = self._pies.movable

    def _lay_out(self):
        if self._pies is None:
            super()._lay_out()
        else:
            self._pies.lay_out()
            self.canvas.own_drag = self._pies.movable

    def _hint(self):
        """Say that the smallest slices have no label when there are many pies."""
        if self._pies is None or not self._pies.is_crowded:
            return ""
        return CROWDED_HINT if self._pies.movable else NO_LABELS_HINT

    def _reset_layout(self):
        self.node.config["label_positions"] = {}
        super()._reset_layout()

    def _add_pie_export(self, menu, place):
        """Add the export of the pie that was clicked."""
        pie = self._pies and self._pies.pie_at(*self.canvas.mouseEventCoords(place))
        self._add_subplot_export(menu, (lambda: self._export_pie(pie)) if pie else None,
                                 "Right-click directly over a pie to export it individually.")

    def _export_pie(self, pie):
        """Save one pie in a file."""
        width, height = self.figure.get_size_inches()

        def draw():
            figure = Figure(figsize=(min(width, 1.6 * height), height), dpi=self.DPI)
            FigureCanvasAgg(figure)
            PieDrawing(figure, [pie], self.node.config).lay_out()
            return figure

        export_figure(draw, self, f"{self.EXPORT_NAME}_{file_name(pie.title)}", config=self.node.config)
