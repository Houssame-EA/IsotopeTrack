"""Shows a figure of the AI with what the check of :mod:`results.ai.check` found, and the figure of the app beside it."""
from __future__ import annotations

from html import escape

from PySide6.QtWidgets import QBoxLayout, QFrame, QVBoxLayout

from results.ai.check import DIFFERENT, PART, SAME, UNKNOWN
from results.ai.lines import Line
from results.ai.widgets import FigureBubble

SAID = {SAME: ("Checked: the same.", "fa6s.circle-check", "success_dot"),
        PART: ("Checked in part: the same.", "fa6s.circle-check", "accent"),
        DIFFERENT: ("Checked: not the same.", "fa6s.triangle-exclamation", "warn_dot"),
        UNKNOWN: ("Not checked.", "fa6s.circle-question", "text_tertiary")}

BESIDE = 820
"""From this width on the two figures are side by side."""

THEIRS, OURS = "Figure of the AI", "Made by IsotopeTrack"
HIDE, SHOW = "Hide check", "Show check"


class CheckedFigure(QFrame):
    """A figure of the AI, a line about its check, and the same figure made by the app.

    Args:
        figure (dict): From a result, with ``figure``, ``title``, ``png`` and ``check``.
        later (bool): Whether the figures are drawn only when they are on screen.
    """

    def __init__(self, figure, later=False):
        super().__init__()
        self.setObjectName("aiRow")
        self.setMinimumWidth(1)
        check = figure["check"]
        words, icon, color = SAID.get(check.get("state"), SAID[UNKNOWN])
        around = QVBoxLayout(self)
        around.setContentsMargins(0, 0, 0, 0)
        around.setSpacing(0)
        self.theirs = FigureBubble(figure["figure"], figure.get("title", ""), png=figure.get("png"), later=later)
        self.theirs.draw_live(check, own=False)
        self.ours = None
        if check.get("figure") is not None or check.get("png"):
            self.ours = FigureBubble(check.get("figure"), f"{figure.get('title') or 'Figure'} - IsotopeTrack", png=check.get("png"), later=later)
            self.ours.draw_live(check, own=True)
        self.line = Line(f"<b>{words}</b> {escape(check.get('words') or '')}", icon, color, [(HIDE, self._turn, False)] if self.ours else [])
        around.addWidget(self.line)
        self._row = QBoxLayout(QBoxLayout.Direction.TopToBottom)
        self._row.setSpacing(10)
        around.addLayout(self._row)
        self._row.addWidget(self.theirs, 1)
        if self.ours is not None:
            self._row.addWidget(self.ours, 1)
            self.theirs.call(THEIRS)
            self.ours.call(OURS)

    def _turn(self):
        """Hide the figure of the app, or show it again."""
        hidden = self.ours.isHidden()
        self.ours.setVisible(hidden)
        self.line.buttons[HIDE].setText(HIDE if hidden else SHOW)
        self._row.activate()

    def resizeEvent(self, event):
        """Put the figures beside each other when there is room."""
        super().resizeEvent(event)
        way = QBoxLayout.Direction.LeftToRight if self.width() >= BESIDE else QBoxLayout.Direction.TopToBottom
        if self._row.direction() != way:
            self._row.setDirection(way)

    def apply_theme(self):
        """Restyle for the current theme."""
        for part in (self.line, self.theirs, self.ours):
            if part is not None:
                part.apply_theme()


def figure_widget(figure, later=False):
    """The widget for a figure of a result: with its check when there is one, as for every new figure.

    Args:
        figure (dict): From a result.
        later (bool): Whether it is drawn only when it is on screen.

    Returns:
        QWidget: The widget.
    """
    if figure.get("check"):
        return CheckedFigure(figure, later)
    return FigureBubble(figure["figure"], figure.get("title", ""), png=figure.get("png"), later=later)
