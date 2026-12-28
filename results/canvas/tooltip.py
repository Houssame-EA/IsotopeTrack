"""The box with the samples and isotopes of a node, shown while the mouse is on it."""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QWidget


class ModernNodeTooltip(QWidget):
    """Custom floating tooltip with glow effect."""
    def __init__(self, parent=None):
        super().__init__(parent, Qt.ToolTip | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self._lines = []
        self._accent = QColor("#8B5CF6")

    def set_content(self, lines, accent_color=None):
        self._lines = lines
        if accent_color:
            self._accent = QColor(accent_color)
        self._recompute_size()
        self.update()

    def _recompute_size(self):
        fm = QFontMetrics(self._body_font())
        title_fm = QFontMetrics(self._title_font())
        max_w = 0
        for i, line in enumerate(self._lines):
            f = title_fm if i == 0 else fm
            max_w = max(max_w, QFontMetrics(f).horizontalAdvance(line))
        pad_x, pad_y = 18, 14
        line_h = fm.height()
        title_h = title_fm.height()
        total_h = pad_y * 2 + title_h + 6
        if len(self._lines) > 1:
            total_h += (len(self._lines) - 1) * (line_h + 4)
        self.setFixedSize(max_w + pad_x * 2, total_h + 6)

    def _title_font(self):
        f = QFont()
        f.setPixelSize(12)
        f.setWeight(QFont.Bold)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 0.8)
        return f

    def _body_font(self):
        f = QFont()
        f.setPixelSize(11)
        return f

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        w, h = self.width(), self.height()
        glow_margin = 6
        rect = QRectF(glow_margin, glow_margin, w - glow_margin * 2, h - glow_margin * 2)

        accent = self._accent
        for i in range(glow_margin, 0, -1):
            glow = QColor(accent)
            glow.setAlpha(int(60 * (1 - i / glow_margin)))
            p.setPen(Qt.NoPen)
            p.setBrush(Qt.NoBrush)
            pen = QPen(glow, i * 1.5)
            p.setPen(pen)
            p.drawRoundedRect(rect.adjusted(-i, -i, i, i), 10 + i, 10 + i)

        bg = QColor(15, 10, 30, 230)
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(rect, 10, 10)

        bar_grad = QLinearGradient(rect.left(), rect.top(), rect.right(), rect.top())
        bar_grad.setColorAt(0, QColor(accent.red(), accent.green(), accent.blue(), 200))
        bar_grad.setColorAt(1, QColor(accent.red(), accent.green(), accent.blue(), 0))
        p.setBrush(bar_grad)
        bar_rect = QRectF(rect.left(), rect.top(), rect.width(), 3)
        p.drawRect(bar_rect)

        border_color = QColor(accent)
        border_color.setAlpha(160)
        p.setPen(QPen(border_color, 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(rect, 10, 10)

        pad_x, pad_y = 18, 14
        x = int(rect.left()) + pad_x
        y = int(rect.top()) + pad_y

        for i, line in enumerate(self._lines):
            if i == 0:
                p.setFont(self._title_font())
                p.setPen(QColor(accent))
                p.drawText(x, y + QFontMetrics(self._title_font()).ascent(), line)
                y += QFontMetrics(self._title_font()).height() + 2
                sep_color = QColor(accent)
                sep_color.setAlpha(60)
                p.setPen(QPen(sep_color, 1))
                p.drawLine(x, y + 2, int(rect.right()) - pad_x, y + 2)
                y += 8
            else:
                p.setFont(self._body_font())
                fm = QFontMetrics(self._body_font())
                if ": " in line:
                    label, val = line.split(": ", 1)
                    p.setPen(QColor(180, 170, 210))
                    p.drawText(x, y + fm.ascent(), label + ": ")
                    label_w = fm.horizontalAdvance(label + ": ")
                    p.setPen(QColor(230, 225, 255))
                    p.drawText(x + label_w, y + fm.ascent(), val)
                else:
                    p.setPen(QColor(200, 195, 230))
                    p.drawText(x, y + fm.ascent(), line)
                y += fm.height() + 4

        p.end()
