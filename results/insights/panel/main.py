"""The Insights panel beside the results canvas."""

from __future__ import annotations

import logging

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QActionGroup
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from results.insights.context import gather_scope_data, invalidate_context_cache
from results.insights.panel.adding import AddingPart
from results.insights.panel.card import FindingCard
from results.insights.panel.cards import CardsPart
from results.insights.panel.describe import describe_scope, element_symbols
from results.insights.panel.menus import MenusPart, load_filter
from results.insights.panel.style import panel_qss
from results.insights.panel.widgets import RefreshButton, log_click
from results.insights.scope import AnalysisScope, resolve_scope
from results.insights.search import category_keys, node_type_keys
from results.insights.suggestion import NODE_TYPE_META, Suggestion
from results.insights.worker import SearchWorker, keep_worker
from tools.theme import theme as _theme
from utils.unit import units as app_units

_itk_log = logging.getLogger("IsotopeTrack.results.insights")


class InsightsPanel(MenusPart, CardsPart, AddingPart, QWidget):
    """Resizable pane that searches the data and lists what it finds.

    Embedded as the rightmost pane of the canvas splitter and hidden by default,
    toggled by the button from :func:`~results.insights.panel.toggle.insights_button`.

    The panel searches on its own: when it is shown, when the loaded samples or
    their replicate groups change, and when another plot type is picked. Every
    loaded sample and every element is searched, whatever is selected on the
    canvas. The plot types menu chooses which kinds of plot to search for;
    findings are listed under section headings, and each card builds its plot
    with only the samples and elements the finding is about.

    Use :func:`~results.insights.panel.toggle.add_insights_panel` to construct and attach one rather than
    instantiating this directly.
    """

    SCOPE_POLL_MS = 2500
    """How often a visible panel checks whether the loaded data changed."""
    MIN_WIDTH = 320
    DEFAULT_WIDTH = 400
    MIN_CANVAS = 320
    """Least width that opening the panel leaves to the canvas."""

    def __init__(self, scene, parent_window, parent=None):
        """Build the panel and subscribe it to theme and selection changes.

        Args:
            scene: The canvas scene to analyse and watch for changes.
            parent_window: Main window holding the loaded particle data.
            parent: Optional parent widget.
        """
        super().__init__(parent)
        self._scene = scene
        self._pw = parent_window
        self._worker: SearchWorker | None = None
        self._suggestions: list[Suggestion] = []
        self._found: list[Suggestion] = []
        self._ran: set[str] = set()
        self._pending: set[str] = set()
        self._scope: AnalysisScope | None = None
        self._retired: list[SearchWorker] = []
        self._filter: str | None = load_filter()
        self._focus = ""
        self._focus_symbols: list[str] = []
        self._node_number = 0
        self._node_auto = True
        self._node_list: tuple = ()
        self._cards: dict[tuple, FindingCard] = {}
        self._folded: set[str] = set()
        self._listed: list[QWidget] = []
        self._held = False
        self.setMinimumWidth(self.MIN_WIDTH)

        self._build_ui()
        self._apply_theme()
        self._theme_dc = _theme.connect_theme(lambda _: self._apply_theme())
        app_units.unitsChanged.connect(self._on_units_changed)

        self._poll = QTimer(self)
        self._poll.setInterval(self.SCOPE_POLL_MS)
        self._poll.timeout.connect(self._check_scope)

        try:
            scene.node_selection_changed.connect(self._on_scene_selection)
        except Exception:
            _itk_log.debug("[Insights] scene has no node_selection_changed signal")

    def _build_ui(self):
        """Assemble the header, scope summary, plot type menu and finding list."""
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self._hdr = QFrame()
        self._hdr.setObjectName("iHdr")
        head = QVBoxLayout(self._hdr)
        head.setContentsMargins(14, 12, 10, 10)
        head.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(6)
        titles = QVBoxLayout()
        titles.setSpacing(1)
        self._title_lbl = QLabel("Insights")
        self._title_lbl.setObjectName("iTitleLbl")
        self._count_lbl = QLabel("")
        self._count_lbl.setObjectName("iCountLbl")
        titles.addWidget(self._title_lbl)
        titles.addWidget(self._count_lbl)
        top.addLayout(titles)
        top.addStretch()
        self._refresh_btn = RefreshButton()
        self._refresh_btn.setObjectName("iRefreshBtn")
        self._refresh_btn.setFixedSize(28, 28)
        self._refresh_btn.setToolTip("Search again from scratch")
        self._refresh_btn.setCursor(Qt.PointingHandCursor)
        self._refresh_btn.clicked.connect(self._refresh_clicked)
        top.addWidget(self._refresh_btn, 0, Qt.AlignTop)
        head.addLayout(top)

        self._sample_lbl = QLabel("")
        self._sample_lbl.setObjectName("iScopeLbl")
        self._sample_lbl.setWordWrap(True)
        self._group_lbl = QLabel("")
        self._group_lbl.setObjectName("iScopeLbl")
        self._group_lbl.setWordWrap(True)
        head.addWidget(self._sample_lbl)
        head.addWidget(self._group_lbl)

        self._types_btn = QToolButton()
        self._types_btn.setObjectName("iTypesBtn")
        self._types_btn.setPopupMode(QToolButton.InstantPopup)
        self._types_btn.setCursor(Qt.PointingHandCursor)
        self._types_btn.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self._types_menu = QMenu(self._types_btn)
        group = QActionGroup(self._types_menu)
        group.setExclusive(True)
        self._all_action = self._types_menu.addAction("All plot types")
        self._all_action.setCheckable(True)
        group.addAction(self._all_action)
        self._all_action.triggered.connect(lambda: self._pick_filter(None))
        self._types_menu.addSeparator()
        self._type_actions = {}
        for key in node_type_keys():
            action = self._types_menu.addAction(NODE_TYPE_META[key])
            action.setCheckable(True)
            group.addAction(action)
            action.triggered.connect(lambda _checked=False, k=key: self._pick_filter(k))
            self._type_actions[key] = action
        self._sync_filter_actions()
        self._types_btn.setMenu(self._types_menu)
        self._focus_btn = QToolButton()
        self._focus_btn.setObjectName("iTypesBtn")
        self._focus_btn.setPopupMode(QToolButton.InstantPopup)
        self._focus_btn.setCursor(Qt.PointingHandCursor)
        self._focus_btn.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self._focus_btn.setToolTip("Search around one element: its correlations, isotope ratios, "
                                   "fixed ratios, companions, differences between groups and more")
        self._focus_menu = QMenu(self._focus_btn)
        self._focus_btn.setMenu(self._focus_menu)
        self._fill_focus_menu([])
        self._node_btn = QToolButton()
        self._node_btn.setObjectName("iTypesBtn")
        self._node_btn.setPopupMode(QToolButton.InstantPopup)
        self._node_btn.setCursor(Qt.PointingHandCursor)
        self._node_btn.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self._node_btn.setToolTip("Search one Single or Multi-Sample node, by the number shown on "
                                  "it; its plots connect straight to that node")
        self._node_menu = QMenu(self._node_btn)
        self._node_menu_stale = False
        self._node_menu.aboutToHide.connect(self._refill_node_menu_later)
        self._node_btn.setMenu(self._node_menu)
        self._fill_node_menu()
        types_row = QHBoxLayout()
        types_row.addWidget(self._node_btn)
        types_row.addWidget(self._types_btn)
        types_row.addWidget(self._focus_btn)
        types_row.addStretch()
        head.addLayout(types_row)
        root.addWidget(self._hdr)

        self._bar = QProgressBar()
        self._bar.setObjectName("iBar")
        self._bar.setRange(0, 0)
        self._bar.setFixedHeight(2)
        self._bar.setTextVisible(False)
        self._bar.setVisible(False)
        root.addWidget(self._bar)

        self._status = QLabel("")
        self._status.setObjectName("iStatus")
        self._status.setWordWrap(True)
        self._status.setVisible(False)
        root.addWidget(self._status)

        self._new_bar = QPushButton("")
        self._new_bar.setObjectName("iNewBar")
        self._new_bar.setCursor(Qt.PointingHandCursor)
        self._new_bar.setVisible(False)
        self._new_bar.clicked.connect(self._new_bar_clicked)
        root.addWidget(self._new_bar)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._card_w = QWidget()
        self._card_w.setObjectName("iCardW")
        self._card_layout = QVBoxLayout(self._card_w)
        self._card_layout.setContentsMargins(8, 4, 8, 12)
        self._card_layout.setSpacing(8)
        self._card_layout.addStretch()
        scroll.setWidget(self._card_w)
        root.addWidget(scroll, 1)
        self._scroll = scroll
        scroll.viewport().installEventFilter(self)

        self._chips = self._type_actions
        self._update_types_label()

    def _apply_theme(self):
        """Restyle the panel from the current theme palette."""
        self.setStyleSheet(panel_qss(_theme.palette))
        if self._suggestions:
            self._rebuild_cards()

    def _set_status(self, text: str):
        """Show a short progress line under the header, or hide it when empty."""
        self._status.setText(text)
        self._status.setVisible(bool(text))

    def scan(self, force: bool = False):
        """Search for whatever the picked plot types still need.

        Detectors already run against the current scope are not run again, so
        picking another plot type only pays for the detectors it adds. A change
        of loaded samples or replicate groups discards everything found so far.

        Args:
            force: Discard everything found so far and search again.
        """
        self._sync_nodes()
        scope = self._resolve()
        if force or self._scope is None or scope.key != self._scope.key:
            self._stop_worker()
            self._found, self._ran, self._pending = [], set(), set()
        self._scope = scope
        self._update_sample_strip(scope)

        if not scope.sample_names:
            self._stop_worker()
            self._bar.setVisible(False)
            self._set_status("")
            self._count_lbl.setText("")
            self._suggestions = []
            self._update_chip_counts()
            self._clear_cards()
            self._show_empty()
            return

        needed = set(category_keys()) - self._ran
        if not needed or needed <= self._pending:
            self._render()
            return

        self._stop_worker()
        self._pending = needed
        self._bar.setVisible(True)
        self._bar.setRange(0, 0)
        self._refresh_btn.setEnabled(False)
        self._count_lbl.setText("Searching…")
        if not self._found:
            self._clear_cards()
            where = (f"Searching node {scope.node_number}" if scope.origin == "node"
                     else "Searching every sample and element")
            self._show_placeholder(f"{where}. Findings appear here as each check finishes.")

        particles, sample_idx = gather_scope_data(self._scene, self._pw, scope)
        symbols = element_symbols(particles)
        if symbols != self._focus_symbols:
            if self._focus and self._focus not in symbols:
                self._focus = ""
            self._fill_focus_menu(symbols)
        order = [k for k in category_keys() if k in needed]
        self._worker = SearchWorker(scope, particles, sample_idx,
                                    categories=order, dedupe=False, focus=self._focus)
        self._worker.progress.connect(self._set_status)
        self._worker.partial.connect(
            lambda found, detector, key=scope.key: self._on_partial(found, detector, key))
        self._worker.results_ready.connect(
            lambda _found, keys=frozenset(needed), key=scope.key: self._on_done(keys, key))
        keep_worker(self._worker)
        self._worker.start()

    def _refresh_clicked(self):
        """Search again from scratch after the refresh button is pressed."""
        log_click("Insights: searched again from scratch")
        self.refresh()

    def _resolve(self) -> AnalysisScope:
        """The scope for the node being searched, or every loaded sample under "All"."""
        return resolve_scope(self._scene, self._pw, self._node_number, every=not self._node_number)

    def _on_units_changed(self, *_):
        """Write the findings again in the newly chosen units."""
        if self.isVisible():
            self.scan(force=True)

    def refresh(self):
        """Search everything again from scratch."""
        invalidate_context_cache()
        self.scan(force=True)

    def _check_scope(self):
        """Search again when the loaded samples or replicate groups have changed."""
        if not self.isVisible():
            return
        changed = self._sync_nodes()
        scope = self._resolve()
        if changed or self._scope is None or scope.key != self._scope.key:
            self.scan()

    def _on_scene_selection(self, *_):
        """Re-check the scope soon after the canvas changes."""
        if self.isVisible():
            QTimer.singleShot(400, self._check_scope)

    def _stop_worker(self):
        """Cancel any in-flight analysis and stop listening to it.

        Disconnecting matters as much as cancelling: a worker that has already
        passed its last abort check will still emit, and without this it would
        deliver results for the previous scope into the current panel.

        A cancelled worker is kept until its thread actually exits (see
        :meth:`_retire`).
        """
        w = self._worker
        self._pending = set()
        if w is None:
            return
        for signal in (w.progress, w.partial, w.results_ready):
            try:
                signal.disconnect()
            except (RuntimeError, TypeError):
                pass
        self._worker = None
        if not w.isFinished():
            w.cancel()
        self._retire(w)

    def _retire(self, w):
        """Keep a worker referenced until its thread has really ended.

        A worker hands over its results from inside its thread, before the
        thread ends. If the panel dropped its last reference then, the thread
        would hold the only one and free itself from within, and Qt aborts
        the application ("QThread: Destroyed while thread is still
        running"). The worker is kept in ``_retired`` and released by
        :meth:`_reap_retired` on the GUI thread once it has finished.

        Args:
            w: A worker, or ``None``.
        """
        if w is None or w in self._retired or w.isFinished():
            return
        self._retired.append(w)
        w.finished.connect(self._reap_retired)
        if w.isFinished():
            QTimer.singleShot(0, lambda: self._reap_retired(w))

    def _reap_retired(self, w=None):
        """Release a kept worker once its thread has fully exited.

        Runs on the GUI thread when the worker reports it has finished; the
        short wait covers the moment between that report and the thread's
        actual end.

        Args:
            w: The worker; the one that sent the finished signal when omitted.
        """
        w = w or self.sender()
        if w is None or w not in self._retired:
            return
        w.wait(2000)
        self._retired.remove(w)

    def _update_sample_strip(self, scope: AnalysisScope | None = None):
        """Describe which samples are searched and how they group into replicates.

        Args:
            scope: Scope to describe. Resolved from the scene when omitted.
        """
        if scope is None:
            scope = self._resolve()
        if not scope.sample_names:
            self._sample_lbl.setText(
                f"Node {scope.node_number} has no clustering of its input yet."
                if scope.clusters else
                f"Node {scope.node_number} has no loaded sample checked yet."
                if scope.origin == "node" else "No samples loaded yet.")
            self._group_lbl.setText("")
            self._group_lbl.setVisible(False)
            return
        first, second = describe_scope(scope)
        self._sample_lbl.setText(first)
        self._group_lbl.setText(second)
        self._group_lbl.setVisible(True)

    def _on_partial(self, suggestions: list[Suggestion], detector: str, scope_key: str):
        """Show one detector's findings as soon as it finishes.

        Args:
            suggestions: What the detector found.
            detector: The detector's key.
            scope_key: The scope the search was for. Results for a scope that
                is no longer current are dropped.
        """
        if self._scope is None or scope_key != self._scope.key or detector in self._ran:
            return
        self._found.extend(suggestions)
        self._ran.add(detector)
        self._render(searching=True)

    def _on_done(self, keys=frozenset(), scope_key: str = ""):
        """Finish a search and start another if more plot types were picked meanwhile.

        Args:
            keys: The detectors that ran.
            scope_key: The scope the search was for.
        """
        self._retire(self._worker)
        self._worker = None
        self._pending = set()
        self._bar.setVisible(False)
        self._set_status("")
        self._refresh_btn.setEnabled(True)
        if self._scope is None or (scope_key and scope_key != self._scope.key):
            return
        self._ran |= set(keys)
        self._render()
        if set(category_keys()) - self._ran:
            self.scan()

    def _flash_status(self, message: str, msec: int = 2600):
        """Show a transient message in the status line.

        Args:
            message: Text to show.
            msec: How long to leave it up.
        """
        self._set_status(message)
        QTimer.singleShot(msec, lambda: (
            self._set_status("") if self._status.text() == message else None
        ))

    def showEvent(self, event):
        """Start searching as soon as the panel is shown."""
        super().showEvent(event)
        self._poll.start()
        QTimer.singleShot(0, self.scan)

    def hideEvent(self, event):
        """Stop watching for data changes while hidden."""
        self._poll.stop()
        super().hideEvent(event)

    def closeEvent(self, event):
        """Release resources if the panel is ever closed directly."""
        self._teardown()
        super().closeEvent(event)

    def _teardown(self):
        """Drop the theme subscription and stop any running analysis.

        Safe to call more than once, since it may arrive from either the panel
        closing or the parent dialog finishing.
        """
        if getattr(self, "_torn_down", False):
            return
        self._torn_down = True
        self._poll.stop()
        try:
            self._theme_dc()
        except Exception:
            _itk_log.exception("[Insights] theme disconnect failed")
        try:
            app_units.unitsChanged.disconnect(self._on_units_changed)
        except (RuntimeError, TypeError):
            pass
        self._stop_worker()
