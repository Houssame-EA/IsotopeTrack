"""Small custom controls shared by the Settings, Application Log and help windows.

``ToggleSwitch`` is an animated on/off switch drawn in the theme colours,
``mix_colors`` blends two hex colours, and ``chevron_icon`` and ``check_icon``
write small arrow and tick images that a style sheet can use for drop-downs,
spin boxes and check boxes.
"""
from __future__ import annotations

import os
import tempfile

from PySide6.QtCore import (
    Property, QEasingCurve, QPropertyAnimation, QRectF, QSize, Qt,
)
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QAbstractButton

from tools.theme import theme


def mix_colors(a: str, b: str, t: float) -> QColor:
    """Return the colour *t* of the way from hex colour *a* to hex colour *b*."""
    ca, cb = QColor(a), QColor(b)
    return QColor(
        round(ca.red() + (cb.red() - ca.red()) * t),
        round(ca.green() + (cb.green() - ca.green()) * t),
        round(ca.blue() + (cb.blue() - ca.blue()) * t),
    )


def chevron_icon(color: str, up: bool) -> str:
    """Write a small chevron SVG in *color* and return its path for a style sheet."""
    folder = os.path.join(tempfile.gettempdir(), "isotopetrack_settings_icons")
    os.makedirs(folder, exist_ok=True)
    name = f"chevron_{'up' if up else 'down'}_{color.lstrip('#')}.svg"
    path = os.path.join(folder, name)
    if not os.path.exists(path):
        points = "2,7 5,4 8,7" if up else "2,4 5,7 8,4"
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(
                '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10" '
                'viewBox="0 0 10 10"><polyline points="' + points + '" fill="none" '
                f'stroke="{color}" stroke-width="1.6" stroke-linecap="round" '
                'stroke-linejoin="round"/></svg>')
    return path.replace(os.sep, "/")


def marks_qss(palette, inside="", boxes=False) -> str:
    """Style sheet with the marks that Qt leaves out of lists, number boxes and checkboxes.

    Args:
        palette (tools.theme.Palette): Colours of the theme.
        inside (str): Start of each selector, such as ``"QDialog "``.
        boxes (bool): Whether to draw the box of a checkbox too, for a style
            sheet that does not do so itself.

    Returns:
        str: To add to the style sheet of the widget around them.
    """
    up = chevron_icon(palette.text_secondary, True)
    down = chevron_icon(palette.text_secondary, False)
    tick = check_icon("#ffffff")

    def both(part):
        return ", ".join(f"{inside}{kind}::{part}" for kind in ("QSpinBox", "QDoubleSpinBox"))

    box = f"""
        {inside}QCheckBox::indicator {{
            width: 14px; height: 14px; border: 1px solid {palette.text_muted};
            border-radius: 4px; background: {palette.bg_secondary};
        }}
        {inside}QCheckBox::indicator:hover {{ border-color: {palette.accent}; }}
        {inside}QCheckBox::indicator:checked {{
            background: {palette.accent}; border-color: {palette.accent};
        }}
        {inside}QCheckBox::indicator:disabled {{
            background: {palette.bg_tertiary}; border-color: {palette.border};
        }}
        {inside}QCheckBox::indicator:checked:disabled {{ background: {palette.text_muted}; }}
    """ if boxes else ""
    return box + f"""
        {inside}QComboBox::drop-down {{ border: none; width: 20px; }}
        {inside}QComboBox::down-arrow {{ image: url({down}); width: 10px; height: 10px; }}
        {both("up-button")}, {both("down-button")} {{ border: none; width: 18px; }}
        {both("up-arrow")} {{ image: url({up}); width: 9px; height: 9px; }}
        {both("down-arrow")} {{ image: url({down}); width: 9px; height: 9px; }}
        {inside}QCheckBox::indicator:checked {{ image: url({tick}); }}
    """


class ToggleSwitch(QAbstractButton):
    """A small animated on/off switch, drawn with the theme colours."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(38, 22)
        self._offset = 0.0
        self._anim = QPropertyAnimation(self, b"offset", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._animate)

    def _get_offset(self) -> float:
        return self._offset

    def _set_offset(self, value: float) -> None:
        self._offset = value
        self.update()

    offset = Property(float, _get_offset, _set_offset)

    def setChecked(self, checked: bool) -> None:
        """Set the state without animating, as when loading a saved value."""
        blocked = self.signalsBlocked()
        super().setChecked(checked)
        if blocked or not self.isVisible():
            self._anim.stop()
            self._offset = 1.0 if checked else 0.0
            self.update()

    def _animate(self, checked: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._offset)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def sizeHint(self) -> QSize:
        return QSize(38, 22)

    def paintEvent(self, _event) -> None:
        p = theme.palette
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        off = QColor(p.border if p.name == "light" else p.disabled)
        on = QColor(p.accent)
        track = mix_colors(off.name(), on.name(), self._offset)
        if not self.isEnabled():
            track.setAlpha(110)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(track)
        painter.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        d = r.height() - 4
        x = r.left() + 2 + (r.width() - d - 4) * self._offset
        painter.setBrush(QColor(0, 0, 0, 40))
        painter.drawEllipse(QRectF(x, r.top() + 2.6, d, d))
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(QRectF(x, r.top() + 2, d, d))


def check_icon(color: str) -> str:
    """Write a small check-mark SVG in *color* and return its path for a style sheet."""
    folder = os.path.join(tempfile.gettempdir(), "isotopetrack_settings_icons")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"check_{color.lstrip('#')}.svg")
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(
                '<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" '
                'viewBox="0 0 12 12"><polyline points="2.5,6.2 5,8.6 9.6,3.6" '
                f'fill="none" stroke="{color}" stroke-width="1.8" '
                'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    return path.replace(os.sep, "/")
