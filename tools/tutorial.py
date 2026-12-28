from PySide6.QtWidgets import (
    QDialog, QTabWidget, QVBoxLayout, QPushButton,
    QLabel, QScrollArea, QWidget, QLineEdit, QListWidget, QListWidgetItem,
)
from PySide6.QtCore import Qt
import re

from tools.theme import theme
from ui.lazy_page import LazyPage
import logging
_itk_log = logging.getLogger("IsotopeTrack.tools.tutorial")


# ---------------------------------------------------------------------------
#  Helpers
# ---------------------------------------------------------------------------
def _section(html: str) -> QLabel:
    """Rich-text section label with consistent styling."""
    lbl = QLabel(html)
    lbl.setWordWrap(True)
    lbl.setOpenExternalLinks(True)
    lbl.setTextFormat(Qt.RichText)
    lbl.setAlignment(Qt.AlignTop | Qt.AlignLeft)
    lbl.setStyleSheet(f"font-size:13px; line-height:1.5; color:{theme.palette.text_primary};")
    return lbl


def _scroll_tab(*widgets) -> QScrollArea:
    """Wrap a list of widgets in a scrollable tab."""
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QScrollArea.NoFrame)

    scroll.viewport().setAutoFillBackground(False)

    content = QWidget()
    content.setObjectName("tutorialContent")
    content.setAutoFillBackground(True)
    lay = QVBoxLayout(content)
    lay.setContentsMargins(20, 16, 20, 24)
    lay.setSpacing(10)

    for w in widgets:
        lay.addWidget(w)
    lay.addStretch()

    scroll.setWidget(content)
    return scroll


def _hr() -> QLabel:
    """Return a horizontal-rule label for separating sections.

    Returns:
        QLabel: Rich-text label rendering a horizontal rule.
    """
    lbl = QLabel("<hr>")
    lbl.setTextFormat(Qt.RichText)
    return lbl


