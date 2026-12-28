"""The tab with what each cluster is made of."""

from __future__ import annotations

import logging

from matplotlib.figure import Figure
from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from results.cluster.look import font_scale, mix, plot_theme
from results.cluster.overview_figure import (
    build_sample_data_from_characterisation,
    draw_composition_strips,
    draw_detection_panel,
    draw_sample_share_strip,
)
from results.cluster.window.figure_tools import SafeFigureCanvas, popout_button
from results.figures.heatmap.drawing import Panel, draw_heatmap
from results.utils_sort import sort_elements_by_mass

_itk_log = logging.getLogger('IsotopeTrack.results.cluster.window.overview')


class OverviewPart:
    """The overview tab and its figure."""

    def _build_overview_tab(self):
        tab = QWidget()
        vl = QVBoxLayout(tab)
        vl.setContentsMargins(4, 4, 4, 4)

        hl = QHBoxLayout()
        hl.addWidget(QLabel("Algorithm:"))
        self.ov_algo = QComboBox()
        self.ov_algo.setToolTip("The clusters shown here are also the ones sent to connected nodes.")
        self.ov_algo.currentTextChanged.connect(self._draw_overview)
        self.ov_algo.currentTextChanged.connect(lambda _t: self._send_on())
        hl.addWidget(self.ov_algo)

        hl.addSpacing(12)
        hl.addWidget(QLabel("Cluster names:"))
        from results.cluster.output import NAME_MODES
        self.ov_names = QComboBox()
        for key, text in NAME_MODES.items():
            self.ov_names.addItem(text, key)
        self.ov_names.setCurrentIndex(max(0, self.ov_names.findData(
            self.node.config.get('output_names', 'composition'))))
        self.ov_names.setToolTip("How the clusters are named in connected nodes. When the node is\n"
                                 "fed more than one sample, each cluster is sent on once per\n"
                                 "sample, as 'Cluster 1 (Al, Fe) · Sample A'.")
        self.ov_names.currentIndexChanged.connect(self._on_output_names_changed)
        hl.addWidget(self.ov_names)
        self.ov_unclassified = QCheckBox("Send unclassified")
        self.ov_unclassified.setChecked(bool(self.node.config.get('output_unclassified', True)))
        self.ov_unclassified.setToolTip(
            "Send the particles the clustering left out (filtered, too rare, noise)\n"
            "to connected nodes as an 'Unclassified' sample, one per sample\n"
            "when the node is fed more than one.")
        self.ov_unclassified.toggled.connect(self._on_output_unclassified_changed)
        hl.addWidget(self.ov_unclassified)

        hl.addSpacing(12)
        hl.addWidget(QLabel("View:"))
        self.ov_view = QComboBox()
        self.ov_view.addItems(['Strips', 'Heatmap'])
        self.ov_view.setCurrentText(
            self.node.config.get('overview_view', 'Strips'))
        self.ov_view.currentTextChanged.connect(self._on_overview_view_changed)
        hl.addWidget(self.ov_view)

        hl.addSpacing(12)
        hl.addWidget(QLabel("Detections for:"))
        self.ov_elem_btn = QPushButton("(none)")
        self.ov_elem_btn.setObjectName("toolBtn")
        self.ov_elem_btn.setMinimumWidth(140)
        self.ov_elem_btn.clicked.connect(self._open_overview_element_picker)
        hl.addWidget(self.ov_elem_btn)

        clear_btn = QPushButton("Clear")
        clear_btn.setObjectName("toolBtn")
        clear_btn.clicked.connect(self._clear_overview_elements)
        hl.addWidget(clear_btn)

        hl.addStretch()
        po = popout_button(lambda: self._pop_out_figure('overview'))
        hl.addWidget(po)
        vl.addLayout(hl)

        self.overview_fig = Figure(figsize=(14, 7), dpi=110, tight_layout=True)
        self.overview_canvas = SafeFigureCanvas(self.overview_fig)
        self.overview_canvas.setContextMenuPolicy(Qt.CustomContextMenu)
        self.overview_canvas.customContextMenuRequested.connect(
            lambda pos: self._ctx_menu(pos, 'overview'))
        vl.addWidget(self.overview_canvas, stretch=1)

        self.tabs.addTab(tab, "② Overview")

    def _on_overview_view_changed(self, text):
        """Handle a change to the Strips/Heatmap toggle in the Overview toolbar.

    Args:
        text (str): Newly selected view mode ('Strips' or 'Heatmap').
    """
        self.node.config['overview_view'] = text
        self._draw_overview()

    def _open_overview_element_picker(self):
        """Pop a small multi-select menu of available elements.

        Elements come from ``self._elements_cache`` which is populated once
        characterisation runs. The current selection lives in
        ``cfg['overview_selected_elements']`` so it survives re-draws and
        export.
        """
        elements = list(getattr(self, '_elements_cache', []) or [])
        if not elements:
            return
        sorted_elems = sort_elements_by_mass(elements)
        current = set(self.node.config.get('overview_selected_elements', []))
        menu = QMenu(self.ov_elem_btn)
        for el in sorted_elems:
            act = menu.addAction(el)
            act.setCheckable(True)
            act.setChecked(el in current)

        def _accept(action):
            el = action.text()
            sel = list(self.node.config.get('overview_selected_elements', []))
            if action.isChecked():
                if el not in sel:
                    sel.append(el)
            else:
                if el in sel:
                    sel.remove(el)
            self.node.config['overview_selected_elements'] = sel
            self._refresh_overview_elem_btn()
            self._draw_overview()

        menu.triggered.connect(_accept)
        menu.exec(QCursor.pos())

    def _clear_overview_elements(self):
        """Empty the selected-elements list and redraw."""
        self.node.config['overview_selected_elements'] = []
        self._refresh_overview_elem_btn()
        self._draw_overview()

    def _refresh_overview_elem_btn(self):
        """Sync the picker button's label with the current selection."""
        sel = list(self.node.config.get('overview_selected_elements', []))
        if not sel:
            self.ov_elem_btn.setText("(none)")
        elif len(sel) <= 3:
            self.ov_elem_btn.setText(", ".join(sel))
        else:
            self.ov_elem_btn.setText(f"{len(sel)} elements")

    def _draw_overview(self):
        """Render the Overview tab: composition strips (or heatmap) on the
        left, detection / sample-share panel on the right."""
        self._draw_overview_into(self.overview_fig)
        self.overview_canvas.draw()

    def _draw_overview_into(self, target_fig):
        """Draw the Overview content into an arbitrary Figure.

    Left panel: composition strips or a heatmap depending on
    ``overview_view``. Right panel: detection counts for selected
    elements, sample-share strip for multi-sample input without a
    selection, or plain cluster-size bars as fallback.

    Args:
        target_fig (Figure): Target matplotlib Figure (cleared on entry).
    """
        algo = self.ov_algo.currentText()
        if not algo or algo not in self.characterisation:
            return
        char = self.characterisation[algo]
        elements = self._elements_cache
        if not char or not elements:
            return

        cfg = self.node.config
        target_fig.clear()

        view = cfg.get('overview_view', 'Strips')
        group = cfg.get('overview_group_by_dominant', True)
        sel = list(cfg.get('overview_selected_elements', []) or [])

        is_multi = (self.node.input_data is not None
                    and self.node.input_data.get('type') == 'multiple_sample_data')
        sample_names = (self.node.input_data.get('sample_names', [])
                        if is_multi else [])
        show_sample_strip = (is_multi
                             and cfg.get('overview_show_sample_strip', True)
                             and not sel)

        gs = target_fig.add_gridspec(1, 2, width_ratios=[3.2, 1.0])
        ax_left = target_fig.add_subplot(gs[0, 0])
        ax_right = target_fig.add_subplot(gs[0, 1])

        _face = plot_theme(cfg)['face']
        ax_left.set_facecolor(_face)
        ax_right.set_facecolor(_face)

        right_group = group if view == 'Strips' else False

        if view == 'Heatmap':
            label_mode = cfg.get('label_mode',
                                  cfg.get('overview_label_mode', 'Symbol'))
            sample_data = build_sample_data_from_characterisation(
                char, elements,
                threshold_pct=cfg.get('display_min_pct', 1.0),
                max_elems=int(cfg.get('display_max_isotopes', 4)),
                group_by_dominant=group,
                label_mode=label_mode,
                input_data=self.node.input_data,
            )
            hm_cfg = dict(cfg)
            hm_cfg.setdefault('colorscale',
                              cfg.get('overview_colormap', 'YlOrRd'))
            hm_cfg.setdefault('show_numbers',
                              cfg.get('overview_show_values', True))
            hm_cfg.setdefault('show_colorbar', True)
            hm_cfg.setdefault('start_range', 1)
            hm_cfg.setdefault('end_range', max(1, len(sample_data)))
            hm_cfg.setdefault('min_particles', 1)
            hm_cfg.setdefault('data_type_display',
                              cfg.get('data_type_display', 'Counts'))
            hm_cfg['label_mode'] = label_mode
            hm_cfg['y_axis_unit'] = cfg.get('y_axis_unit', 'count')
            draw_heatmap(target_fig, ax_left, Panel(f'Cluster overview — {algo}', sample_data), hm_cfg)
            self._restyle_heatmap_axes(ax_left, target_fig, cfg)
        else:
            draw_composition_strips(ax_left, char, elements, cfg,
                                      algo_name=algo,
                                      input_data=self.node.input_data)

        if show_sample_strip:
            draw_sample_share_strip(ax_right, char, sample_names, cfg,
                                      group_by_dominant=right_group)
        else:
            draw_detection_panel(ax_right, char, sel, cfg,
                                   group_by_dominant=right_group,
                                   input_data=self.node.input_data)

        try:
            ax_right.set_ylim(ax_left.get_ylim())
        except Exception:
            _itk_log.exception("Handled exception in _draw_overview_into")

        target_fig.set_layout_engine('tight', pad=1.2)

    def _restyle_heatmap_axes(self, ax, fig, cfg):
        """Re-apply font and theme to an externally-drawn heatmap axes.

        ``draw_heatmap`` lives in another module and uses its own
        default fonts/colours, so after it draws we override the title, axis
        labels, tick labels and any in-cell/annotation text on the axes (and
        attached colorbars) to match the current font settings and theme.  This
        is what makes the Overview heatmap's text follow the app theme and the
        font controls consistently.

        Args:
            ax (matplotlib.axes.Axes): The heatmap axes to restyle.
            fig (matplotlib.figure.Figure): Owning figure (for colorbar axes).
            cfg (dict): Configuration dictionary.
        """
        th = plot_theme(cfg)
        col = th['text']
        fp_title, _ = font_scale(cfg, 'title')
        fp_lbl, _ = font_scale(cfg, 'label')
        fp_tick, _ = font_scale(cfg, 'tick')
        fp_cell, _ = font_scale(cfg, 'cell')

        ax.set_facecolor(mix(th['face'], th['text'], 0.05))

        if ax.get_title():
            ax.set_title(ax.get_title(), fontproperties=fp_title, color=col)
        if ax.get_xlabel():
            ax.set_xlabel(ax.get_xlabel(), fontproperties=fp_lbl, color=col)
        if ax.get_ylabel():
            ax.set_ylabel(ax.get_ylabel(), fontproperties=fp_lbl, color=col)
        ax.tick_params(colors=col)
        for lab in (*ax.get_xticklabels(), *ax.get_yticklabels()):
            lab.set_fontproperties(fp_tick)
            lab.set_color(col)

        for cells in ax.collections:
            cells.set_edgecolor(th['face'])
        for txt in ax.texts:
            txt.set_fontproperties(fp_cell)

        for other in fig.axes:
            if other is ax:
                continue
            if getattr(other, '_colorbar', None) is not None or \
                    other.get_label() == '<colorbar>':
                other.tick_params(colors=col)
                for lab in other.get_yticklabels():
                    lab.set_fontproperties(fp_tick)
                    lab.set_color(col)
                if other.yaxis.label.get_text():
                    other.yaxis.label.set_fontproperties(fp_lbl)
                    other.yaxis.label.set_color(col)

    def _on_color_by_changed(self, text):
        """Redraw the cluster scatter when the user changes the Color-by selection.

    Only the scatter fill changes; clustering, characterisation, overview,
    dendrogram, and SOM grid are unaffected.

    Args:
        text (str): Newly selected value, either 'Cluster' or 'Sample'.
    """
        self.node.config['cluster_color_by'] = text
        if not self.final_results:
            return
        try:
            self._draw_overview()
        except Exception:
            _itk_log.exception("Handled exception in _on_color_by_changed")

    def _update_color_by_visibility(self):
        """Hide the Color-by picker for single-sample input."""
        show = self.fitter.is_multi()
        if hasattr(self, 'color_by_combo'):
            self.color_by_combo.setVisible(show)
            self.color_by_label.setVisible(show)
            if not show:
                self.color_by_combo.blockSignals(True)
                self.color_by_combo.setCurrentText('Cluster')
                self.color_by_combo.blockSignals(False)
                self.node.config['cluster_color_by'] = 'Cluster'

    def _apply_display_settings(self):
        """Rebuild display labels and redraw all figures without re-clustering.

        Safe to call whenever display-only settings change.  Skips silently if
        no clustering results are available yet.
        """
        if not self.characterisation:
            return
        self._rebuild_display_labels()
        self._draw_overview()
        if self.eval_results:
            self._refresh_eval_plot()
