"""The table of the groups: name, particles, what each is made of and how common it is in each sample."""

from __future__ import annotations

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    QPoint,
    QRect,
    QRectF,
    QSize,
    Qt,
)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath
from PySide6.QtWidgets import (
    QHeaderView,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableView,
)

GROUP, PARTICLES, MADE_OF, SAMPLES = range(4)
HEADERS = ("Group", "Particles", "What it is made of", "In each sample")

PLAIN_SIZE = 13
"""Text size in pixels for which the heights below are made; they grow with the text."""

ROW_HEIGHT, BAR_HEIGHT = 38, 15
"""Height of a row, and of the bar with the elements."""

NAMED_PART = 34
"""Width in pixels from which an element is written on its part of the bar."""


def text_font(look, size=PLAIN_SIZE, strong=False) -> QFont:
    """The font of the tab.

    Args:
        look (dict): Colours and settings, see :meth:`results.cluster.window.groups.GroupsPart._look`.
        size (int): Height in pixels at the usual text size.
        strong (bool): Semi-bold.
    """
    font = QFont(look["family"]) if look["family"] else QFont()
    font.setPixelSize(max(7, round(size * look["size"] / PLAIN_SIZE)))
    if strong:
        font.setWeight(QFont.DemiBold)
    return font


def grown(look, pixels) -> int:
    """A length that follows the text size."""
    return round(pixels * max(look["size"] / PLAIN_SIZE, 0.7))


def shown_parts(parts, look) -> list:
    """The elements of a bar: the largest ones up to the chosen number, without those below the smallest part."""
    return [(label, part) for label, part in parts if part >= look["least"]][:look["elements"]]


