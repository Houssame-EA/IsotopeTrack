"""What can be done with the figures of the clustering window: pop out, edit, export, copy."""

from __future__ import annotations

import logging

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QMenu,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from results.cluster.evaluation_figure import draw_evaluation
from results.cluster.sample_figures import draw_evaluation_per_sample
from results.figures.base.boxes import FontBox
from results.figures.base.export import copy_figure_to_clipboard, export_figure
from widget.windows import release_window

_itk_log = logging.getLogger('IsotopeTrack.results.cluster.window.figure_tools')


def popout_button(slot):
    """Return the small "Pop out" button that opens a tab's figure in its own window.

    It takes the toolbar's ``toolBtn`` style so it follows the light and
    dark themes, and spells out what it does instead of using a glyph some
    fonts lack.
    """
    btn = QPushButton("Pop out ↗")
    btn.setObjectName("toolBtn")
    btn.setToolTip("Open this figure in a separate window")
    btn.setFixedHeight(26)
    btn.clicked.connect(slot)
    return btn


class FigurePart:
    """The right-click menu of the figures, their editor and their own windows."""

    def _ctx_menu(self, pos, tab):
        menu = QMenu(self)

        edit_action = menu.addAction("✎  Edit Figure…")
        edit_action.triggered.connect(lambda: self._edit_figure(tab))

        cfg_action = menu.addAction("⚙  Configure…")
        cfg_action.triggered.connect(self._open_settings)

        fig_map = {'eval': self.eval_fig, 'overview': self.overview_fig}
        names   = {'eval': 'evaluation', 'overview': 'overview'}
        dl = menu.addAction("Export Figure…")
        dl.triggered.connect(
            lambda: export_figure(fig_map.get(tab, self.eval_fig), self, names.get(tab, 'figure')))

        canvas_map = {'eval': self.eval_canvas,
                      'overview': self.overview_canvas}
        menu.addSeparator()
        act_copy_fig = menu.addAction("Copy figure")
        act_copy_fig.triggered.connect(
            lambda: copy_figure_to_clipboard(
                canvas_map.get(tab) or self.eval_canvas))

        menu.exec(QCursor.pos())

    def _pop_out_figure(self, tab: str):
        """Redraw the requested figure into a standalone resizable window."""
        titles = {'eval': 'Evaluation Metrics',
                  'overview': 'Overview Heatmap'}
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Clustering — {titles.get(tab, tab)}")
        dlg.setMinimumSize(900, 620)
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        vl = QVBoxLayout(dlg)
        vl.setContentsMargins(6, 6, 6, 6)

        new_fig = Figure(figsize=(13, 8), dpi=110, tight_layout=True)
        new_canvas = SafeFigureCanvas(new_fig)
        vl.addWidget(new_canvas, stretch=1)

        def _popout_ctx_menu(pos):
            """Right-click menu of the pop-out figure window."""
            menu = QMenu(dlg)
            act_copy_fig = menu.addAction("Copy figure")
            act_copy_fig.triggered.connect(
                lambda: copy_figure_to_clipboard(new_canvas))
            menu.exec(new_canvas.mapToGlobal(pos))

        new_canvas.setContextMenuPolicy(Qt.CustomContextMenu)
        new_canvas.customContextMenuRequested.connect(_popout_ctx_menu)

        btn_hl = QHBoxLayout()
        dl_btn = QPushButton("💾  Save Figure…")
        dl_btn.setStyleSheet(
            "QPushButton { background:#2563EB; color:white; padding:5px 12px; "
            "border-radius:4px; font-size:11px; }")
        dl_btn.clicked.connect(
            lambda: export_figure(new_fig, dlg, f'{tab}_figure'))
        btn_hl.addStretch()
        btn_hl.addWidget(dl_btn)
        vl.addLayout(btn_hl)

        if tab == 'eval':
            view = self.algo_view.currentText() or 'All Algorithms'
            scope = (self.eval_scope_combo.currentText()
                     if hasattr(self, 'eval_scope_combo') else 'Pooled')
            if (scope == 'Per-sample' and self.fitter.is_multi()
                    and self.per_sample_eval):
                draw_evaluation_per_sample(
                    new_fig, self.per_sample_eval, self.node.config,
                    per_sample_optk=self.per_sample_optk, view_algo=view,
                    selected_metric=self.selected_metric, used_k=self._k_in_use(),
                    pooled_picks=self.optimal_per_metric)
            else:
                draw_evaluation(new_fig, self.eval_results, self.node.config,
                                 self._k_in_use(), view,
                                 optimal_per_metric=self.optimal_per_metric,
                                 selected_metric=self.selected_metric,
                                 bootstrap_stability=self.bootstrap_stability)
        elif tab == 'overview':
            self._draw_overview_into(new_fig)

        new_canvas.draw()
        dlg.show()

    def _edit_figure(self, tab: str):
        """Open the per-figure display settings dialog.

        Every tab shows a shared Display section (element label mode, isotope
        cap, threshold) plus a Font Settings group. Tab-specific options appear
        above the shared section.

        Args:
            tab (str): Identifier of the calling tab.
        """
        cfg = self.node.config
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Edit Figure — {tab.capitalize()}")
        dlg.setMinimumWidth(340)
        outer = QVBoxLayout(dlg)
        form = QFormLayout()

        widgets = {}

        if tab == 'eval':
            lw = QDoubleSpinBox(); lw.setRange(0.5, 5.0); lw.setSingleStep(0.2)
            lw.setValue(cfg.get('eval_line_width', 1.8))
            ms = QSpinBox(); ms.setRange(2, 14)
            ms.setValue(cfg.get('eval_marker_size', 5))
            form.addRow("Line Width:", lw)
            form.addRow("Marker Size:", ms)
            widgets = {'eval_line_width': lw, 'eval_marker_size': ms}

        elif tab == 'overview':
            view_cb = QComboBox()
            view_cb.addItems(['Strips', 'Heatmap'])
            view_cb.setCurrentText(cfg.get('overview_view', 'Strips'))

            cmap_cb = QComboBox()
            cmaps = ['YlOrRd', 'Blues', 'Greens', 'Purples', 'RdYlGn',
                     'coolwarm', 'viridis', 'plasma', 'magma', 'cividis']
            cmap_cb.addItems(cmaps)
            cur_cmap = cfg.get('overview_colormap', 'YlOrRd')
            if cur_cmap in cmaps:
                cmap_cb.setCurrentText(cur_cmap)

            av = QCheckBox("Show cell values (heatmap mode)")
            av.setChecked(cfg.get('overview_show_values', True))

            grp = QCheckBox("Group rows by dominant element")
            grp.setChecked(cfg.get('overview_group_by_dominant', True))

            metric_cb = QComboBox()
            metric_cb.addItems(['Detections', 'Detections %', 'Mean'])
            metric_cb.setCurrentText(cfg.get('overview_panel_metric', 'Detections'))

            sstrip = QCheckBox("Show sample-share strip (multi-sample)")
            sstrip.setChecked(cfg.get('overview_show_sample_strip', True))

            form.addRow("View:", view_cb)
            form.addRow("Colormap:", cmap_cb)
            form.addRow("", av)
            form.addRow("", grp)
            form.addRow("Detection panel metric:", metric_cb)
            form.addRow("", sstrip)
            widgets = {
                'overview_view':                  view_cb,
                'overview_colormap':              cmap_cb,
                'overview_show_values':           av,
                'overview_group_by_dominant':     grp,
                'overview_panel_metric':          metric_cb,
                'overview_show_sample_strip':     sstrip,
            }

        outer.addLayout(form)

        disp_grp = QGroupBox("Display Settings")
        disp_form = QFormLayout(disp_grp)

        lm = QComboBox()
        lm.addItems(['Symbol', 'Mass + Symbol', 'Atomic Notation'])
        lm.setCurrentText(cfg.get('label_mode', cfg.get('overview_label_mode', 'Symbol')))
        disp_form.addRow("Element labels:", lm)

        cap = QSpinBox(); cap.setRange(1, 20)
        cap.setValue(int(cfg.get('display_max_isotopes', 4)))
        disp_form.addRow("Max isotopes to display:", cap)

        thr = QDoubleSpinBox(); thr.setRange(0.0, 100.0)
        thr.setSingleStep(0.5); thr.setDecimals(1); thr.setSuffix(" %")
        thr.setValue(cfg.get('display_min_pct', 1.0))
        disp_form.addRow("Min. display threshold:", thr)

        outer.addWidget(disp_grp)

        font_grp = FontBox(cfg)
        outer.addWidget(font_grp.build())

        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.accepted.connect(dlg.accept)
        btns.rejected.connect(dlg.reject)
        outer.addWidget(btns)

        result = dlg.exec()
        release_window(dlg)
        if result == QDialog.Accepted:
            for key, w in widgets.items():
                if isinstance(w, QCheckBox):
                    cfg[key] = w.isChecked()
                elif isinstance(w, QComboBox):
                    cfg[key] = w.currentText()
                else:
                    cfg[key] = w.value()
            cfg['label_mode'] = lm.currentText()
            cfg['overview_label_mode'] = lm.currentText()
            cfg['display_max_isotopes'] = cap.value()
            cfg['display_min_pct'] = thr.value()
            cfg.update(font_grp.collect())
            self._apply_display_settings()


