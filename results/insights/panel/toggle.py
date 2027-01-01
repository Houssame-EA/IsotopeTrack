"""The panel in the window of the canvas, and the button that opens it."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QPushButton, QSplitter

from results.insights.panel.main import InsightsPanel
from results.insights.panel.widgets import log_click
from tools.theme import theme as _theme


def add_insights_panel(canvas_dialog, splitter: QSplitter) -> InsightsPanel:
    """Append a :class:`~results.insights.panel.main.InsightsPanel` as the rightmost pane of *splitter*.

    The panel starts hidden. Teardown is hung off the dialog's ``finished``
    signal, because a widget inside a splitter never receives ``closeEvent``
    and the theme subscription would otherwise outlive the panel.

    Call from ``CanvasResultsDialog._build()`` after the splitter has its
    palette and canvas panes::

        self.insights_panel = add_insights_panel(self, splitter)
        splitter.setSizes([240, 820, 0])

        self._insights_btn = insights_button(self, splitter)
        hl.addWidget(self._insights_btn)

    Args:
        canvas_dialog: The dialog owning the canvas and splitter.
        splitter: Splitter to append the panel to.

    Returns:
        The panel, also assign it to ``canvas_dialog.insights_panel`` so the
        toggle button can find it.
    """
    panel = InsightsPanel(
        scene=canvas_dialog.canvas.scene,
        parent_window=canvas_dialog.parent,
        parent=canvas_dialog,
    )
    panel.setVisible(False)
    splitter.addWidget(panel)
    splitter.setCollapsible(splitter.indexOf(panel), False)

    if hasattr(canvas_dialog, "finished"):
        canvas_dialog.finished.connect(panel.stop)
    return panel


def insights_button(canvas_dialog, splitter: QSplitter) -> QPushButton:
    """Create the header button that shows and hides the insights panel.

    The button label reflects the current state, and the panel's last width is
    remembered so reopening restores it rather than snapping to a default.

    Args:
        canvas_dialog: The dialog holding ``insights_panel``.
        splitter: The splitter the panel lives in.

    Returns:
        The toggle button, ready to add to the header layout.
    """

    def _toggle():
        """Show or hide the panel, resizing the splitter to match."""
        panel = canvas_dialog.insights_panel
        log_click("Closed Insights" if panel.isVisible() else "Opened Insights")
        if panel.isVisible():
            width = splitter.sizes()[-1]
            if width >= panel.MIN_WIDTH:
                canvas_dialog._insights_prev_w = width
            panel.setVisible(False)
            btn.setText("✦  Insights")
            btn.setToolTip("Open Insights")
        else:
            panel.setVisible(True)
            _open_sizes()
            QTimer.singleShot(0, _open_sizes)
            btn.setText("✦  Insights  ‹")
            btn.setToolTip("Close Insights")

    def _open_sizes():
        """Give the open panel a usable width, taken from the canvas.

        The remembered width is used when there is one, never less than the
        panel's minimum, and the canvas keeps at least
        :attr:`~results.insights.panel.main.InsightsPanel.MIN_CANVAS` pixels. Run once straight away
        and once after Qt has laid out the newly shown panel, because the
        splitter can otherwise squeeze it back to a sliver.
        """
        panel = canvas_dialog.insights_panel
        if not panel.isVisible():
            return
        sizes = splitter.sizes()
        total = sum(sizes) or splitter.width()
        fixed = sum(sizes[:-2])
        room = max(0, total - fixed - panel.MIN_CANVAS)
        wanted = max(panel.MIN_WIDTH,
                     getattr(canvas_dialog, "_insights_prev_w", 0) or panel.DEFAULT_WIDTH)
        width = max(panel.MIN_WIDTH, min(wanted, room)) if room else panel.MIN_WIDTH
        if abs(sizes[-1] - width) <= 2:
            return
        new_sizes = list(sizes)
        new_sizes[-1] = width
        new_sizes[-2] = max(1, total - fixed - width)
        splitter.setSizes(new_sizes)

    def _style():
        """Apply the current theme palette to the button."""
        p = _theme.palette
        btn.setStyleSheet(f"""
            QPushButton {{
                background: {p.accent_soft}; color: {p.accent};
                border: 1px solid {p.accent}; border-radius: 6px;
                padding: 0 14px; font-size: 11px; font-weight: 700;
            }}
            QPushButton:hover {{
                background: {p.accent_hover}; color: {p.text_inverse};
            }}
            QPushButton:pressed {{
                background: {p.accent_pressed}; color: {p.text_inverse};
            }}
        """)

    btn = QPushButton("✦  Insights")
    btn.setFixedHeight(30)
    btn.setCursor(Qt.PointingHandCursor)
    btn.setToolTip("Open Insights")
    _style()
    forget_theme = _theme.connect_theme(lambda _: _style())
    btn.destroyed.connect(lambda *_: forget_theme())
    btn.clicked.connect(_toggle)
    return btn
