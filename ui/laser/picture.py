"""The large image with its colour bar, the small images and the sketch of the lines."""
from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QSizePolicy, QWidget

from results.figure_builder.core.images import levels
from tools.theme import theme
from ui.laser.look import color_table
from ui.laser.shown import ACROSS, SHORT_NAMES, kind_of_unit, written
from utils import notation

FONT = "Times New Roman"
NO_SIGNAL = {"light": (207, 214, 221), "dark": (70, 76, 84)}
"""Colour of a pixel that was not measured."""

FEW_ROWS = 4
"""The region takes all lines of an image with less than so many at first."""

ONE_TWO_FIVE = (1, 2, 5)
"""The numbers of each decade at a log scale."""

ROOM = 36
"""The least distance between two numbers at the horizontal axis, in pixels of the screen."""

BESIDE = 24
"""How far the last number may reach over the end of the horizontal axis, in pixels of the screen."""


def colored(layer, look):
    """An image in colours.

    Args:
        layer (ui.laser.shown.Layer): The isotope.
        look (ui.laser.look.Look): The colour map and the scale.

    Returns:
        np.ndarray: Red, green and blue of each pixel, as ``uint8``.
    """
    level = levels(layer.values, layer.low, layer.top, look.log)
    picture = color_table(look.map_name)[(np.nan_to_num(level) * 255).astype(np.uint8)]
    picture[np.isnan(level)] = NO_SIGNAL["dark" if theme.is_dark else "light"]
    return picture


def as_qimage(picture):
    """A picture of :func:`colored` as ``QImage``."""
    height, width, _ = picture.shape
    data = np.ascontiguousarray(picture)
    return QImage(data.tobytes(), width, height, 3 * width, QImage.Format.Format_RGB888).copy()


def log_ticks(low, top):
    """The numbers at a log scale: 1, 2 and 5 of each decade, or the decades alone when there are many."""
    first, last = int(np.floor(np.log10(low))), int(np.ceil(np.log10(top)))
    steps = ONE_TWO_FIVE if last - first <= 3 else (1,)
    return [step * 10.0 ** power for power in range(first, last + 1) for step in steps
            if low * 0.999 <= step * 10.0 ** power <= top * 1.001]


class _Along(pg.AxisItem):
    """The horizontal axis: only as many numbers as there is room for, also in a small panel."""

    def __init__(self):
        super().__init__("bottom")
        self.setStyle(maxTextLevel=0, hideOverlappingLabels=BESIDE)

    def tickSpacing(self, minVal, maxVal, size):
        """Steps of 1, 2 or 5 of a decade, with four short ticks between two numbers."""
        least = abs(maxVal - minVal) * ROOM / max(size, 1)
        if not least > 0:
            return super().tickSpacing(minVal, maxVal, size)
        decade = 10.0 ** np.floor(np.log10(least))
        step = next(part * decade for part in (*ONE_TWO_FIVE, 10) if part * decade >= least * 0.999)
        return [(step, 0), (step / 5, 0)]


class _Pixels(pg.ImageItem):
    """An image of which the colours can go smoothly from pixel to pixel."""

    smooth = False

    def paint(self, painter, *args):
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, self.smooth)
        super().paint(painter, *args)


