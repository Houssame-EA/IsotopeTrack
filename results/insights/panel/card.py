"""The card of one finding."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from results.insights.explain import explanation_for
from results.insights.panel.describe import isotope_markup
from results.insights.panel.evidence_strip import evidence_strip
from results.insights.panel.widgets import (
    DetailsButton,
    IsotopeTile,
    Strength,
    log_click,
)
from results.insights.suggestion import CATEGORY_META, NODE_TYPE_META, Suggestion
from ui.widgets.breaking_label import BreakingLabel

MOST_TILES = 5
"""Isotopes that are shown as tiles; more are only counted."""

SHORT_NAMES = {
    "figure_builder": "Figure",
    "correlation_matrix": "Matrix",
    "isotopic_ratio_plot": "Isotope ratio",
    "element_bar_chart_plot": "Bar chart",
    "element_composition_plot": "Composition",
    "single_multiple_element_plot": "Single/multiple",
}
"""Names of plots that are too long, or not clear, on a button."""

NARROW_BUTTON = 40
"""Least width of a button, in pixels; it gets a shorter text before that."""


class FindingCard(QFrame):
    """One finding in the panel.

    The isotopes the finding is about lead the card as periodic-table tiles,
    with how strong it is beside them; then the headline, the reasoning, the
    samples it covers, the evidence, and the buttons with what it can add.
    """

    def __init__(self, s: Suggestion, on_add, samples_text: str = "", on_figure=None,
                 parent=None, on_cluster=None):
        """Build a card for one suggestion.

        Args:
            s: The suggestion to display.
            on_add: Callback invoked with *s* when the add button is pressed.
            samples_text: Short description of the samples the finding covers.
            on_figure: Callback invoked with *s* to add the explained figure,
                or ``None`` when the finding has no figure design.
            parent: Optional parent widget.
            on_cluster: Callback invoked with *s* to explore a particle-type
                finding in the Clustering node; only particle-type cards
                show the button.
        """
        super().__init__(parent)
        self.finding = s
        self._on_add = on_add
        self._on_figure = on_figure
        self._on_cluster = on_cluster if s.category == "types" else None
        self._samples_text = samples_text
        self._details: QWidget | None = None
        self.setObjectName("insightCard")
        self._build()

    def _build(self):
        """Lay out the card's contents."""
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(6)
        root.addLayout(self._build_head())

        for text, name in ((self.finding.title, "iCardTitle"), (self.finding.reasoning, "iCardBody")):
            label = BreakingLabel(isotope_markup(text), name)
            label.setTextFormat(Qt.RichText)
            root.addWidget(label)
        label.setTextInteractionFlags(Qt.TextSelectableByMouse)

        if self._samples_text:
            root.addWidget(BreakingLabel(self._samples_text, "iMuted"))

        evidence = self.finding.evidence
        strip = evidence_strip(evidence) if evidence is not None else None
        if strip is not None:
            root.addWidget(strip)
        if evidence is not None and evidence.failed:
            root.addWidget(BreakingLabel(
                "Not seen in " + ", ".join(f"{c.label} ({c.value})" for c in evidence.failed), "iStripNote"))

        explanation = explanation_for(self.finding.explain_key, self.finding.category)
        if self.finding.details or explanation is not None:
            self._details_btn = DetailsButton()
            self._details_btn.clicked.connect(self._toggle_details)
            self._details = self._build_details(explanation)
            self._details.setVisible(False)
            root.addWidget(self._details)
        root.addLayout(self._build_foot())

    def _build_head(self):
        """The isotopes the finding is about, or its kind, and how strong it is."""
        head = QHBoxLayout()
        head.setSpacing(3)
        for name in self.finding.elements[:MOST_TILES]:
            head.addWidget(IsotopeTile(name))
        rest = len(self.finding.elements) - MOST_TILES
        if rest > 0 or not self.finding.elements:
            text = QLabel(f"+{rest}" if rest > 0 else CATEGORY_META[self.finding.category]["label"])
            text.setObjectName("iMuted")
            head.addWidget(text)
        head.addStretch()
        head.addWidget(Strength(self.finding.confidence), 0, Qt.AlignTop if self.finding.elements else Qt.AlignVCenter)
        return head

    def _build_foot(self):
        """The buttons: the details, the plot and the explained figure."""
        foot = self._foot = QHBoxLayout()
        foot.setSpacing(5)
        self._texts = {}
        if self._details is not None:
            foot.addWidget(self._details_btn)
        foot.addStretch()
        plot = NODE_TYPE_META.get(self.finding.node_type, "Plot")
        self._add_btn = self._button(
            f"+ {SHORT_NAMES.get(self.finding.node_type, plot)}", "+ Plot", "iAddBtn",
            f"{plot}: adds this plot to the canvas, with a selector that holds only these samples "
            "and elements", self._clicked)
        if self._on_cluster is not None:
            self._cluster_btn = self._button(
                "Clustering", "Cluster", "iFigureBtn",
                "Explore the types further: adds a Clustering node with a selector that holds these "
                "samples and elements", self._cluster_clicked)
            foot.addWidget(self._cluster_btn)
        foot.addWidget(self._add_btn)
        if self._on_figure is not None:
            self._figure_btn = self._button(
                "Explained figure", "Explained", "iFigureBtn",
                "Adds a Figure Builder figure, panels a to f with a legend, that tells this "
                "finding's story: the pattern, the evidence, what it means and its limits",
                self._figure_clicked)
            foot.addWidget(self._figure_btn)
        return foot

    def _button(self, text, short, name, tip, clicked):
        """A small button of the card, with a shorter text for a narrow panel."""
        button = QPushButton(text)
        button.setObjectName(name)
        button.setToolTip(tip)
        button.setMinimumWidth(NARROW_BUTTON)
        button.setCursor(Qt.PointingHandCursor)
        button.clicked.connect(clicked)
        self._texts[button] = text, short
        return button

    def resizeEvent(self, event):
        """Give the buttons the texts for which there is room."""
        super().resizeEvent(event)
        self._fit_buttons()

    def _fit_buttons(self):
        """Shorten the texts of the buttons when the card is too narrow for them."""
        margins = self.layout().contentsMargins()
        room = self.width() - margins.left() - margins.right()
        for place in (0, 1):
            for button, texts in self._texts.items():
                if button.isEnabled() and button.text() != texts[place]:
                    button.setText(texts[place])
            items = [item for item in (self._foot.itemAt(i).widget() for i in range(self._foot.count())) if item]
            if sum(item.sizeHint().width() + self._foot.spacing() for item in items) <= room:
                break

    def _build_details(self, explanation) -> QWidget:
        """Build the hidden details section: key numbers, then the explanation."""
        box = QFrame()
        box.setObjectName("iDetails")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(6)
        if self.finding.details:
            grid = QGridLayout()
            grid.setHorizontalSpacing(10)
            grid.setVerticalSpacing(2)
            for row, (label, value) in enumerate(self.finding.details):
                name = BreakingLabel(isotope_markup(str(label)), "iDetailKey")
                name.setTextFormat(Qt.RichText)
                val = BreakingLabel(isotope_markup(str(value)), "iDetailValue")
                val.setTextFormat(Qt.RichText)
                val.setTextInteractionFlags(Qt.TextSelectableByMouse)
                grid.addWidget(name, row, 0, Qt.AlignTop)
                grid.addWidget(val, row, 1, Qt.AlignTop)
            grid.setColumnStretch(1, 1)
            lay.addLayout(grid)
        if explanation is not None:
            for text in (explanation.found, explanation.meaning, explanation.check):
                para = BreakingLabel(isotope_markup(text), "iDetailText")
                para.setTextFormat(Qt.RichText)
                lay.addWidget(para)
        return box

    def _toggle_details(self):
        """Show or hide the details section."""
        if self._details is None:
            return
        shown = self._details.isHidden()
        log_click(f"Insights: {'showed' if shown else 'hid'} details of '{self.finding.title}'",
                  {"category": self.finding.category})
        self._details.setVisible(shown)
        self._details_btn.setChecked(shown)

    def _confirm(self, button, text):
        """Say on a button for a moment that it was done; its width stays."""
        before = button.text()
        button.setMinimumWidth(button.width())
        button.setText(text)
        button.setEnabled(False)

        def restore():
            """Put the button back as it was."""
            button.setText(before)
            button.setEnabled(True)
            button.setMinimumWidth(NARROW_BUTTON)
            self._fit_buttons()

        QTimer.singleShot(1400, button, restore)

    def _figure_clicked(self):
        """Add the explained figure, and confirm on the button."""
        log_click(f"Insights: added figure for '{self.finding.title}'",
                  {"category": self.finding.category, "samples": len(self.finding.samples or ())})
        self._on_figure(self.finding)
        self._confirm(self._figure_btn, "✓ Added")

    def _cluster_clicked(self):
        """Add a Clustering node for this particle-type finding."""
        log_click(f"Insights: explored '{self.finding.title}' in Clustering",
                  {"category": self.finding.category})
        self._on_cluster(self.finding)

    def _clicked(self):
        """Add the plot, and confirm on the button."""
        log_click(f"Insights: added plot for '{self.finding.title}'",
                  {"category": self.finding.category, "node_type": self.finding.node_type})
        self._on_add(self.finding)
        self._confirm(self._add_btn, "✓ Added")