# ---------------------------------------------------------------------------
#  User guide dialog
# ---------------------------------------------------------------------------
class UserGuideDialog(QDialog):
    """
    User guide dialog — content mirrors the IsotopeTrack README.
    """

    def __init__(self, parent=None):
        """Build the user-guide dialog and all its tabs.

        Args:
            parent (QWidget | None): Parent widget.
        """
        super().__init__(parent)
        self.setWindowTitle("IsotopeTrack — User Guide")
        self.resize(820, 740)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        self._search_index = []
        self._search_box = QLineEdit()
        self._search_box.setPlaceholderText(
            "Search the whole guide…  (e.g. threshold, dilution, sigma)")
        self._search_box.setClearButtonEnabled(True)
        self._search_box.textChanged.connect(self._on_search_changed)
        layout.addWidget(self._search_box)

        self._search_results = QListWidget()
        self._search_results.setVisible(False)
        self._search_results.setMaximumHeight(180)
        self._search_results.itemClicked.connect(self._on_result_clicked)
        layout.addWidget(self._search_results)

        self._tabs = QTabWidget()
        self._tabs.setUsesScrollButtons(True)
        self._tabs.addTab(self._tab_overview(), "Overview")
        self._tabs.addTab(self._tab_workflow(), "Workflow")
        self._add_interactive_sections()

        layout.addWidget(self._tabs)

        btn = QPushButton("Close")
        btn.setFixedWidth(90)
        btn.clicked.connect(self.accept)
        layout.addWidget(btn, alignment=Qt.AlignRight)

        theme.themeChanged.connect(self.apply_theme)
        self.apply_theme()

    def apply_theme(self):
        """Apply the currently active theme palette."""
        p = theme.palette
        self.setStyleSheet(f"""
            QDialog {{
                background-color: {p.bg_primary};
                color: {p.text_primary};
            }}
            QWidget {{
                color: {p.text_primary};
            }}
            QLabel {{
                color: {p.text_primary};
                background-color: transparent;
            }}
            /* The inner widget inside each tab's QScrollArea — without
               this, macOS paints it with its default white surface and
               the tab body stays bright even in dark mode. */
            QWidget#tutorialContent {{
                background-color: {p.bg_secondary};
                color: {p.text_primary};
            }}
            /* The scroll area's viewport is the widget between the scroll
               area and the content — on macOS this one paints white by
               default and hides whatever the content widget is doing. */
            QScrollArea > QWidget > QWidget {{
                background-color: {p.bg_secondary};
            }}
            QTabWidget::pane {{
                border: 1px solid {p.border};
                background-color: {p.bg_secondary};
                border-radius: 6px;
            }}
            QTabBar::tab {{
                background-color: {p.bg_tertiary};
                color: {p.text_secondary};
                border: 1px solid {p.border};
                padding: 8px 14px;
                margin-right: 2px;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
            }}
            QTabBar::tab:selected {{
                background-color: {p.bg_secondary};
                color: {p.accent};
                font-weight: 600;
                border-bottom: 1px solid {p.bg_secondary};
            }}
            QTabBar::tab:hover:!selected {{
                background-color: {p.bg_hover};
            }}
            QScrollArea {{
                border: none;
                background-color: {p.bg_secondary};
            }}
            QScrollBar:vertical {{
                background: {p.bg_secondary};
                width: 10px;
                border: none;
            }}
            QScrollBar::handle:vertical {{
                background: {p.border};
                border-radius: 5px;
                min-height: 20px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: {p.text_muted};
            }}
            QScrollBar::add-line:vertical,
            QScrollBar::sub-line:vertical {{
                height: 0;
            }}
            QPushButton {{
                background-color: {p.accent};
                color: {p.text_inverse};
                border: none;
                border-radius: 6px;
                padding: 6px 16px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                background-color: {p.accent_hover};
            }}
            QLineEdit {{
                background-color: {p.bg_tertiary};
                color: {p.text_primary};
                border: 1px solid {p.border};
                border-radius: 6px;
                padding: 6px 10px;
                font-size: 13px;
            }}
            QLineEdit:focus {{
                border: 1px solid {p.accent};
            }}
            QListWidget {{
                background-color: {p.bg_tertiary};
                color: {p.text_primary};
                border: 1px solid {p.border};
                border-radius: 6px;
                font-size: 12px;
            }}
            QListWidget::item {{
                padding: 5px 8px;
            }}
            QListWidget::item:hover {{
                background-color: {p.bg_hover};
            }}
            QListWidget::item:selected {{
                background-color: {p.accent};
                color: {p.text_inverse};
            }}
        """)
        self._refresh_section_styles()

    def _refresh_section_styles(self):
        """Restyle all _section() labels to use the current palette."""
        for lbl in self.findChildren(QLabel):
            if lbl.textFormat() == Qt.RichText:
                p = theme.palette
                lbl.setStyleSheet(
                    f"font-size:13px; line-height:1.5; "
                    f"color:{p.text_primary}; background:transparent;"
                )

    def closeEvent(self, event):
        """Disconnect theme signals when the dialog closes.

        Args:
            event (QCloseEvent): Close event from Qt.
        """
        try:
            theme.themeChanged.disconnect(self.apply_theme)
        except (TypeError, RuntimeError):
            _itk_log.exception("Handled exception in closeEvent")
        super().closeEvent(event)

    # ------------------------------------------------------------------ #
    # Tab: Overview
    # ------------------------------------------------------------------ #
    def _tab_overview(self):
        """Build the Overview tab.

        Returns:
            QScrollArea: Scrollable tab widget with overview content.
        """
        return _scroll_tab(
            _section("""
            <h2>IsotopeTrack v1.16.0</h2>
            <p>Software application for analyzing single particle
            ICP-ToF-MS (Inductively Coupled Plasma Time-of-Flight Mass Spectrometry) data.</p>

            <h3>Key Features</h3>
            <ul>
              <li>Nu Vitesse folders (<code>run.info</code>), TOFWERK files (.h5), CSV, text and Excel files</li>
              <li>Particle detection for every isotope, with an automatic method</li>
              <li>Particles with several elements, with two ways to put their peaks together</li>
              <li>Warnings about signal drift, saturation and closed masses, with a suggestion</li>
              <li>Ionic calibration and three methods for the transport rate</li>
              <li>Results canvas with figures, clustering, Insights and a Figure Builder</li>
              <li>Export of all data, statistics and figures</li>
            </ul>

            <h3>System Requirements</h3>
            <table cellspacing="6">
              <tr>
                <td><b>macOS</b></td>
                <td>macOS 14.0 (Sonoma) or later &nbsp;·&nbsp;
                    Apple Silicon (M1/M2/M3/M4/M5) recommended &nbsp;·&nbsp;
                    4 GB RAM (8 GB recommended)</td>
              </tr>
              <tr>
                <td><b>Windows</b></td>
                <td>Windows 10 (64-bit) or later &nbsp;·&nbsp;
                    4 GB RAM (8 GB recommended)</td>
              </tr>
            </table>

            <h3>Citation</h3>
            <p>When using IsotopeTrack in your work, please cite:</p>
            <blockquote>
              Ahabchane H, Goodman A, Hadioui M, Wilkinson K.
              <i>IsotopeTrack: A fast and flexible application for the analysis of
              SP-ICP-TOF-MS datasets.</i>
              Environmental Chemistry 2026; EN25111.<br>
              <a href="https://doi.org/10.1071/EN25111">https://doi.org/10.1071/EN25111</a>
            </blockquote>
            """),
        )

    # ------------------------------------------------------------------ #
    # Guide-wide search                                                    #
    # ------------------------------------------------------------------ #
    def _add_interactive_sections(self):
        """Add a tab per section of guide_content, and index them for search.

        A section is built when its tab is first shown. The search index comes
        from the content itself: display path, tab positions, region id and
        lowercase searchable text of every region.
        """
        try:
            from tools.interactive_guide import build_section_widget
            from tools.guide_content import SECTIONS
        except Exception:
            _itk_log.exception("Could not load the interactive guide sections")
            return
        for section in SECTIONS:
            title, pages = section["title"], section["pages"]
            top = self._tabs.addTab(
                LazyPage(lambda section=section: build_section_widget(section)), title.replace("&", "&&"))
            for inner, page in enumerate(pages):
                for spot in page["hotspots"]:
                    text = " ".join((
                        title, page["title"], spot["title"],
                        re.sub(r"<[^>]+>", " ", spot["body"]))).lower()
                    self._search_index.append(dict(
                        display=(f"{title}  ›  {page['title']}"
                                 f"  ›  {spot['title']}"),
                        top=top, inner=inner if len(pages) > 1 else -1,
                        spot_id=spot["id"], text=text))

    def _on_search_changed(self, text):
        """Filter the search index and show matching regions.

        Args:
            text (str): Current search-box text.
        """
        query = text.strip().lower()
        self._search_results.clear()
        if len(query) < 2:
            self._search_results.setVisible(False)
            return
        words = query.split()
        matches = [e for e in self._search_index
                   if all(w in e["text"] for w in words)]
        for entry in matches[:15]:
            item = QListWidgetItem(entry["display"])
            item.setData(Qt.UserRole, entry)
            self._search_results.addItem(item)
        if not matches:
            item = QListWidgetItem("No matches — try another word")
            item.setFlags(Qt.NoItemFlags)
            self._search_results.addItem(item)
        self._search_results.setVisible(True)

    def _on_result_clicked(self, item):
        """Navigate to the clicked search result.

        Args:
            item (QListWidgetItem): The clicked result item.
        """
        entry = item.data(Qt.UserRole)
        if not entry:
            return
        self._tabs.setCurrentIndex(entry["top"])
        page = self._tabs.widget(entry["top"]).content()
        if entry["inner"] >= 0:
            page.setCurrentIndex(entry["inner"])
            page = page.widget(entry["inner"]).content()
        page.show_hotspot(entry["spot_id"])
        self._search_results.setVisible(False)

    # ------------------------------------------------------------------ #
    # Tab: Workflow                                                         #
    # ------------------------------------------------------------------ #
    def _tab_workflow(self):
        """Build the Workflow tab.

        Returns:
            QScrollArea: Scrollable tab widget with the recommended
            step-by-step workflow.
        """
        return _scroll_tab(
            _section("""
            <h2>Recommended Workflow</h2>

            <h3>1 · Load the samples</h3>
            <p>Click <b>Import Data</b> in the sidebar or in the <i>File</i> menu.
            Load all samples that belong together at once, so that they have the
            same parameters.</p>

            <h3>2 · Choose the isotopes</h3>
            <p>Click <b>Add/Edit Elements</b> and select them in the periodic table.
            The calibration windows get them too.</p>

            <h3>3 · Look at the warnings</h3>
            <p>A small blue button at the top right says when a signal drifts, when
            particles are too high for the detector, or when a mass was closed for
            some time. Click it to read the message and its suggestion. Nothing is changed by itself.</p>

            <h3>4 · Ionic calibration (Sensitivity)</h3>
            <p>Load the standards and type their concentrations. The app fits three
            kinds of lines and uses the one through zero until you choose another
            one, or <b>Auto (Best R²)</b>. <code>-1</code> leaves a standard out.</p>

            <h3>5 · Transport rate</h3>
            <p>Use one of three methods: liquid weight, mass based or number based.
            <b>Show Calibration Info</b> sets which ones are used; the app takes
            their average.</p>

            <h3>6 · Mass fraction, density and dilution</h3>
            <p>In the <i>Tools</i> menu, say which compound each element belongs to,
            and how much each sample was diluted.</p>

            <h3>7 · Detect the particles</h3>
            <p>Start with the <b>Automatic</b> method. Change parameters in the table,
            or for many samples and elements with <b>Batch Edit Parameters</b>. Then
            click <b>Detect Peaks</b>, zoom in on the plot and check some particles.</p>

            <h3>8 · Look at the results</h3>
            <p>Click <b>Results</b> and connect samples to figures on the canvas, or
            let <b>Insights</b> look for what stands out.</p>

            <h3>9 · Export</h3>
            <p>Write a <b>summary file</b> (all samples and elements, statistics,
            concentrations, calibration) and/or <b>sample files</b> (every particle).</p>
            """),
        )

