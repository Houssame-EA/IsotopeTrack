"""The window in which signals of several isotopes and samples are chosen, to look at them together."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from core.model import isotopes_of
from tools.theme import app_qss, theme
from ui.widgets.choice_list import ChoiceList
from ui.widgets.overlay import overlays

SAMPLE_COLORS = ("#1f77b4", "#d62728", "#2ca02c", "#ff7f0e", "#9467bd",
                 "#8c564b", "#e377c2", "#17becf", "#bcbd22", "#7f7f7f")
ISOTOPE_COLORS = ("#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd",
                  "#8c564b", "#e377c2", "#7f7f7f", "#bcbd22", "#17becf",
                  "#aec7e8", "#ffbb78", "#98df8a", "#ff9896", "#c5b0d5")

FEW = 8
"""Up to this many isotopes are all chosen at first; with more, only the open one."""


class MultiSignalDialog(QDialog):
    """Asks which samples and isotopes are shown together, and in which colours.

    One sample is drawn in the colours of the isotopes. Several samples are
    drawn in their own colours, from dark to light for one isotope after the
    other.
    """

    def __init__(self, window, before=None):
        """Build the window.

        Args:
            window (MainWindow): Window holding the project.
            before (dict | None): What :meth:`choice` gave the last time.
        """
        super().__init__(window)
        self.setWindowTitle("Multi-Signal Display")
        self.resize(760, 680)
        self.setMinimumSize(560, 420)
        before = before or {}
        self._isotopes = {isotope.name: isotope for isotope in sorted(isotopes_of(window.selected_isotopes))}
        opened = getattr(window.open_isotope, "name", None)
        start = (set(self._isotopes) if len(self._isotopes) <= FEW or opened not in self._isotopes
                 else {opened})

        self.samples = ChoiceList("Samples", "Search samples…")
        self.isotopes = ChoiceList("Isotopes", "Search isotopes…")
        for box, names, colors, chosen, used in (
                (self.samples, window.data_by_sample, SAMPLE_COLORS,
                 before.get("samples") or {window.current_sample}, before.get("sample_colors", {})),
                (self.isotopes, self._isotopes, ISOTOPE_COLORS,
                 before.get("isotopes") or start, before.get("isotope_colors", {}))):
            box.fill((name, used.get(name, colors[number % len(colors)]), name in chosen)
                     for number, name in enumerate(names))
            box.changed.connect(self._update)

        self._hint = QLabel()
        self._hint.setObjectName("fbHint")
        self._hint.setWordWrap(True)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        self.show_button = QPushButton()
        self.show_button.setObjectName("primaryBtn")
        self.show_button.setDefault(True)
        self.show_button.clicked.connect(self.accept)

        lists = QHBoxLayout()
        lists.setSpacing(12)
        lists.addWidget(self.samples, 1)
        lists.addWidget(self.isotopes, 1)
        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        bottom.addWidget(self._hint, 1)
        bottom.addWidget(cancel)
        bottom.addWidget(self.show_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 14)
        layout.setSpacing(12)
        layout.addLayout(lists, 1)
        layout.addLayout(bottom)

        theme.themeChanged.connect(self._apply_theme)
        self._apply_theme()
        self._update()

    def _apply_theme(self, *_):
        p = theme.palette
        self.setStyleSheet(app_qss(p) + f"""
            QFrame#choiceCard {{ background: {p.bg_secondary}; border: 1px solid {p.border_subtle};
                                border-radius: 10px; }}
            QLabel#choiceTitle {{ font-size: 13px; font-weight: 600; }}
            QLabel#choiceCount {{ color: {p.text_muted}; font-size: 11px; }}
            QToolButton#choiceLink {{ color: {p.accent}; border: none; padding: 2px 6px;
                                     font-weight: 600; }}
            QToolButton#choiceLink:hover {{ background: {p.bg_hover}; }}
            QListWidget#choiceRows {{ background: transparent; border: none; outline: none; }}
        """)

    def _update(self):
        """Say what will be drawn, and in which colours."""
        samples, isotopes = len(self.samples.chosen()), len(self.isotopes.chosen())
        signals = samples * isotopes
        self.samples.use_colors(samples > 1)
        self.isotopes.use_colors(samples <= 1)
        self.show_button.setEnabled(signals > 0)
        self.show_button.setText(f"Show {signals} signal{'s' if signals > 1 else ''}" if signals
                                 else "Show signals")
        if not signals:
            text = "Choose at least one sample and one isotope."
        elif samples == 1:
            text = "Each isotope has its own color. Click a color to change it."
        elif isotopes == 1:
            text = "Each sample has its own color. Click a color to change it."
        else:
            text = "Each sample has its own color, from dark to light for the isotopes."
        self._hint.setText(text)

    def keyPressEvent(self, event):
        """Show the signals with Enter, also while a list has the focus."""
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.show_button.isEnabled():
            self.accept()
        else:
            super().keyPressEvent(event)

    def choice(self):
        """What was chosen, to start with it the next time.

        Returns:
            dict: Names of the samples and isotopes, and the colours by name.
        """
        return {"samples": {name for name, _ in self.samples.chosen()},
                "isotopes": {name for name, _ in self.isotopes.chosen()},
                "sample_colors": self.samples.colors(), "isotope_colors": self.isotopes.colors()}

    def signals(self):
        """The signals to draw.

        Returns:
            list[ui.widgets.overlay.Overlay]: In the order of the legend.
        """
        return overlays(self.samples.chosen(),
                        [(self._isotopes[name], color) for name, color in self.isotopes.chosen()])
