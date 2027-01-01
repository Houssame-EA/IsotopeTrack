"""The window with the results canvas, its palette and the Insights."""

import logging

import qtawesome as qta
from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from results.canvas.actions import log_action
from results.canvas.palette import NodePalette, PaletteGrip
from results.canvas.style import DS, chrome_style, keys
from results.canvas.view import CanvasView
from results.insights.panel.toggle import add_insights_panel, insights_button
from tools import window_glass
from tools.theme import theme as _app_theme
from widget.windows import release_window

_itk_log = logging.getLogger("IsotopeTrack.results.canvas.window")


class CanvasResultsDialog(QDialog):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent = parent
        self.setWindowTitle("IsotopeTrack — Workflow Builder")
        self.setMinimumSize(1300, 780)
        self.setObjectName("canvasResultsDialog")
        window_glass.attach(self, self._on_glass_active)
        self._apply_chrome_theme()
        _app_theme.themeChanged.connect(self._apply_chrome_theme)
        self._build()
        self._apply_chrome_theme()
        try:
            from tools.memory_probe import watch_canvas
            watch_canvas(self)
        except Exception:
            _itk_log.exception("Could not start the canvas memory readings")
        log_action('NEW_WINDOW', 'Opened Workflow Builder canvas',
                       {'dialog': 'CanvasResultsDialog'})
    def batched_windows(self):
        """list[MainWindow]: The windows that the Batch Windows nodes take, also closed ones."""
        found = []
        for node in self.canvas.scene.node_items:
            if node.node_type == "batch_sample_selector":
                found += [window for window in node.selected_windows if window not in found]
        return found

    def refresh_data(self, changed_samples=None):
        """Update the nodes that use samples whose results changed.

        The canvas window is kept between Results clicks, and its nodes only
        receive data when they are linked. After detection, the linear-range
        filter or a calibration changes the particles, the sample, Multi-Sample
        and Batch nodes that use the changed samples recalculate in the
        background and pass their new data on to the nodes they feed.

        Args:
            changed_samples (set | None): Changed sample names; every sample
                when None.
        """
        try:
            self.canvas.scene.refresh_sources(changed_samples, self._show_refresh_progress)
        except RuntimeError:
            _itk_log.exception("Could not refresh the canvas after the results changed")

    def end(self):
        """Close for good: let go of the particles in the nodes, and free the window."""
        self.close()
        self.insights_panel.stop()
        self.canvas.scene.end()
        release_window(self)

    def _show_refresh_progress(self, remaining, total):
        """Show in the status bar how many nodes are still updating.

        Args:
            remaining (int): Nodes still calculating.
            total (int): Nodes being updated.
        """
        self.progress.setVisible(bool(remaining))
        self.progress.setRange(0, max(total, 1))
        self.progress.setValue(total - remaining)
        if total == 0:
            self.status_label.setText("No node uses the changed samples")
        elif remaining:
            self.status_label.setText(f"Updating nodes… {total - remaining}/{total}")
        else:
            self.status_label.setText(f"Updated {total} node(s)")

    def _apply_chrome_theme(self):
        """Re-style the dialog chrome and its header controls for the current theme.

        The header buttons and title carry their own stylesheets, so they are
        re-applied here too; otherwise they keep the colours of the theme
        that was active when the window opened.
        """
        try:
            self.setStyleSheet(chrome_style(getattr(self, '_glass_active', False)))
            for btn in getattr(self, '_tool_buttons', []):
                btn.setStyleSheet(self._tool_btn_style())
            for btn, icon in getattr(self, '_zoom_icons', []):
                btn.setIcon(qta.icon(icon, color=_app_theme.palette.text_primary))
            arr = getattr(self, '_arrange_btn', None)
            if arr is not None:
                arr.setStyleSheet(self._tool_btn_style() + "QPushButton { font-size: 12px; padding: 0 10px; }")
                arr.setIcon(qta.icon('fa6s.wand-magic-sparkles', color=_app_theme.palette.text_primary))
            pbtn = getattr(self, '_palette_btn', None)
            if pbtn is not None:
                pbtn.setIcon(qta.icon('mdi6.dock-left', color=_app_theme.palette.text_primary))
                pbtn.setStyleSheet(
                    "QPushButton { border: none; border-radius: 6px; padding: 4px;"
                    " background: transparent; }"
                    f"QPushButton:hover {{ background: {_app_theme.palette.bg_hover}; }}")
            logo = getattr(self, '_logo', None)
            if logo is not None:
                logo.setStyleSheet(self._logo_style())
            sep = getattr(self, '_header_sep', None)
            if sep is not None:
                sep.setStyleSheet(f"background: {_app_theme.palette.border}; margin: 8px 12px;")
        except RuntimeError:
            pass

    @staticmethod
    def _logo_style():
        return (f"color: {_app_theme.palette.text_primary};"
                f" font-size: 16px; font-weight: 700;"
                f" font-family: '{DS.FONT_FAMILY}';")

    def _on_glass_active(self, inset):
        """Frosted backdrop is on: let the palette column run up under the window buttons.

        The node-list toggle moves into the title row, just right of the window buttons.
        """
        self._palette_top.setFixedHeight(inset)
        self.palette.set_glass(True)
        if inset:
            size = self._palette_btn.width()
            x, y = 78, max(0, (inset - size) // 2)
            geo = window_glass.window_buttons_geometry(self)
            if geo is not None:
                x = int(round(geo[0] + 12))
                y = max(0, int(round(geo[1] - size / 2)))
            self._palette_btn.setParent(self)
            self._palette_btn.move(x, y)
            self._palette_btn.show()
            self._palette_btn.raise_()
        self._apply_chrome_theme()

    _PALETTE_MIN = 150
    _PALETTE_BREATHING = 24
    _PALETTE_CLOSE_PULL = 40
    _INSIGHTS_MAX = 640
    _PALETTE_DEFAULT = 240
    _PALETTE_KEY = "ui/canvas_palette_width"

    def _palette_max_width(self):
        """Widest useful node list: every name visible, nothing more."""
        return max(self._PALETTE_MIN,
                   self.palette.required_width() + self._palette_grip.width() + self._PALETTE_BREATHING)

    def _set_palette_width(self, width):
        """Resize the node list, kept between the minimum and the all-names-visible width."""
        width = int(max(self._PALETTE_MIN, min(width, self._palette_max_width())))
        self._palette_frame.setFixedWidth(width)
        return width

    def _restore_palette_width(self):
        """Apply the width chosen last time, once the buttons know their size."""
        from PySide6.QtCore import QSettings
        try:
            saved = int(QSettings("IsotopeTrack", "IsotopeTrack").value(
                self._PALETTE_KEY, self._PALETTE_DEFAULT))
        except (TypeError, ValueError):
            saved = self._PALETTE_DEFAULT
        self._set_palette_width(saved)

    def _save_palette_width(self):
        """Remember the node list width for the next time the canvas opens."""
        from PySide6.QtCore import QSettings
        QSettings("IsotopeTrack", "IsotopeTrack").setValue(
            self._PALETTE_KEY, self._palette_frame.width())

    def _on_insights_dragged(self, _pos, _index):
        """Dragging the Insights edge past its minimum closes it, like its button."""
        panel = self.insights_panel
        if panel.isVisible() and self._insights_splitter.sizes()[-1] == 0:
            self._insights_btn.click()

    def _toggle_palette(self):
        """Show or hide the node list; nodes stay reachable from the right-click menu."""
        from PySide6.QtCore import QSettings
        visible = not self._palette_frame.isVisible()
        self._palette_frame.setVisible(visible)
        self._palette_btn.raise_()
        QSettings("IsotopeTrack", "IsotopeTrack").setValue("ui/canvas_palette_visible", visible)

    def _restore_panels(self):
        """Reopen the node list and Insights as they were left last time."""
        from PySide6.QtCore import QSettings
        settings = QSettings("IsotopeTrack", "IsotopeTrack")

        def _flag(key, default):
            return str(settings.value(key, default)).lower() not in ("false", "0")

        self._restore_palette_width()
        if not _flag("ui/canvas_palette_visible", True):
            self._palette_frame.setVisible(False)
        try:
            width = int(settings.value("ui/canvas_insights_width", 0))
        except (TypeError, ValueError):
            width = 0
        if width:
            self._insights_prev_w = width
        if _flag("ui/canvas_insights_visible", False) and not self.insights_panel.isVisible():
            self._insights_btn.click()

    def _save_insights_state(self):
        """Remember whether Insights is open and how wide it is."""
        from PySide6.QtCore import QSettings
        settings = QSettings("IsotopeTrack", "IsotopeTrack")
        panel = self.insights_panel
        settings.setValue("ui/canvas_insights_visible", panel.isVisible())
        if panel.isVisible():
            width = self._insights_splitter.sizes()[-1]
            if width >= panel.MIN_WIDTH:
                settings.setValue("ui/canvas_insights_width", width)

    def _build(self):
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        pf = QFrame()
        pf.setObjectName("chromePalette")
        self._palette_frame = pf
        frame_row = QHBoxLayout(pf)
        frame_row.setContentsMargins(0, 0, 0, 0)
        frame_row.setSpacing(0)
        column = QWidget()
        pl = QVBoxLayout(column)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.setSpacing(0)
        self._palette_top = QWidget()
        self._palette_top.setFixedHeight(0)
        pl.addWidget(self._palette_top)
        self.palette = NodePalette(self.parent)
        pl.addWidget(self.palette)
        frame_row.addWidget(column, 1)
        self._palette_grip = PaletteGrip(self)
        frame_row.addWidget(self._palette_grip)
        outer.addWidget(pf)
        QTimer.singleShot(0, self._restore_panels)
        self._set_palette_width(self._PALETTE_DEFAULT)

        main = QWidget()
        main.setObjectName("chromeMain")
        outer.addWidget(main, 1)
        root = QVBoxLayout(main)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
    
        # ── header bar ─────────────────────────────────────────────────────
        hdr = QFrame()
        hdr.setObjectName("chromeHeader")
        hdr.setFixedHeight(52)
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(16, 0, 16, 0)
    
        self._palette_btn = QPushButton()
        self._palette_btn.setObjectName("paletteToggle")
        self._palette_btn.setFixedSize(28, 28)
        self._palette_btn.setIconSize(QSize(20, 20))
        self._palette_btn.setToolTip("Show or hide the node list")
        self._palette_btn.clicked.connect(self._toggle_palette)
        hl.addWidget(self._palette_btn)
        hl.addStretch()
    
        def _zoom_out():
            self.canvas.set_zoom(self.canvas._zoom / 1.2)
        def _zoom_in():
            self.canvas.set_zoom(self.canvas._zoom * 1.2)
        def _fit():
            self.canvas.fit_content()
    
        zm = QPushButton()
        zm.setIcon(qta.icon('fa6s.minus', color=_app_theme.palette.text_primary))
        zm.setToolTip("Zoom out (Cmd/Ctrl + scroll, or pinch)")
        zm.setFixedSize(30, 30)
        zm.setStyleSheet(self._tool_btn_style())
        zm.clicked.connect(_zoom_out)
        hl.addWidget(zm)
    
        self.zoom_label = QLabel("100%")
        self.zoom_label.setFixedWidth(50)
        self.zoom_label.setAlignment(Qt.AlignCenter)
        hl.addWidget(self.zoom_label)
    
        zp = QPushButton()
        zp.setIcon(qta.icon('fa6s.plus', color=_app_theme.palette.text_primary))
        zp.setToolTip("Zoom in (Cmd/Ctrl + scroll, or pinch)")
        zp.setFixedSize(30, 30)
        zp.setStyleSheet(self._tool_btn_style())
        zp.clicked.connect(_zoom_in)
        hl.addWidget(zp)
    
        fit = QPushButton("Fit")
        fit.setFixedSize(40, 30)
        fit.setStyleSheet(self._tool_btn_style())
        fit.clicked.connect(_fit)
        hl.addWidget(fit)

        def _arrange():
            """Tidy the canvas, then frame the result once the nodes have settled."""
            if self.canvas.scene.arrange_nodes():
                QTimer.singleShot(360, self.canvas.fit_content)

        arr = QPushButton(" Arrange")
        arr.setObjectName("canvasArrange")
        arr.setIcon(qta.icon('fa6s.wand-magic-sparkles', color=_app_theme.palette.text_primary))
        arr.setFixedHeight(30)
        arr.setMinimumWidth(92)
        arr.setToolTip(f"Tidy the canvas into columns by data flow ({keys('Ctrl+L')}).\n"
                       f"{keys('Ctrl+Z')} puts every node back.")
        arr.setStyleSheet(self._tool_btn_style() + "QPushButton { font-size: 12px; padding: 0 10px; }")
        arr.clicked.connect(_arrange)
        hl.addWidget(arr)
        self._arrange_btn = arr
    
        sep = QFrame()
        sep.setFixedWidth(1)
        self._header_sep = sep
        sep.setStyleSheet(f"background: {_app_theme.palette.border}; margin: 8px 12px;")
        hl.addWidget(sep)
        self._tool_buttons = [zm, zp, fit]
        self._zoom_icons = [(zm, 'fa6s.minus'), (zp, 'fa6s.plus')]
    
  
        self._insights_btn = None  
    
        def _clear_and_log():
            """Clear the canvas and record how much was removed."""
            node_count = len(self.canvas.scene.workflow_nodes)
            link_count = len(self.canvas.scene.workflow_links)
            self.clear_canvas()
            log_action('CLICK', 'Cleared canvas',
                           {'nodes_removed': node_count,
                            'links_removed': link_count})
        def _close_and_log():
            """Record the canvas size, then close the Workflow Builder."""
            log_action('CLICK', 'Closed Workflow Builder',
                           {'nodes': len(self.canvas.scene.workflow_nodes),
                            'links': len(self.canvas.scene.workflow_links)})
            self.close()
    
        clr = QPushButton("Clear All")
        clr.setStyleSheet(f"""
            QPushButton {{
                background: transparent; color: {DS.ERROR};
                border: 1px solid {DS.ERROR}; border-radius: 6px;
                padding: 5px 14px; font-weight: 600; font-size: 11px;
            }}
            QPushButton:hover {{ background: {DS.ERROR_BG}; }}
        """)
        clr.clicked.connect(_clear_and_log)
    
        back = QPushButton("✕  Close")
        back.setStyleSheet(f"""
            QPushButton {{
                background: {DS.ACCENT}; color: white;
                border: none; border-radius: 6px;
                padding: 6px 16px; font-weight: 600; font-size: 11px;
            }}
            QPushButton:hover {{ background: {DS.ACCENT_HOVER}; }}
        """)
        back.clicked.connect(_close_and_log)

        place_of_insights = hl.count()
    
        hl.addWidget(clr)
        hl.addWidget(back)
    
        root.addWidget(hdr)
    
        # ── body splitter ──────────────────────────────────────────────────
        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(1)

        self.canvas = CanvasView(self.parent)
        self.canvas.zoom_changed.connect(
            lambda z: self.zoom_label.setText(f"{int(z * 100)}%"))
    
        splitter.addWidget(self.canvas)

        self.insights_panel = add_insights_panel(self, splitter)
        splitter.setSizes([860, 0])
    
        real_btn = insights_button(self, splitter)
        hl.insertWidget(place_of_insights, real_btn)
        self._insights_btn = real_btn

        splitter.setObjectName("canvasSplitter")
        splitter.setHandleWidth(6)
        splitter.setCollapsible(splitter.indexOf(self.canvas), False)
        splitter.setCollapsible(splitter.indexOf(self.insights_panel), True)
        self.insights_panel.setMaximumWidth(self._INSIGHTS_MAX)
        self._insights_splitter = splitter
        splitter.splitterMoved.connect(self._on_insights_dragged)
        splitter.splitterMoved.connect(lambda *_: self._save_insights_state())
        real_btn.clicked.connect(lambda *_: QTimer.singleShot(0, self._save_insights_state))
        # ──────────────────────────────────────────────────────────────────
    
        root.addWidget(splitter)
    
        sb = QFrame()
        sb.setObjectName("chromeStatus")
        sb.setFixedHeight(28)
        sbl = QHBoxLayout(sb)
        sbl.setContentsMargins(12, 0, 12, 0)
    
        self.status_label = QLabel("Ready")
        sbl.addWidget(self.status_label)
        self.progress = QProgressBar()
        self.progress.setFixedSize(160, 8)
        self.progress.setTextVisible(False)
        self.progress.hide()
        sbl.addSpacing(10)
        sbl.addWidget(self.progress)
        sbl.addStretch()
    
        self.sel_label = QLabel("")
        sbl.addWidget(self.sel_label)
    
        self.canvas.scene.node_selection_changed.connect(self._update_sel)
        root.addWidget(sb)
        

    def _update_sel(self, count):
        if count:
            self.sel_label.setText(f"{count} node{'s' if count > 1 else ''} selected")
        else:
            self.sel_label.setText("")

    @staticmethod
    def _tool_btn_style():
        p = _app_theme.palette
        return f"""
            QPushButton {{
                background: {p.bg_tertiary};
                color: {p.text_primary};
                border: 1px solid {p.border};
                border-radius: 6px;
                font-size: 14px; font-weight: 700;
            }}
            QPushButton:hover {{
                background: {p.accent_soft};
                border-color: {p.accent};
            }}
        """

    def clear_canvas(self):
        self.canvas.scene.clear_workflow()
        self.status_label.setText("Canvas cleared")


def show_canvas_results(parent_window):
    dialog = CanvasResultsDialog(parent_window)
    dialog.exec_()
    release_window(dialog)