class LargeImage(pg.GraphicsLayoutWidget):
    """The image with its axes in µm, its colour bar and the region that the user can move."""

    pointed = Signal(str)
    """What is under the mouse."""

    region_changed = Signal()
    """The region is somewhere else, or it came or went."""

    clicked = Signal()
    """The user clicked on it."""

    def __init__(self, parent=None):
        """Make the plot, still empty."""
        super().__init__(parent)
        self._shown, self._wanted, self._place, self.is_active = None, False, {}, False
        self._other = None
        self._plot = self.addPlot(row=0, col=0, axisItems={"bottom": _Along()})
        self._plot.setMenuEnabled(False)
        self._plot.hideButtons()
        self._plot.invertY(True)
        self._plot.getViewBox().setBackgroundColor(None)
        self._image = _Pixels(axisOrder="row-major")
        self._plot.addItem(self._image)
        self._bar = pg.ColorBarItem(colorMap=pg.ColorMap(None, color_table("inferno")), interactive=False, width=16)
        self.addItem(self._bar, row=0, col=1)
        self.ci.layout.setColumnSpacing(0, BESIDE)
        self._region = pg.RectROI((0, 0), (1, 1), pen=pg.mkPen("#ffffff", width=2), hoverPen=pg.mkPen("#ffd54f", width=2),
                                  handlePen=pg.mkPen("#ffffff", width=2), handleHoverPen=pg.mkPen("#ffd54f", width=2))
        self._region.addScaleHandle((0, 0), (1, 1))
        self._region.setZValue(5)
        self._region.hide()
        self._plot.addItem(self._region, ignoreBounds=True)
        self._region.sigRegionChangeFinished.connect(self._region_moved)
        self.scene().sigMouseMoved.connect(self._point)
        self.scene().sigMouseClicked.connect(lambda _event: self.clicked.emit())
        self.apply_theme()

    def apply_theme(self):
        """Use the colours of the theme, and the font of the figures."""
        p = theme.palette
        self.setBackground(p.plot_bg)
        ink = QColor(p.plot_fg)
        for axis in (*(self._plot.getAxis(side) for side in ("left", "bottom")), self._bar.axis):
            axis.setPen(ink)
            axis.setTextPen(ink)
        if self._shown:
            self.show_image(self._shown, **self._place)

    def follow(self, other):
        """Zoom and move together with another image, unless both have their real shape.

        Args:
            other (LargeImage): The other one.
        """
        self._other = other

    def show_image(self, shown, title="", active=False, left=True, bottom=True):
        """Draw an image.

        Args:
            shown (ui.laser.shown.Shown): What to draw.
            title (str): What stands above it, for one of several panels.
            active (bool): Whether it is the panel whose colours and scale the user changes.
            left (bool): Whether the vertical axis has its name.
            bottom (bool): Whether the horizontal axis has its name.
        """
        before, self._shown = self._shown, shown
        self._place = {"title": title, "active": active, "left": left, "bottom": bottom}
        self.is_active = active
        size = 11 if title else 14
        for axis in (*(self._plot.getAxis(side) for side in ("left", "bottom")), self._bar.axis):
            axis.setStyle(tickFont=QFont(FONT, size), autoExpandTextSpace=True)
        self._bar.axis.setWidth(62 if title else 78)
        self._plot.setTitle(f"<span style='font-family: {FONT}'>{title}</span>" if title else None, size=f"{size + 2}pt",
                            bold=active, color=theme.palette.accent if active else theme.palette.plot_fg)
        self._image.smooth = shown.look.smooth
        self._image.setImage(colored(shown.layers[0], shown.look), autoLevels=False)
        place = QRectF(0, 0, shown.width, shown.height)
        self._image.setRect(place)
        style = {"font-family": FONT, "font-size": f"{size + 1}pt", "color": theme.palette.plot_fg}
        along, across = (SHORT_NAMES.get(name, name) if title else name for name in (shown.along, ACROSS))
        self._plot.setLabel("bottom", along if bottom else "", **style)
        self._plot.setLabel("left", across if shown.spacing and left else "", **style)
        self._plot.getAxis("left").setTicks(None if shown.spacing else [[(row + 0.5, name) for row, name in enumerate(shown.rows)]])
        box = self._plot.getViewBox()
        real = shown.square and bool(shown.spacing)
        if self._other is not None:
            self._plot.setXLink(None if real else self._other._plot)
            self._plot.setYLink(None if real else self._other._plot)
        box.setAspectLocked(real)
        box.setRange(place, padding=0)
        self._show_bar(shown, style)
        if before is None or (before.width, before.height) != (shown.width, shown.height):
            self._place_region()

    def _show_bar(self, shown, style):
        """The colour bar with its numbers."""
        layer, look = shown.layers[0], shown.look
        self._bar.setColorMap(pg.ColorMap(None, color_table(look.map_name)))
        self._bar.setLevels((np.log10(layer.low), np.log10(layer.top)) if look.log else (layer.low, layer.top))
        self._bar.axis.setTicks(self._bar_ticks(layer, look, kind_of_unit(shown.unit)))
        self._bar.axis.setLabel(shown.unit or "ratio", **style)

    @staticmethod
    def _bar_ticks(layer, look, kind):
        """The numbers at the colour bar, None for those of pyqtgraph."""
        powers = kind == "counts" and notation.is_scientific()
        if look.log:
            ticks = log_ticks(layer.low, layer.top)
            texts = notation.tick_texts(ticks, layer.low) if powers else [f"{tick:g}" for tick in ticks]
            return [list(zip(np.log10(ticks), texts))]
        if not powers:
            return None
        ticks = np.linspace(layer.low, layer.top, 5)
        return [list(zip(ticks, notation.tick_texts(ticks, (layer.top - layer.low) / 4)))]

    # ── The region ─────────────────────────────────────────────────────

    def set_region(self, wanted):
        """Show the region, or take it away.

        Args:
            wanted (bool): Whether there is one.
        """
        self._wanted = wanted
        self._region.setVisible(wanted)
        self.region_changed.emit()

    def take_region(self, other, wanted):
        """Put the region where it is in another image, without telling it.

        Args:
            other (LargeImage): An image with the same pixels.
            wanted (bool): Whether it is shown.
        """
        self._wanted = wanted
        self._region.maxBounds = other._region.maxBounds
        place, size = other._region.pos(), other._region.size()
        self._set_region(place.x(), place.y(), size.x(), size.y())
        self._region.setVisible(wanted)

    def _place_region(self):
        """Put the region in the middle of the image; it takes all lines when there are few."""
        shown = self._shown
        few = shown.shape[0] < FEW_ROWS
        self._region.maxBounds = QRectF(0, 0, shown.width, shown.height)
        self._set_region(shown.width / 3, 0 if few else shown.height / 4,
                         shown.width / 3, shown.height if few else shown.height / 2)
        self._snap()

    def place_region(self, rows, columns):
        """Put the region on some pixels.

        Args:
            rows, columns (tuple[int, int]): The first one, and the one after the last.
        """
        line, pixel = self._shown.spacing or 1.0, self._shown.pixel
        self._set_region(columns[0] * pixel, rows[0] * line, (columns[1] - columns[0]) * pixel, (rows[1] - rows[0]) * line)
        self.region_changed.emit()

    def _set_region(self, left, top, width, height):
        self._region.blockSignals(True)
        self._region.setSize((width, height))
        self._region.setPos((left, top))
        self._region.blockSignals(False)

    def _snap(self):
        """Put the edges of the region on those of the pixels that it takes."""
        (rows, columns), line, pixel = self._taken(), self._shown.spacing or 1.0, self._shown.pixel
        self._set_region(columns.start * pixel, rows.start * line,
                         (columns.stop - columns.start) * pixel, (rows.stop - rows.start) * line)

    def _region_moved(self, _region):
        """The user has let the region go."""
        if self._shown is not None:
            self._snap()
        self.region_changed.emit()

    @property
    def region(self):
        """tuple[slice, slice] | None: Rows and pixels in the region; None without one."""
        return self._taken() if self._wanted and self._shown is not None else None

    def _taken(self):
        shown, parts = self._shown, []
        for start, size, step, count in (
                (self._region.pos().y(), self._region.size().y(), shown.spacing or 1.0, shown.shape[0]),
                (self._region.pos().x(), self._region.size().x(), shown.pixel, shown.shape[1])):
            first, last = (int(np.floor(edge / step + 0.5)) for edge in (start, start + size))
            first = min(max(0, first), count - 1)
            parts.append(slice(first, min(max(first + 1, last), count)))
        return tuple(parts)

    def _point(self, place):
        """Tell the value of the pixel under the mouse."""
        shown = self._shown
        if not shown or not self._plot.sceneBoundingRect().contains(place):
            self.pointed.emit("")
            return
        point = self._plot.getViewBox().mapSceneToView(place)
        row, column = int(np.floor(point.y() / (shown.spacing or 1.0))), int(np.floor(point.x() / shown.pixel))
        if not (0 <= row < shown.shape[0] and 0 <= column < shown.shape[1]):
            self.pointed.emit("")
            return
        value = shown.layers[0].values[row, column]
        text = "no signal measured" if np.isnan(value) else written(value, shown.unit)
        self.pointed.emit(f"{shown.rows[row]}, {shown.place(column)}: "
                          + (f"{shown.title} {text}" if self._place["title"] else text))