class SafeFigureCanvas(FigureCanvas):
    """FigureCanvas subclass that tolerates being shown before it has a window.

    ``FigureCanvasQT.showEvent`` does ``self.window().windowHandle()`` and then
    installs an event filter on the result to track device-pixel-ratio changes.
    When the canvas is shown while its top-level widget does not yet have a
    native window — which happens for canvases built inside a tab page or a
    not-yet-mapped dialog — ``windowHandle()`` returns ``None`` and the
    attribute access raises ``AttributeError``.

    Swallowing it keeps the dialog alive, but the event filter is then never
    installed, so the canvas will not follow a move to a screen with a
    different pixel ratio. Rather than lose that permanently, remember that
    the setup was skipped and retry on the next show, by which point the
    native window normally exists.
    """

    def showEvent(self, event):
        try:
            super().showEvent(event)
            self._itk_pixel_ratio_pending = False
        except AttributeError:
            self._itk_pixel_ratio_pending = True
            _itk_log.debug(
                "matplotlib showEvent: window().windowHandle() was None "
                "(canvas shown before its top-level window was native); "
                "pixel-ratio tracking deferred to the next show")

    def resizeEvent(self, event):
        try:
            super().resizeEvent(event)
        except AttributeError:
            _itk_log.debug("Suppressed benign matplotlib/PySide6 resizeEvent AttributeError")
