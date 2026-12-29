"""Icons of the Figure Builder: its tools, its palettes and one for each kind of chart."""

from __future__ import annotations

import re
from functools import lru_cache

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

from results.figure_builder.core.spec import PANEL_KINDS
from results.figure_builder.ui import look

KIND_ICONS = {
    'scatter': 'chart-scatter-plot', 'line': 'chart-line', 'density': 'blur',
    'hexbin': 'chart-scatter-plot-hexbin', 'contour': 'bullseye', 'pairs': 'dots-grid',
    'parallel': 'tune-vertical', 'histogram': 'chart-histogram', 'ecdf': 'chart-bell-curve-cumulative',
    'ridgeline': 'chart-areaspline',
    'strip': 'dots-triangle', 'estimate': 'plus-minus-variant', 'bar': 'chart-bar', 'pie': 'chart-donut',
    'composition': 'chart-bar-stacked', 'radar': 'radar', 'combinations': 'set-center',
    'lollipop': 'ray-vertex', 'treemap': 'chart-tree', 'network': 'graph-outline', 'pca': 'axis-arrow',
    'timeline': 'chart-timeline', 'corr_matrix': 'matrix', 'heatmap': 'view-grid',
    'cooccurrence': 'checkerboard', 'ordered_map': 'chart-gantt', 'cluster_tree': 'family-tree', 'sample_tree': 'file-tree-outline',
    'enough': 'chart-bell-curve-cumulative', 'number_mass': 'scale-balance', 'change': 'compare-horizontal',
    'ternary': 'triangle-outline', 'text': 'format-text', 'code': 'code-tags', 'spectrum': 'barcode',
    'image': 'image-outline', 'drawn': 'chart-box-outline',
}
"""Material Design icon of each kind of chart; a box and a violin are drawn here."""


def named_icon(name: str, color: str = '#374151') -> QIcon:
    """A qtawesome icon, or an empty icon when unavailable."""
    try:
        import qtawesome as qta
        return qta.icon(name, color=color, color_disabled=look.palette().disabled)
    except Exception:
        return QIcon()


def swatch_icon(colors, w=64, h=14) -> QIcon:
    """An icon showing a strip of palette colours."""
    pm = QPixmap(w, h)
    pm.fill(Qt.transparent)
    qp = QPainter(pm)
    step = w / max(1, len(colors))
    for i, c in enumerate(colors):
        qp.fillRect(int(i * step), 0, int(step) + 1, h, QColor(c))
    qp.end()
    return QIcon(pm)


@lru_cache(maxsize=128)
def kind_icon(kind: str, color: str) -> QIcon:
    """The icon of a kind of chart.

    Args:
        kind: Such as ``"histogram"``.
        color: Such as ``"#374151"``.
    """
    if kind in ('box', 'violin'):
        return _drawn_icon(kind, color)
    return named_icon(f'mdi6.{KIND_ICONS.get(kind, "chart-box-outline")}', color)


def _drawn_icon(kind: str, color: str) -> QIcon:
    """A box with its whiskers, or the outline of a violin."""
    picture = QPixmap(64, 64)
    picture.fill(Qt.transparent)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(QPen(QColor(color), 5, c=Qt.RoundCap, j=Qt.RoundJoin))
    if kind == 'box':
        for x1, y1, x2, y2 in ((32, 7, 32, 20), (32, 46, 32, 57), (23, 7, 41, 7), (23, 57, 41, 57),
                               (17, 34, 47, 34)):
            painter.drawLine(x1, y1, x2, y2)
        painter.drawRect(17, 20, 30, 26)
    else:
        shape = QPainterPath(QPointF(32, 4))
        shape.cubicTo(33, 20, 50, 26, 50, 40)
        shape.cubicTo(50, 52, 34, 50, 32, 60)
        shape.cubicTo(30, 50, 14, 52, 14, 40)
        shape.cubicTo(14, 26, 31, 20, 32, 4)
        painter.setBrush(QColor(color))
        painter.drawPath(shape)
    painter.end()
    return QIcon(picture)


def kind_name(kind: str) -> str:
    """The name of a kind of chart without its explanation, such as ``"Scatter"``."""
    return re.split(r' [(/]| with ', PANEL_KINDS.get(kind, kind))[0]
