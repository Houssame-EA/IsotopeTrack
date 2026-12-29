"""The figure with what each group is made of."""

from __future__ import annotations

import logging

from matplotlib.figure import Figure
from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMenu,
    QVBoxLayout,
)

from results.cluster.look import font_scale, mix, plot_theme
from results.cluster.overview_figure import (
    build_sample_data_from_characterisation,
    draw_composition_strips,
    draw_detection_panel,
    draw_sample_share_strip,
)
from results.cluster.window.figure_tools import SafeFigureCanvas
from results.figures.base.export import copy_figure_to_clipboard, export_figure
from results.figures.heatmap.drawing import Panel, draw_heatmap
from results.utils_sort import sort_elements_by_mass
from widget.windows import is_alive

_itk_log = logging.getLogger('IsotopeTrack.results.cluster.window.overview')


class OverviewWindow(QDialog):
    """The figure of all groups in a window of its own, to copy, export and edit."""

    def __init__(self, owner):
        super().__init__(owner)
        self.setWindowTitle("Clustering: all groups")
        self.setMinimumSize(980, 660)
        self.setAttribute(Qt.WA_DeleteOnClose)
        column = QVBoxLayout(self)
        column.setContentsMargins(10, 10, 10, 10)
        row = QHBoxLayout()
        row.addWidget(QLabel("View:"))
        self.view = QComboBox()
        self.view.addItems(['Strips', 'Heatmap'])
        self.view.setCurrentText(owner.node.config.get('overview_view', 'Strips'))
        self.view.currentTextChanged.connect(owner._on_overview_view_changed)
        row.addWidget(self.view)
        row.addSpacing(12)
        row.addWidget(QLabel("Particles that have:"))
        self.elements = owner._make_btn("Choose…", owner._open_overview_element_picker)
        row.addWidget(self.elements)
        row.addStretch()
        row.addWidget(owner._make_btn("Edit…", lambda: owner._edit_figure('overview')))
        row.addWidget(owner._make_btn("Copy", lambda: copy_figure_to_clipboard(self.canvas)))
        row.addWidget(owner._make_btn("Export…", lambda: export_figure(self.figure, self, 'overview')))
        column.addLayout(row)
        self.figure = Figure(figsize=(14, 7), dpi=110, tight_layout=True)
        self.canvas = SafeFigureCanvas(self.figure)
        column.addWidget(self.canvas, stretch=1)


class OverviewPart:
    """The figure with what every group is made of; its window opens from the tab with the groups."""

    def _open_overview_figure(self):
        """Open the figure of all groups, or bring its window to the front."""
        if not is_alive(getattr(self, '_overview_window', None)):
            self._overview_window = OverviewWindow(self)
            self._refresh_overview_elem_btn()
        self._redraw_overview_figure()
        self._overview_window.show()
        self._overview_window.raise_()

    def _redraw_overview_figure(self):
        """Draw the figure again when its window is open."""
        window = getattr(self, '_overview_window', None)
        if is_alive(window):
            window.figure.patch.set_facecolor(self._pal['plot_bg'])
            self._draw_overview_into(window.figure)
            window.canvas.draw()

    def _on_overview_view_changed(self, text):
        """Change between strips and a heatmap.

        Args:
            text (str): ``'Strips'`` or ``'Heatmap'``.
        """
        self.node.config['overview_view'] = text
        self._redraw_overview_figure()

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
        menu = QMenu(self._overview_window)
        none = menu.addAction("None")
        none.setEnabled(bool(current))
        menu.addSeparator()
        for el in sorted_elems:
            act = menu.addAction(el)
            act.setCheckable(True)
            act.setChecked(el in current)

        def _accept(action):
            if action is none:
                self.node.config['overview_selected_elements'] = []
                self._refresh_overview_elem_btn()
                self._redraw_overview_figure()
                return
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
            self._redraw_overview_figure()

        menu.triggered.connect(_accept)
        menu.exec(QCursor.pos())

    def _refresh_overview_elem_btn(self):
        """Sync the picker button's label with the current selection."""
        sel = [el for el in self.node.config.get('overview_selected_elements', []) if el in (self._elements_cache or [])]
        self._overview_window.elements.setText(
            "Choose…" if not sel else ", ".join(sel) if len(sel) <= 3 else f"{len(sel)} elements")

    def _draw_overview_into(self, target_fig):
        """Draw the Overview content into an arbitrary Figure.

    Left panel: composition strips or a heatmap depending on
    ``overview_view``. Right panel: detection counts for selected
    elements, sample-share strip for multi-sample input without a
    selection, or plain cluster-size bars as fallback.

    Args:
        target_fig (Figure): Target matplotlib Figure (cleared on entry).
    """
        algo = self._algorithm()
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
        sel = [el for el in cfg.get('overview_selected_elements', []) or [] if el in elements]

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
        """Give each sample its own colour in the groups, or only mark the sample that is different.

        Args:
            text (str): ``'Cluster'`` or ``'Sample'``.
        """
        self.node.config['cluster_color_by'] = text
        self._color_groups()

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
        self._redraw_overview_figure()
        if self.eval_results:
            self._refresh_eval_plot()