class SmallImage(QAbstractButton):
    """An isotope as a small image; a click shows it large."""

    picked = Signal(bool)
    """It was clicked; True with the key for another one besides."""

    def __init__(self, name, parent=None):
        """Make the button.

        Args:
            name (str): The isotope, such as ``"⁵⁶Fe"``.
            parent (QWidget | None): Parent widget.
        """
        super().__init__(parent)
        self._picture, self._name, self._about, self._smooth = None, name, "", False
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(name)
        self._besides = False
        self.clicked.connect(lambda _checked=False: self.picked.emit(self._besides))

    def mousePressEvent(self, event):
        """Remember whether the user holds the key for several."""
        self._besides = bool(event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier))
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        """A key chooses this one alone."""
        self._besides = False
        super().keyPressEvent(event)

    def sizeHint(self):
        """Room for the image and the line below it."""
        return QSize(176, 104)

    def show_image(self, layer, look, about):
        """Show other values.

        Args:
            layer (ui.laser.shown.Layer): The isotope.
            look (ui.laser.look.Look): The colours and the scale.
            about (str): What stands beside the name.
        """
        self._picture, self._about, self._smooth = as_qimage(colored(layer, look)), about, look.smooth
        self.update()

    def paintEvent(self, _event):
        """Draw the frame, the image, the name and what is said about it."""
        p, painter = theme.palette, QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        frame = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        line = p.accent if self.isChecked() or self.underMouse() else p.border_subtle
        painter.setPen(QPen(QColor(line), 2 if self.isChecked() else 1))
        painter.setBrush(QColor(p.bg_primary))
        painter.drawRoundedRect(frame, 7, 7)
        inside = frame.adjusted(7, 7, -7, -28)
        if self._picture is not None:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, self._smooth)
            painter.drawImage(inside, self._picture)
        below = QRectF(inside.left(), inside.bottom() + 3, inside.width(), 20)
        font = self.font()
        font.setPixelSize(14)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(p.text_primary))
        painter.drawText(below, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self._name)
        font.setPixelSize(11)
        font.setBold(False)
        painter.setFont(font)
        painter.setPen(QColor(p.text_secondary))
        painter.drawText(below, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, self._about)

    def enterEvent(self, event):
        """Show the frame under the mouse."""
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        """Take the frame away again."""
        self.update()
        super().leaveEvent(event)


