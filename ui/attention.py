"""Soft pulsing glow that marks a button the user should click next.

A widget is given an amber glow that grows and fades in a loop until the
reason for it is gone, e.g. Detect Peaks while some isotopes have changed
settings, or Results while fresh results are waiting.
"""

import math

from PySide6.QtCore import QEasingCurve, QObject, QVariantAnimation
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QGraphicsDropShadowEffect

ATTENTION_COLOR = (243, 156, 18)
PULSE_MS = 1400


class AttentionPulse(QObject):
    """Amber glow around one widget, pulsing while it is on.

    Args:
        widget (QWidget): Widget to mark.
    """

    def __init__(self, widget):
        super().__init__(widget)
        self._widget = widget
        self._effect = None
        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setDuration(PULSE_MS)
        self._anim.setLoopCount(-1)
        self._anim.setEasingCurve(QEasingCurve.Type.Linear)
        self._anim.valueChanged.connect(self._step)

    def is_on(self):
        """Whether the glow is showing."""
        return self._effect is not None

    def set_on(self, on):
        """Start or stop the glow.

        Args:
            on (bool): True to pulse, False to remove the glow.
        """
        if on and self._effect is None:
            self._effect = QGraphicsDropShadowEffect(self._widget)
            self._effect.setOffset(0, 0)
            self._widget.setGraphicsEffect(self._effect)
            self._step(0.0)
            self._anim.start()
        elif not on and self._effect is not None:
            self._anim.stop()
            self._widget.setGraphicsEffect(None)
            self._effect = None

    def _step(self, value):
        if self._effect is None:
            return
        v = float(value)
        r, g, b = ATTENTION_COLOR
        self._effect.setColor(QColor(r, g, b, int(255 * math.sin(math.pi * v))))
        self._effect.setBlurRadius(6.0 + 22.0 * v)


def set_attention(widget, on):
    """Turn the pulsing glow of *widget* on or off, creating it when first needed.

    Args:
        widget (QWidget): Widget to mark.
        on (bool): True to pulse, False to stop.
    """
    pulse = getattr(widget, '_attention_pulse', None)
    if pulse is None:
        if not on:
            return
        pulse = AttentionPulse(widget)
        widget._attention_pulse = pulse
    pulse.set_on(on)
