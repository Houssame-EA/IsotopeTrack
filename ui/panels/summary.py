"""The panel with the particle summary statistics."""
from __future__ import annotations

import weakref

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QScrollArea, QVBoxLayout

from app.results import summary_of
from tools.theme import groupbox_qss, html_table_css, summary_label_qss, theme
from ui.widgets.foldable import FoldableBox
from utils.unit import units

NO_SAMPLES = "No samples loaded. Please import data to begin analysis."
NO_ISOTOPE = "Select an element to view summary statistics"
NOT_DETECTED = "{} is not detected in this sample yet. Click Detect Peaks."


class SummaryPanel(FoldableBox):
    """The numbers of the open isotope in the open sample."""

    def __init__(self, window):
        """Build the panel.

        Args:
            window (MainWindow): Window that the panel is part of; held weakly.
        """
        super().__init__("Particle summary statistics", "summary")
        self._window = weakref.ref(window)
        self.label = QLabel(NO_SAMPLES)
        self.label.setTextFormat(Qt.TextFormat.RichText)
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setWordWrap(True)
        self.label.setMinimumHeight(70)

        self._scroll = QScrollArea()
        self._scroll.setObjectName("summaryScroll")
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setWidgetResizable(True)
        self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet(
            "QScrollArea#summaryScroll, QScrollArea#summaryScroll > QWidget > QWidget"
            " { background: transparent; }")
        self._scroll.setWidget(self.label)
        QVBoxLayout(self).addWidget(self._scroll)
        self._fit_height()
        self.restore_fold()

    def _fit_height(self):
        """Fit the panel to its table, which scrolls sideways by itself in a narrow window."""
        bar = self._scroll.horizontalScrollBar().sizeHint().height()
        self._scroll.setFixedHeight(max(70, self.label.sizeHint().height()) + bar)

    def apply_theme(self):
        """Use the colours of the current theme."""
        self.setStyleSheet(groupbox_qss(theme.palette))
        self.label.setStyleSheet(summary_label_qss(theme.palette))
        self.refresh()

    def refresh(self):
        """Show the numbers again, after anything that they depend on changed."""
        self.label.setText(self._text())
        self._fit_height()

    def _text(self):
        """The table with the numbers, or what is missing to have them."""
        window = self._window()
        isotope = window.open_isotope
        if not window.data_by_sample:
            return NO_SAMPLES
        if isotope is None or window.current_sample is None:
            return NO_ISOTOPE
        found = summary_of(window, window.current_sample, isotope)
        if found is None:
            return NOT_DETECTED.format(isotope.name)

        cells = [("Element", isotope.name), ("Total Particles", found.particles),
                 ("Particles/mL", units.text(found.per_ml, "counts", ".5f"))]
        parts = ("Total", "Mean", "Median")
        cells += [(f"{part} Counts", units.text(value, "counts", ".5f")) for part, value in zip(parts, found.counts)]
        cells += [(f"{part} Mass ({units.unit('mass')})", units.text(units.convert(value, "mass"), "mass", ".5f"))
                  for part, value in zip(parts, found.mass)]
        cells += [("Mean Signal (counts)", units.text(found.mean_signal, "counts", ".5f")),
                  ("Background (counts)", units.text(found.background, "counts", ".5f")),
                  ("Threshold (counts)", units.text(found.threshold, "counts", ".5f")),
                  ("Detection Method", found.method),
                  ("% of All Elements", f"{found.share:.5f}%")]
        head = "".join(f"<th>{title}</th>" for title, _ in cells)
        body = "".join(f"<td>{value}</td>" for _, value in cells)
        empty = "" if found.particles else ' class="no-particles"'
        return (f"<style>{html_table_css(theme.palette)}</style>"
                f"<table><tr>{head}</tr><tr{empty}>{body}</tr></table>")