class StageSketch(QWidget):
    """Where the lines are on the stage, with their real length and distance."""

    def __init__(self, parent=None):
        """Make the sketch, still empty."""
        super().__init__(parent)
        self._rows = []
        self.setFixedHeight(110)

    def show_rows(self, rows):
        """Draw other lines.

        Args:
            rows (list[LaserLine]): The lines.
        """
        self._rows = rows
        self.update()

    def paintEvent(self, _event):
        """Draw the lines, all with the same scale in both directions."""
        p, painter = theme.palette, QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(QColor(p.border_subtle))
        painter.setBrush(QColor(p.plot_bg))
        painter.drawRoundedRect(area, 5, 5)
        if not self._rows:
            return
        ends = [_ends_of(row) for row in self._rows]
        left, right = min(one.left() for one in ends), max(one.right() for one in ends)
        top, bottom = min(one.top() for one in ends), max(one.bottom() for one in ends)
        inside = area.adjusted(12, 12, -12, -12)
        scale = min(inside.width() / max(right - left, 1e-9), inside.height() / max(bottom - top, 1e-9))
        begin = QPointF(inside.center().x() - scale * (right - left) / 2, inside.center().y() - scale * (bottom - top) / 2)
        width = min(max(1.0, scale * self._rows[0].spot), 5.0)
        painter.setPen(QPen(QColor(p.accent), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
        for one in ends:
            painter.drawLine(begin + scale * (one.topLeft() - QPointF(left, top)),
                             begin + scale * (one.bottomRight() - QPointF(left, top)))


def _ends_of(row):
    """Where a line begins and ends on the stage; a spot is as wide as the laser."""
    if row.is_spot:
        return QRectF(row.x - row.spot / 2, row.y, row.spot, 0)
    return QRectF(row.x, row.along, 0, row.length) if row.is_vertical else QRectF(row.along, row.y, row.length, 0)
