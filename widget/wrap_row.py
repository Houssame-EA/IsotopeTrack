"""Rows of widgets that wrap onto more lines when the window is narrow."""

from PySide6.QtCore import QEvent, QSize
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget


class WrapRow(QWidget):
    """Lays out groups side by side, and moves them to new lines when they do not fit.

    Each group keeps its own size; a narrow window or a wide sidebar puts the
    groups on two or more lines instead of making the page scroll sideways.

    Args:
        groups (list[QWidget]): Widgets placed from left to right.
        spacing (int): Gap between groups and between lines, in pixels.
        parent (QWidget | None): Optional parent widget.
    """

    def __init__(self, groups, spacing=12, parent=None):
        super().__init__(parent)
        self._groups = list(groups)
        self._spacing = spacing
        self._lines = None
        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(0, 0, 0, 0)
        self._outer.setSpacing(spacing // 2)
        for g in self._groups:
            g.setParent(self)
        self._place([len(self._groups)])

    def _split(self, width):
        """Number of groups on each line for *width*."""
        lines, used, count = [], 0, 0
        for g in self._groups:
            w = g.sizeHint().width()
            need = w if count == 0 else used + self._spacing + w
            if count and need > width:
                lines.append(count)
                used, count = w, 1
            else:
                used, count = need, count + 1
        lines.append(count)
        return lines

    def _place(self, lines):
        if lines == self._lines:
            return
        self._lines = lines
        while self._outer.count():
            item = self._outer.takeAt(0)
            lay = item.layout()
            if lay is not None:
                while lay.count():
                    lay.takeAt(0)
                lay.deleteLater()
        it = iter(self._groups)
        for n in lines:
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(self._spacing)
            for _ in range(n):
                row.addWidget(next(it))
            row.addStretch(1)
            self._outer.addLayout(row)

    def _height(self):
        it = iter(self._groups)
        heights = [max(next(it).sizeHint().height() for _ in range(n)) for n in (self._lines or [1])]
        return sum(heights) + (self._spacing // 2) * (len(heights) - 1)

    def _fit_width(self, width):
        self._place(self._split(width))
        self.setMinimumHeight(self._height())

    def event(self, event):
        """Place the groups again after one of them got another size."""
        if event.type() == QEvent.Type.LayoutRequest:
            self._fit_width(self.width())
        return super().event(event)

    def resizeEvent(self, event):
        self._fit_width(event.size().width())
        super().resizeEvent(event)

    def minimumSizeHint(self):
        return QSize(max((g.sizeHint().width() for g in self._groups), default=0), self._height())


class EqualButtonRow(QWidget):
    """Buttons of equal width on one line, or two per line when the window is narrow.

    Args:
        buttons (list[QWidget]): Buttons, from left to right.
        spacing (int): Gap between buttons, in pixels.
        parent (QWidget | None): Optional parent widget.
    """

    def __init__(self, buttons, spacing=8, parent=None):
        super().__init__(parent)
        self._buttons = list(buttons)
        self._spacing = spacing
        self._per_line = None
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(spacing)
        self._grid.setVerticalSpacing(spacing)
        for b in self._buttons:
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._place(len(self._buttons))

    def _widest(self):
        return max((b.sizeHint().width() for b in self._buttons), default=0)

    def _fit(self, width):
        n = len(self._buttons)
        for per_line in (n, 2, 1):
            if per_line and per_line * self._widest() + (per_line - 1) * self._spacing <= width:
                return per_line
        return 1

    def _place(self, per_line):
        if per_line == self._per_line:
            return
        self._per_line = per_line
        for b in self._buttons:
            self._grid.removeWidget(b)
        for c in range(self._grid.columnCount()):
            self._grid.setColumnStretch(c, 0)
        for i, b in enumerate(self._buttons):
            self._grid.addWidget(b, i // per_line, i % per_line)
        for c in range(per_line):
            self._grid.setColumnStretch(c, 1)

    def _height(self):
        lines = -(-len(self._buttons) // (self._per_line or 1))
        h = max((b.sizeHint().height() for b in self._buttons), default=0)
        return lines * h + (lines - 1) * self._spacing

    def resizeEvent(self, event):
        self._place(self._fit(event.size().width()))
        self.setMinimumHeight(self._height())
        super().resizeEvent(event)

    def minimumSizeHint(self):
        return QSize(self._widest(), self._height())