class GroupModel(QAbstractTableModel):
    """The groups as rows; what is drawn is in :class:`GroupPainter`."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.groups = []
        self.colors = {}
        self.dots = {}

    def show(self, groups, colors, dots):
        """Show other groups.

        Args:
            groups (list[results.cluster.groups.Group]): The rows.
            colors (dict[str, str]): Colour of each isotope.
            dots (dict[int, str]): Colour of each cluster on the map.
        """
        self.beginResetModel()
        self.groups, self.colors, self.dots = list(groups), colors, dots
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.groups)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(HEADERS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return HEADERS[section]
        if orientation == Qt.Horizontal and role == Qt.TextAlignmentRole:
            return int(Qt.AlignLeft | Qt.AlignVCenter)
        return None

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        group = self.groups[index.row()]
        if role == Qt.UserRole:
            return group
        if role == Qt.DisplayRole:
            return (group.name, f"{group.count:,}", "", "")[index.column()]
        if role in (Qt.ToolTipRole, Qt.AccessibleTextRole):
            return tip_of(group, index.column())
        return None


def tip_of(group, column) -> str:
    """The numbers behind a cell."""
    if column == MADE_OF:
        return "\n".join(f"{label}  {part:.1f}% of the signal" for label, part in group.parts if part >= 0.1)
    if column == SAMPLES:
        return "\n".join(f"{name}  {share:.2g}% of its particles" for name, share in group.in_samples.items())
    return f"{group.name}: cluster {group.cluster + 1}, {group.count:,} particles, {group.share:.1f}%"


class GroupPainter(QStyledItemDelegate):
    """Draws the cells in the colours of the window."""

    def __init__(self, palette, parent=None):
        super().__init__(parent)
        self.palette = palette

    def sizeHint(self, option, index):
        return QSize(120, grown(self.palette, ROW_HEIGHT))

    def paint(self, painter, option, index):
        group, model, box = index.data(Qt.UserRole), index.model(), QRectF(option.rect)
        look = self.palette
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        chosen = bool(option.state & QStyle.State_Selected)
        if chosen or option.state & QStyle.State_MouseOver:
            tint = QColor(look["accent"])
            tint.setAlphaF(0.16 if chosen else 0.07)
            painter.fillRect(option.rect, tint)
        painter.setPen(QColor(look["border"]))
        painter.drawLine(box.bottomLeft(), box.bottomRight())
        box = box.adjusted(10, 0, -10, 0)
        {GROUP: self._name, PARTICLES: self._particles, MADE_OF: self._made_of,
         SAMPLES: self._samples}[index.column()](painter, option, group, model, box)
        painter.restore()

    def _name(self, painter, option, group, model, box):
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(model.dots.get(group.cluster, self.palette["text_muted"])))
        painter.drawEllipse(QRectF(box.left(), box.center().y() - 4, 8, 8))
        font = text_font(self.palette, strong=True)
        painter.setFont(font)
        painter.setPen(QColor(self.palette["text"]))
        box = box.adjusted(17, 0, 0, 0)
        painter.drawText(box, int(Qt.AlignVCenter | Qt.AlignLeft),
                         QFontMetrics(font).elidedText(group.name, Qt.ElideRight, int(box.width())))

    def _particles(self, painter, option, group, model, box):
        painter.setFont(text_font(self.palette))
        painter.setPen(QColor(self.palette["text"]))
        painter.drawText(box, int(Qt.AlignVCenter | Qt.AlignLeft), f"{group.count:,}")
        painter.setPen(QColor(self.palette["text_muted"]))
        share = f"{group.share:.0f}%" if group.share >= 0.95 else f"{group.share:.1f}%"
        painter.drawText(box, int(Qt.AlignVCenter | Qt.AlignRight), share)

    def _made_of(self, painter, option, group, model, box):
        bar = QRectF(box.left(), box.center().y() - grown(self.palette, BAR_HEIGHT) / 2, box.width(),
                     grown(self.palette, BAR_HEIGHT))
        shape = QPainterPath()
        shape.addRoundedRect(bar, 4, 4)
        painter.setClipPath(shape)
        painter.setFont(text_font(self.palette, 10, strong=True))
        painter.fillRect(bar, QColor(self.palette["bars"]))
        left, whole = bar.left(), sum(part for _label, part in group.parts) or 1.0
        shown = shown_parts(group.parts, self.palette)
        for label, part in shown:
            width = bar.width() * part / whole
            piece = QRectF(left, bar.top(), max(width - 1, 1), bar.height())
            painter.fillRect(piece, QColor(model.colors.get(label, self.palette["text_muted"])))
            if width >= grown(self.palette, NAMED_PART):
                painter.setPen(QColor("#ffffff"))
                painter.drawText(piece, int(Qt.AlignCenter), label.lstrip("0123456789"))
            left += width

    def _samples(self, painter, option, group, model, box):
        if not group.in_samples:
            return
        names, tall, highest = list(group.in_samples), box.height() - 12, max(group.in_samples.values()) or 1.0
        step = min(19.0, box.width() / len(names))
        painter.setPen(Qt.NoPen)
        for place, name in enumerate(names):
            height = max(2.0, tall * group.in_samples[name] / highest)
            painter.setBrush(QColor(self.palette["samples"].get(name) or self.palette[
                "accent" if name in group.most_in else "bars"]))
            bar = QRectF(box.left() + place * step, box.bottom() - 6 - height, max(step - min(4.0, step / 4), 1), height)
            painter.drawRoundedRect(bar, 2, 2) if step > 6 else painter.drawRect(bar)
        room = box.left() + len(names) * step + 10
        if group.most_in and box.right() - room > 70:
            font = text_font(self.palette, 12, strong=True)
            painter.setFont(font)
            painter.setPen(QColor(self.palette["accent"]))
            words = f"{'most' if group.more else 'least'} in {', '.join(group.most_in)}"
            painter.drawText(QRectF(room, box.top(), box.right() - room, box.height()), int(Qt.AlignVCenter | Qt.AlignLeft),
                             QFontMetrics(font).elidedText(words, Qt.ElideRight, int(box.right() - room)))


class GroupTable(QTableView):
    """The table; one row is always chosen."""

    def __init__(self, palette, parent=None):
        super().__init__(parent)
        self.setObjectName("groups")
        self.setModel(GroupModel(self))
        self.painter_of_cells = GroupPainter(palette, self)
        self.setItemDelegate(self.painter_of_cells)
        self.setSelectionBehavior(QTableView.SelectRows)
        self.setSelectionMode(QTableView.SingleSelection)
        self.setShowGrid(False)
        self.setMouseTracking(True)
        self.setVerticalScrollMode(QTableView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.verticalHeader().hide()
        head = self.horizontalHeader()
        head.setHighlightSections(False)
        head.setSectionsClickable(False)
        head.setMinimumSectionSize(60)
        head.setSectionResizeMode(MADE_OF, QHeaderView.Stretch)

    def show_groups(self, groups, colors, dots):
        """Show the groups and make the columns fit them. See :meth:`GroupModel.show`."""
        self.model().show(groups, colors, dots)
        look = self.painter_of_cells.palette
        font = text_font(look, strong=True)
        self.horizontalHeader().setFont(text_font(look, 12, strong=True))
        self.verticalHeader().setDefaultSectionSize(grown(look, ROW_HEIGHT))
        wide = max((QFontMetrics(font).horizontalAdvance(group.name) for group in groups), default=60)
        self.setColumnWidth(GROUP, min(max(wide + 44, 110), grown(look, 270)))
        self.setColumnWidth(PARTICLES, grown(look, 120))
        samples = max((len(group.in_samples) for group in groups), default=0)
        self.setColumnHidden(SAMPLES, not samples)
        self.setColumnWidth(SAMPLES, int(min(samples * 19, 260)) + grown(look, 130))

    def choose(self, cluster) -> bool:
        """Choose the row of a cluster, or the first one when it is gone. Returns whether there is a row."""
        rows = [group.cluster for group in self.model().groups]
        if not rows:
            return False
        self.selectRow(rows.index(cluster) if cluster in rows else 0)
        return True

    def chosen(self):
        """The group of the chosen row, or None."""
        rows = self.selectionModel().selectedRows()
        return rows[0].data(Qt.UserRole) if rows else None

    def whole_size(self) -> QSize:
        """The size of a picture with all rows, also those that are scrolled away."""
        look = self.painter_of_cells.palette
        return QSize(sum(self.columnWidth(column) for column in range(len(HEADERS)) if not self.isColumnHidden(column)),
                     self.horizontalHeader().height() + grown(look, ROW_HEIGHT) * self.model().rowCount())

    def draw_whole(self, painter):
        """Draw the header and all rows, for a picture. No row is marked as chosen."""
        look, model = self.painter_of_cells.palette, self.model()
        painter.fillRect(QRect(QPoint(0, 0), self.whole_size()), QColor(look["card"]))
        option, left, head = QStyleOptionViewItem(), 0, self.horizontalHeader().height()
        height = grown(look, ROW_HEIGHT)
        for column, title in enumerate(HEADERS):
            if self.isColumnHidden(column):
                continue
            width = self.columnWidth(column)
            painter.setFont(text_font(look, 12, strong=True))
            painter.setPen(QColor(look["text_muted"]))
            painter.drawText(QRect(left + 10, 0, width - 20, head), int(Qt.AlignVCenter | Qt.AlignLeft), title)
            for row in range(model.rowCount()):
                option.rect = QRect(left, head + row * height, width, height)
                self.painter_of_cells.paint(painter, option, model.index(row, column))
            left += width
