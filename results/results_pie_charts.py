from __future__ import annotations
import re
import math
import traceback

import numpy as np
import pandas as pd
import matplotlib.patches as mpatches
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure

from PySide6.QtCore import Qt, Signal, QObject
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
    QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
    QLineEdit, QMenu, QPushButton, QScrollArea, QSizePolicy, QSpinBox,
    QVBoxLayout, QWidget,
)

from results.shared_plot_utils import copy_figure_to_clipboard
from results.shared_plot_utils import (
    FontSettingsGroup, get_display_name, LABEL_MODES, declutter_pie_labels,
    format_element_label, format_combination_label, Renderer, per_ml_active,
    per_ml_factor, conc_meta_available, single_sample_name, format_per_ml,
    pick_color_hex, seed_suggested_element_colors, release_window)
from results.utils_sort import sort_elements_by_mass, sort_isotopes_by_mass
from utils.unit import units
from widget.unit_combo import UnitComboBox
import logging
_itk_log = logging.getLogger("IsotopeTrack.results.results_pie_charts")



PIE_CHART_TYPES = ['Element Distribution', 'Particle Count Distribution']
PIE_DATA_TYPES = [
    'Counts', 'Element Mass (fg)', 'Particle Mass (fg)',
    'Element Moles (fmol)', 'Particle Moles (fmol)',
]
PIE_DISPLAY_MODES = [
    'Individual Subplots', 'Side by Side Subplots',
    'Combined Distribution', 'Overlaid Comparison',
]
COMP_ANALYSIS_TYPES = [
    'Single vs Multiple Elements',
    'Specific Isotope Combinations',
]
DEFAULT_PIE_COLORS = [
    '#FF6347', '#FFD700', '#FFA500', '#20B2AA', '#00BFFF',
    '#F0E68C', '#E0FFFF', '#AFEEEE', '#DDA0DD', '#FFE4E1',
    '#FAEBD7', '#D3D3D3', '#90EE90', '#FFB6C1', '#FFA07A',
]
DEFAULT_COMBO_COLORS = [
    '#3B82F6', '#10B981', '#F59E0B', '#EF4444', '#8B5CF6',
    '#FF6B35', '#FFD700', '#20B2AA', '#FF69B4', '#32CD32',
    '#FF4500', '#9370DB', '#00CED1', '#FF1493', '#00FF7F',
]
LEGEND_POSITIONS = [
    'best', 'upper right', 'upper left', 'lower left', 'lower right',
    'center left', 'center right', 'lower center', 'upper center', 'center',
]
_LINE_STYLES = ['-', '--', '-.', ':']
_LINE_NAMES  = ['Solid', 'Dashed', 'Dash-dot', 'Dotted']
EXPORT_FORMATS = ['svg', 'pdf', 'png', 'eps']
DEGREE_SIGN = "\N{DEGREE SIGN}"

# â"€â"€ Small helper â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€

def _is_multi(input_data):
    return bool(input_data and input_data.get('type') == 'multiple_sample_data')


class _ColorBtn(QPushButton):
    """Single-click colour-picker button with a colour swatch."""

    def __init__(self, color: str = '#FFFFFF', parent=None):
        super().__init__(parent)
        self.setFixedSize(30, 20)
        self._color = color
        self._apply()

    def _apply(self):
        """Refresh the swatch preview without styling any parent dialog."""
        self.setStyleSheet(
            "QPushButton {"
            f"background-color:{self._color};"
            "border:1px solid #666;border-radius:2px;"
            "}"
        )

    def color(self) -> str:
        return self._color

    def set_color(self, c: str):
        """Store one validated pie-preview color and refresh the swatch.

        Args:
            c (str): Hex color string selected for this preview swatch.
        """
        self._color = c
        self._apply()

    def mousePressEvent(self, event):
        """Open the shared safe color picker for this swatch on left click."""
        if event.button() == Qt.LeftButton:
            picked = pick_color_hex(self._color, owner=self,
                                    title="Select Color")
            if picked:
                self.set_color(picked)
        super().mousePressEvent(event)


class PieStyleGroup:
    """Donut, start angle, shadow, edge style, label distance."""

    def __init__(self, cfg: dict):
        self._cfg = cfg
        self._edge_btn = _ColorBtn(cfg.get('edge_color', '#FFFFFF'))

    def build(self) -> QGroupBox:
        cfg = self._cfg
        g = QGroupBox("Pie / Donut Style")
        f = QFormLayout(g)

        self._donut = QCheckBox("Donut Mode")
        self._donut.setChecked(cfg.get('donut', False))
        f.addRow("", self._donut)

        self._hole = QDoubleSpinBox()
        self._hole.setRange(0.10, 0.85); self._hole.setSingleStep(0.05)
        self._hole.setValue(cfg.get('donut_hole_size', 0.4))
        f.addRow("Hole Size:", self._hole)

        self._center_text = QLineEdit(cfg.get('donut_center_text', ''))
        self._center_text.setPlaceholderText("e.g.  n = 250")
        f.addRow("Centre Label:", self._center_text)

        self._start = QSpinBox()
        self._start.setRange(0, 360)
        self._start.setSuffix(DEGREE_SIGN)
        self._start.setValue(cfg.get('start_angle', 90))
        f.addRow("Start Angle:", self._start)

        self._shadow = QCheckBox("Shadow")
        self._shadow.setChecked(cfg.get('shadow', False))
        f.addRow("", self._shadow)

        f.addRow("Edge Colour:", self._edge_btn)

        self._edge_w = QDoubleSpinBox()
        self._edge_w.setRange(0.0, 5.0); self._edge_w.setSingleStep(0.5)
        self._edge_w.setValue(cfg.get('edge_width', 1.5))
        f.addRow("Edge Width:", self._edge_w)

        self._ldist = QDoubleSpinBox()
        self._ldist.setRange(1.05, 2.50); self._ldist.setSingleStep(0.05)
        self._ldist.setValue(cfg.get('label_distance', 1.25))
        f.addRow("Label Distance:", self._ldist)

        return g

    def collect(self) -> dict:
        return {
            'donut':             self._donut.isChecked(),
            'donut_hole_size':   self._hole.value(),
            'donut_center_text': self._center_text.text().strip(),
            'start_angle':       self._start.value(),
            'shadow':            self._shadow.isChecked(),
            'edge_color':        self._edge_btn.color(),
            'edge_width':        self._edge_w.value(),
            'label_distance':    self._ldist.value(),
        }


class LabelLineGroup:
    """Connection lines + label background box."""

    def __init__(self, cfg: dict):
        self._cfg = cfg
        self._line_color = _ColorBtn(cfg.get('connection_line_color', '#888888'))

    def build(self) -> QGroupBox:
        cfg = self._cfg
        g = QGroupBox("Labels & Connection Lines")
        f = QFormLayout(g)

        self._show_lines = QCheckBox("Show Connection Lines")
        self._show_lines.setChecked(cfg.get('show_connection_lines', True))
        f.addRow("", self._show_lines)

        self._line_style = QComboBox()
        self._line_style.addItems(_LINE_NAMES)
        cur = cfg.get('connection_line_style', '-')
        self._line_style.setCurrentIndex(
            _LINE_STYLES.index(cur) if cur in _LINE_STYLES else 0)
        f.addRow("Line Style:", self._line_style)

        f.addRow("Line Colour:", self._line_color)

        self._bbox = QCheckBox("Label Background Box")
        self._bbox.setChecked(cfg.get('label_bbox', True))
        f.addRow("", self._bbox)

        return g

    def collect(self) -> dict:
        return {
            'show_connection_lines': self._show_lines.isChecked(),
            'connection_line_style': _LINE_STYLES[self._line_style.currentIndex()],
            'connection_line_color': self._line_color.color(),
            'label_bbox':            self._bbox.isChecked(),
        }


class LegendGroup:
    """Legend visibility and placement."""

    def __init__(self, cfg: dict):
        self._cfg = cfg

    def build(self) -> QGroupBox:
        cfg = self._cfg
        g = QGroupBox("Legend")
        f = QFormLayout(g)

        self._show = QCheckBox("Show Legend")
        self._show.setChecked(cfg.get('legend_show', False))
        f.addRow("", self._show)

        self._pos = QComboBox()
        self._pos.addItems(LEGEND_POSITIONS)
        cur = cfg.get('legend_position', 'best')
        if cur in LEGEND_POSITIONS:
            self._pos.setCurrentText(cur)
        f.addRow("Position:", self._pos)

        self._outside = QCheckBox("Place Outside Axes")
        self._outside.setChecked(cfg.get('legend_outside', False))
        f.addRow("", self._outside)

        return g

    def collect(self) -> dict:
        return {
            'legend_show':     self._show.isChecked(),
            'legend_position': self._pos.currentText(),
            'legend_outside':  self._outside.isChecked(),
        }


class ExportGroup:
    """Export format, DPI, background colour."""

    def __init__(self, cfg: dict):
        self._cfg = cfg
        self._bg_btn = _ColorBtn(cfg.get('bg_color', '#FFFFFF'))

    def build(self) -> QGroupBox:
        cfg = self._cfg
        g = QGroupBox("Export Settings")
        f = QFormLayout(g)

        self._fmt = QComboBox()
        self._fmt.addItems([s.upper() for s in EXPORT_FORMATS])
        cur = cfg.get('export_format', 'svg').upper()
        self._fmt.setCurrentText(cur if cur in [s.upper() for s in EXPORT_FORMATS] else 'SVG')
        f.addRow("Format:", self._fmt)

        self._dpi = QSpinBox()
        self._dpi.setRange(72, 1200); self._dpi.setSuffix(" dpi")
        self._dpi.setValue(cfg.get('export_dpi', 300))
        f.addRow("Resolution:", self._dpi)

        f.addRow("Background:", self._bg_btn)

        return g

    def collect(self) -> dict:
        return {
            'export_format': self._fmt.currentText().lower(),
            'export_dpi':    self._dpi.value(),
            'bg_color':      self._bg_btn.color(),
        }


class MplPieCanvas(QWidget):
    """
    Matplotlib FigureCanvasQTAgg wrapped in a QWidget.

    • Renders one or more pie / donut subplots in a grid.
    • Every label annotation is individually draggable.
    • Drag positions are saved back to cfg['label_positions'][key][label]
      on mouse-button release — they persist across redraws.
    • Right-click is forwarded to the parent dialog via a callback so the
      existing context-menu code works unchanged.
    """

    def __init__(self, cfg: dict, parent=None):
        super().__init__(parent)
        self._cfg  = cfg
        self._anns: dict[str, dict] = {}
        self._subplots: list[dict] = []
        self._ax_subplot: dict = {}

        self.figure = Figure(tight_layout=True)
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.canvas.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.canvas)

        self.canvas.setContextMenuPolicy(Qt.CustomContextMenu)
        self.canvas.customContextMenuRequested.connect(self._fwd_ctx)
        self._ctx_cb = None

        self.canvas.mpl_connect('button_release_event', self._persist_positions)

        self._drag_ax        = None
        self._drag_start_px  = None
        self._drag_ax_pos0   = None
        self.canvas.mpl_connect('button_press_event',   self._pie_drag_press)
        self.canvas.mpl_connect('motion_notify_event',  self._pie_drag_motion)
        self.canvas.mpl_connect('button_release_event', self._pie_drag_release)

    # â"€â"€ Public API â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€

    def set_context_menu_callback(self, fn):
        self._ctx_cb = fn

    def render(self, subplots: list[dict]):
        """subplots – list of dicts:
            labels : list[str]
            sizes  : list[float]   (percentages, â‰ˆ sum 100)
            texts  : list[str]     (annotation text per wedge)
            colors : list[str]     (hex colours)
            title  : str
            key    : str           (unique key for position persistence)
        """
        self.figure.clear()
        self._anns = {}
        self._subplots = subplots
        self._ax_subplot = {}

        cfg = self._cfg
        bg  = cfg.get('bg_color', '#FFFFFF')
        self.figure.patch.set_facecolor(bg)

        n = len(subplots)
        if n == 0:
            ax = self.figure.add_subplot(111)
            ax.text(0.5, 0.5, 'No data available',
                    ha='center', va='center', transform=ax.transAxes,
                    color='#888888', fontsize=11)
            ax.axis('off')
            self.canvas.draw()
            return

        cols = min(3, n)
        rows = math.ceil(n / cols)

        for i, sp in enumerate(subplots):
            ax = self.figure.add_subplot(rows, cols, i + 1)
            self._ax_subplot[ax] = sp
            ax.set_facecolor(bg)
            if sp.get('labels'):
                self._draw_one(ax, sp, cfg)
            else:
                ax.text(0.5, 0.5, f"{sp.get('title', '')}\n(no data)",
                        ha='center', va='center', transform=ax.transAxes,
                        color='#888888', fontsize=9)
                ax.axis('off')

        self.figure.tight_layout(pad=1.5)
        self.canvas.draw()

    def reset_label_positions(self, key: str | None = None):
        """Clear saved drag positions — all subplots or one.
        Args:
            key (str | None): Dictionary or storage key.
        """
        lp = self._cfg.get('label_positions', {})
        if key:
            lp.pop(key, None)
        else:
            lp.clear()
        self._cfg['label_positions'] = lp

    def export_figure(self, parent=None):
        fmt  = self._cfg.get('export_format', 'svg')
        dpi  = self._cfg.get('export_dpi', 300)
        filt = ('SVG Vector (*.svg);;PDF Document (*.pdf);;'
                'PNG Image (*.png);;EPS Vector (*.eps)')
        path, _ = QFileDialog.getSaveFileName(
            parent, 'Export Figure', f'pie_chart.{fmt}', filt)
        if path:
            self.figure.savefig(
                path, dpi=dpi, bbox_inches='tight',
                facecolor=self.figure.get_facecolor())

    def subplot_at(self, canvas_pos) -> dict | None:
        """Return the subplot dict for the axes under canvas_pos, or None."""
        w = self.canvas.width()
        h = self.canvas.height()
        if w <= 0 or h <= 0:
            return None
        x_norm = canvas_pos.x() / w
        y_norm = 1.0 - canvas_pos.y() / h
        for ax, sp in self._ax_subplot.items():
            try:
                if ax.get_position().contains(x_norm, y_norm):
                    return sp
            except Exception:
                pass
        return None

    def export_one_subplot(self, sp: dict, parent=None):
        """Export one pie subplot as a standalone figure with format/DPI choice."""
        dlg = QDialog(parent)
        dlg.setWindowTitle(f"Export subplot: {sp.get('title', 'subplot')}")
        vlay = QVBoxLayout(dlg)
        from PySide6.QtWidgets import QFormLayout as _FL
        form = _FL()

        fmt_box = QComboBox()
        fmt_box.addItems(['SVG', 'PDF', 'PNG', 'EPS'])
        cur_fmt = self._cfg.get('export_format', 'svg').upper()
        fmt_box.setCurrentText(cur_fmt if cur_fmt in ['SVG', 'PDF', 'PNG', 'EPS'] else 'SVG')
        form.addRow("Format:", fmt_box)

        dpi_box = QSpinBox()
        dpi_box.setRange(72, 1200)
        dpi_box.setSuffix(" dpi")
        dpi_box.setValue(self._cfg.get('export_dpi', 300))
        form.addRow("Resolution:", dpi_box)

        vlay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        vlay.addWidget(bb)

        result = dlg.exec()
        release_window(dlg)
        if result != QDialog.Accepted:
            return

        fmt = fmt_box.currentText().lower()
        dpi = dpi_box.value()
        title = sp.get('title', 'subplot')
        safe = re.sub(r'[^A-Za-z0-9._-]+', '_', title).strip('_') or 'subplot'
        filt = ('SVG Vector (*.svg);;PDF Document (*.pdf);;'
                'PNG Image (*.png);;EPS Vector (*.eps)')
        path, _ = QFileDialog.getSaveFileName(
            parent, f'Export: {title}', f'pie_{safe}.{fmt}', filt)
        if not path:
            return

        fig = Figure(tight_layout=True)
        fig.patch.set_facecolor(self._cfg.get('bg_color', '#FFFFFF'))
        ax = fig.add_subplot(111)
        ax.set_facecolor(self._cfg.get('bg_color', '#FFFFFF'))
        saved_anns = self._anns
        self._anns = {}
        try:
            if sp.get('labels'):
                self._draw_one(ax, sp, self._cfg)
            else:
                ax.text(0.5, 0.5, f"{title}\n(no data)",
                        ha='center', va='center', transform=ax.transAxes,
                        color='#888888', fontsize=9)
                ax.axis('off')
        finally:
            self._anns = saved_anns
        fig.savefig(path, dpi=dpi, bbox_inches='tight',
                    facecolor=fig.get_facecolor())

    # â"€â"€ Internal â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€

    def _fwd_ctx(self, pos):
        if self._ctx_cb:
            subplot = self.subplot_at(pos)
            self._ctx_cb(self.canvas.mapToGlobal(pos), subplot)

    def _persist_positions(self, _event):
        for sp_key, anns in self._anns.items():
            bucket = (self._cfg
                      .setdefault('label_positions', {})
                      .setdefault(sp_key, {}))
            for label, ann in anns.items():
                p = ann.get_position()
                bucket[label] = (float(p[0]), float(p[1]))

    # â"€â"€ Pie-axes drag â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€

    def _pie_drag_press(self, event):
        """Start dragging an axes when the user clicks on its background."""
        if event.button != 1 or event.inaxes is None:
            return
        for anns in self._anns.values():
            for ann in anns.values():
                try:
                    hit, _ = ann.contains(event)
                    if hit:
                        return
                except Exception:
                    _itk_log.exception("Handled exception in _pie_drag_press")
        self._drag_ax       = event.inaxes
        self._drag_start_px = (event.x, event.y)
        self._drag_ax_pos0  = event.inaxes.get_position()

    def _pie_drag_motion(self, event):
        if self._drag_ax is None or event.x is None:
            return
        w_px, h_px = (self.figure.get_size_inches() * self.figure.dpi)
        dx = (event.x - self._drag_start_px[0]) / w_px
        dy = (event.y - self._drag_start_px[1]) / h_px
        p  = self._drag_ax_pos0
        self._drag_ax.set_position([p.x0 + dx, p.y0 + dy, p.width, p.height])
        self.canvas.draw_idle()

    def _pie_drag_release(self, event):
        self._drag_ax       = None
        self._drag_start_px = None
        self._drag_ax_pos0  = None

    def _draw_one(self, ax, sp: dict, cfg: dict):
        labels   = sp['labels']
        sizes    = sp['sizes']
        texts    = sp['texts']
        colors   = sp['colors']
        title    = sp['title']
        sp_key   = sp['key']

        # â"€â"€ Font â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
        ff  = cfg.get('font_family', 'DejaVu Sans')
        fs  = int(cfg.get('font_size', 10))
        fc  = cfg.get('font_color', cfg.get('label_color', '#000000'))
        fw  = 'bold' if cfg.get('font_bold', False) else 'normal'
        fst = 'italic' if cfg.get('font_italic', False) else 'normal'

        # â"€â"€ Pie geometry â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
        donut     = cfg.get('donut', False)
        hole      = cfg.get('donut_hole_size', 0.4)
        start_ang = cfg.get('start_angle', 90)
        shadow    = cfg.get('shadow', False)
        edge_c    = cfg.get('edge_color', '#FFFFFF')
        edge_w    = cfg.get('edge_width', 1.5)
        explode_d = cfg.get('explode', {})

        wp = {'linewidth': edge_w, 'edgecolor': edge_c}
        if donut:
            wp['width'] = max(0.05, 1.0 - hole)

        explode = tuple(explode_d.get(lbl, 0.0) for lbl in labels)

        result  = ax.pie(
            sizes,
            colors=colors,
            startangle=start_ang,
            explode=explode,
            shadow=shadow,
            wedgeprops=wp,
            labels=None,
            autopct=None,
            counterclock=False,
        )
        wedges = result[0]

        ax.set_title(title, fontsize=fs + 2, color=fc, fontfamily=ff,
                     fontweight=fw, fontstyle=fst, pad=8)

        # â"€â"€ Draggable annotations â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
        show_lines = cfg.get('show_connection_lines', True)
        line_color = cfg.get('connection_line_color', '#888888')
        line_style = cfg.get('connection_line_style', '-')
        label_dist = cfg.get('label_distance', 1.25)
        use_bbox   = cfg.get('label_bbox', True)
        saved      = cfg.get('label_positions', {}).get(sp_key, {})

        anns: dict = {}
        placed = []
        for wedge, label, text in zip(wedges, labels, texts):
            theta = np.radians((wedge.theta1 + wedge.theta2) / 2)
            exp   = explode_d.get(label, 0.0)

            tip_x = (1.0 + exp) * np.cos(theta)
            tip_y = (1.0 + exp) * np.sin(theta)

            if label in saved:
                lx, ly = saved[label]
                ha = 'center'
            else:
                lx = label_dist * (1.0 + exp) * np.cos(theta)
                ly = label_dist * (1.0 + exp) * np.sin(theta)
                ha = 'left' if lx >= 0 else 'right'

            ann = ax.annotate(
                text,
                xy=(tip_x, tip_y),
                xytext=(lx, ly),
                ha=ha, va='center',
                fontsize=fs, color=fc, fontfamily=ff,
                fontweight=fw, fontstyle=fst,
                arrowprops=dict(
                    arrowstyle='-',
                    color=line_color,
                    lw=0.8,
                    linestyle=line_style,
                ) if show_lines else None,
                bbox=dict(
                    boxstyle='round,pad=0.25',
                    fc='white', alpha=0.75, ec='none',
                ) if use_bbox else None,
                zorder=10,
            )
            try:
                ann.draggable(True)
            except AttributeError:
                _itk_log.exception("Handled exception in _draw_one")
            anns[label] = ann
            if label not in saved:
                placed.append(ann)

        declutter_pie_labels(ax, placed)
        self._anns[sp_key] = anns

        # â"€â"€ Legend â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
        if cfg.get('legend_show', False):
            from matplotlib.font_manager import FontProperties
            leg_fp = FontProperties(family=ff, size=max(6, fs - 2),
                                    weight=fw, style=fst)
            handles = [mpatches.Patch(facecolor=c, label=l)
                       for c, l in zip(colors, labels)]
            kw = dict(handles=handles, prop=leg_fp, framealpha=0.8)
            if cfg.get('legend_outside', False):
                leg = ax.legend(loc='upper left', bbox_to_anchor=(1.0, 1.0), **kw)
            else:
                leg = ax.legend(loc=cfg.get('legend_position', 'best'), **kw)
            for txt in leg.get_texts():
                txt.set_color(fc)

        # â"€â"€ Donut centre label â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
        centre = cfg.get('donut_center_text', '')
        if donut and centre:
            ax.text(0, 0, centre, ha='center', va='center',
                    fontsize=fs, color=fc, fontfamily=ff,
                    fontweight=fw, fontstyle=fst, zorder=11)

        ax.set_aspect('equal')
        ax.axis('off')


class PieChartSettingsDialog(QDialog):
    preview_requested = Signal(dict)

    def __init__(self, cfg, input_data, available_elements, parent=None, scope='all'):
        """
        Initialize pie-chart settings with optional scope-based control filtering.

        Args:
            cfg (dict): Current plot configuration.
            input_data (dict): Current node input payload.
            available_elements (list[str]): Element labels available for wedge styling.
            parent (Any): Parent widget.
            scope (str): ``'format'``, ``'quantities'``, or ``'all'``.

        Preserved behavior:
            Existing config keys and rendering semantics are unchanged; only UI routing
            between format and quantity dialogs is added.
        """
        super().__init__(parent)
        if scope == 'format':
            self.setWindowTitle("Pie chart plot format settings")
        elif scope == 'quantities':
            self.setWindowTitle("Pie chart plot quantities configuration")
        else:
            self.setWindowTitle("Pie Chart Settings")
        self.setMinimumWidth(520)
        self._cfg = dict(cfg)
        self._input_data = input_data
        self._available_elements = available_elements
        self._scope = scope

        self._chart_type = None
        self._data_type = None
        self._y_unit = None
        self._display_mode = None
        self._thresh = None
        self._filter_zeros = None
        self._show_counts = None
        self._show_pct = None
        self._label_mode = None
        self._pie_style = None
        self._label_line = None
        self._legend = None
        self._export = None
        self._font_grp = None
        self._sample_edits: dict[str, QLineEdit] = {}
        self._elem_color_btns: dict[str, _ColorBtn] = {}
        self._elem_explode: dict[str, QDoubleSpinBox] = {}
        self._classifier_group = None
        self._build_ui()

    def _build_ui(self):
        """
        Build settings controls for the active scope.

        ``quantities`` includes chart/data type, display mode, threshold, and zero filter.
        ``format`` includes labels, isotope label mode, wedge style, sample names, pie
        style, label-line style, legend, export appearance, and font controls.
        """
        root = QVBoxLayout(self)
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        inner = QWidget(); lay = QVBoxLayout(inner)
        scroll.setWidget(inner); root.addWidget(scroll)

        if self._scope in ('all', 'quantities'):
            from results.shared_plot_utils import ClassifierViewGroup
            from results import classifier_view as cv
            self._classifier_group = ClassifierViewGroup(
                self._cfg, self._input_data, cv.ARITY_PER_KEY)
            lay.addWidget(self._classifier_group.build())

        if self._scope in ('all', 'quantities'):
            g1 = QGroupBox("Data & Chart Type"); f1 = QFormLayout(g1)
            self._chart_type = QComboBox()
            self._chart_type.addItems(PIE_CHART_TYPES)
            self._chart_type.setCurrentText(self._cfg.get('chart_type', PIE_CHART_TYPES[0]))
            f1.addRow("Chart Type:", self._chart_type)
            self._data_type = UnitComboBox()
            self._data_type.addItems(PIE_DATA_TYPES)
            self._data_type.setCurrentText(self._cfg.get('data_type_display', PIE_DATA_TYPES[0]))
            f1.addRow("Data Type:", self._data_type)
            self._y_unit = QComboBox()
            self._y_unit.addItem("Particle", "count")
            self._y_unit.addItem("Particle per mL", "per_ml")
            _cur_unit = self._cfg.get('y_axis_unit', 'count')
            self._y_unit.setCurrentIndex(1 if _cur_unit == 'per_ml' else 0)
            f1.addRow("Count Unit:", self._y_unit)
            if not conc_meta_available(self._input_data):
                _idx = self._y_unit.findData('per_ml')
                _item = self._y_unit.model().item(_idx)
                if _item is not None:
                    _item.setEnabled(False)
                if _cur_unit == 'per_ml':
                    self._y_unit.setCurrentIndex(0)
                _note = QLabel("Particle per mL requires Transport Rate calibration")
                _note.setWordWrap(True)
                _note.setStyleSheet("color: #6B7280; font-size: 10px;")
                f1.addRow("", _note)
            lay.addWidget(g1)

            if _is_multi(self._input_data):
                g2 = QGroupBox("Multiple Sample Display"); f2 = QFormLayout(g2)
                self._display_mode = QComboBox()
                self._display_mode.addItems(PIE_DISPLAY_MODES)
                self._display_mode.setCurrentText(
                    self._cfg.get('display_mode', PIE_DISPLAY_MODES[0]))
                f2.addRow("Mode:", self._display_mode)
                lay.addWidget(g2)

            g3 = QGroupBox("Thresholds"); f3 = QFormLayout(g3)
            self._thresh = QDoubleSpinBox()
            self._thresh.setRange(0.0, 50.0); self._thresh.setSuffix(" %")
            self._thresh.setValue(self._cfg.get('threshold', 1.0))
            f3.addRow("Threshold ('Others'):", self._thresh)
            self._filter_zeros = QCheckBox("Filter Zero Values")
            self._filter_zeros.setChecked(self._cfg.get('filter_zeros', True))
            f3.addRow("", self._filter_zeros)
            lay.addWidget(g3)

        if self._scope in ('all', 'format'):
            g3f = QGroupBox("Labels"); f3f = QFormLayout(g3f)
            self._show_counts = QCheckBox("Show Particle Counts")
            self._show_counts.setChecked(self._cfg.get('show_counts', True))
            f3f.addRow("", self._show_counts)
            self._show_pct = QCheckBox("Show Percentages")
            self._show_pct.setChecked(self._cfg.get('show_percentages', True))
            f3f.addRow("", self._show_pct)
            self._label_mode = QComboBox()
            self._label_mode.addItems(LABEL_MODES)
            self._label_mode.setCurrentText(self._cfg.get('label_mode', 'Symbol'))
            f3f.addRow("Isotope Label:", self._label_mode)
            lay.addWidget(g3f)

            if self._available_elements:
                g4 = QGroupBox("Wedge Colours & Explode Offset")
                v4 = QVBoxLayout(g4)
                ec = self._cfg.get('element_colors', {})
                exp_d = self._cfg.get('explode', {})
                hdr = QHBoxLayout()
                hdr.addWidget(QLabel("<b>Element</b>"), 3)
                hdr.addWidget(QLabel("<b>Colour</b>"), 1)
                hdr.addWidget(QLabel("<b>Explode</b>"), 2)
                v4.addLayout(hdr)
                for i, el in enumerate(self._available_elements):
                    row = QHBoxLayout()
                    row.addWidget(QLabel(el), 3)
                    btn = _ColorBtn(ec.get(el, DEFAULT_PIE_COLORS[i % len(DEFAULT_PIE_COLORS)]))
                    self._elem_color_btns[el] = btn
                    row.addWidget(btn, 1)
                    sb = QDoubleSpinBox()
                    sb.setRange(0.0, 0.30); sb.setSingleStep(0.02); sb.setDecimals(2)
                    sb.setValue(exp_d.get(el, 0.0))
                    self._elem_explode[el] = sb
                    row.addWidget(sb, 2)
                    w = QWidget(); w.setLayout(row); v4.addWidget(w)
                lay.addWidget(g4)

            sample_names = []
            if _is_multi(self._input_data):
                sample_names = list(self._input_data.get('sample_names', []))
            else:
                sample_name = single_sample_name(self._input_data)
                if sample_name:
                    sample_names = [sample_name]
            if sample_names:
                g5 = QGroupBox("Sample Display Names"); v5 = QVBoxLayout(g5)
                nm = dict(self._cfg.get('sample_name_mappings', {}))
                for sn in sample_names:
                    row = QHBoxLayout()
                    row.addWidget(QLabel(sn))
                    ed = QLineEdit(nm.get(sn, sn))
                    row.addWidget(ed)
                    self._sample_edits[sn] = ed
                    reset_btn = QPushButton("Reset")
                    reset_btn.setFixedWidth(50)
                    reset_btn.clicked.connect(
                        lambda _, raw=sn: self._sample_edits[raw].setText(raw))
                    row.addWidget(reset_btn)
                    w = QWidget(); w.setLayout(row); v5.addWidget(w)
                lay.addWidget(g5)

            self._pie_style = PieStyleGroup(self._cfg)
            self._label_line = LabelLineGroup(self._cfg)
            self._legend = LegendGroup(self._cfg)
            self._export = ExportGroup(self._cfg)
            for grp in (self._pie_style, self._label_line, self._legend, self._export):
                lay.addWidget(grp.build())

            self._font_grp = FontSettingsGroup(self._cfg)
            lay.addWidget(self._font_grp.build())

        _btn_row = QHBoxLayout()
        _btn_row.addStretch()
        _apply_btn = QPushButton("Apply")
        _done_btn = QPushButton("Done")
        _cancel_btn = QPushButton("Cancel")
        _apply_btn.clicked.connect(lambda: self.preview_requested.emit(self.collect()))
        _done_btn.clicked.connect(self.accept)
        _cancel_btn.clicked.connect(self.reject)
        _btn_row.addWidget(_apply_btn)
        _btn_row.addWidget(_done_btn)
        _btn_row.addWidget(_cancel_btn)
        root.addLayout(_btn_row)

    def collect(self) -> dict:
        """
        Collect updates from only the controls instantiated in the active scope.

        Returns:
            dict: Config updates to merge into node configuration.

        Preserved behavior:
            Prevents scope-related missing-widget access while keeping key semantics
            unchanged for both formatting and quantity settings.
        """
        d = dict(self._cfg)
        if self._classifier_group is not None:
            d.update(self._classifier_group.collect())
        if self._chart_type is not None:
            d['chart_type'] = self._chart_type.currentText()
        if self._data_type is not None:
            d['data_type_display'] = self._data_type.currentText()
        if self._y_unit is not None:
            d['y_axis_unit'] = self._y_unit.currentData()
        if self._thresh is not None:
            d['threshold'] = self._thresh.value()
        if self._filter_zeros is not None:
            d['filter_zeros'] = self._filter_zeros.isChecked()
        if self._show_counts is not None:
            d['show_counts'] = self._show_counts.isChecked()
        if self._show_pct is not None:
            d['show_percentages'] = self._show_pct.isChecked()
        if self._label_mode is not None:
            d['label_mode'] = self._label_mode.currentText()
        if self._elem_color_btns:
            d['element_colors'] = {k: b.color() for k, b in self._elem_color_btns.items()}
        if self._elem_explode:
            d['explode'] = {k: sb.value() for k, sb in self._elem_explode.items()}
        if self._display_mode is not None:
            d['display_mode'] = self._display_mode.currentText()
        if self._sample_edits:
            d['sample_name_mappings'] = {
                raw_name: edit.text().strip()
                for raw_name, edit in self._sample_edits.items()
                if edit.text().strip() and edit.text().strip() != raw_name
            }
        if self._pie_style is not None:
            d.update(self._pie_style.collect())
        if self._label_line is not None:
            d.update(self._label_line.collect())
        if self._legend is not None:
            d.update(self._legend.collect())
        if self._export is not None:
            d.update(self._export.collect())
        if self._font_grp is not None:
            d.update(self._font_grp.collect())
        return d

class PieChartDisplayDialog(QDialog):
    def __init__(self, node, parent_window=None):
        """Initialize the element-distribution pie-chart display dialog."""
        super().__init__(parent_window)
        self.node = node
        self.setWindowTitle("Element Distribution Pie Charts")
        self.setMinimumSize(1100, 750)
        self._build_ui()
        self._refresh()
        self.node.configuration_changed.connect(self._refresh)

    def _build_ui(self):
        """
        Build the pie display and standardized bottom action buttons.

        The bottom row routes full workflows to plot-format settings, quantity
        configuration, label-position reset, and figure export.
        """
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)

        self.canvas_widget = MplPieCanvas(self.node.config)
        self.canvas_widget.set_context_menu_callback(self._ctx_menu)
        lay.addWidget(self.canvas_widget)

        bb = QHBoxLayout(); bb.setContentsMargins(0, 4, 0, 0)
        btn_fmt = QPushButton("Plot format settings")
        btn_fmt.clicked.connect(self._open_plot_format_settings)
        btn_qty = QPushButton("Configure plot quantities")
        btn_qty.clicked.connect(self._open_configure_plot_quantities)
        btn_r = QPushButton("Reset layout")
        btn_r.setToolTip("Resets dragged label positions to default.")
        btn_r.clicked.connect(self._reset_layout)
        btn_e = QPushButton("Export figure")
        btn_e.clicked.connect(self._export)
        bb.addWidget(btn_fmt)
        bb.addWidget(btn_qty)
        bb.addWidget(btn_r)
        bb.addWidget(btn_e)
        lay.addLayout(bb)

    def _ctx_menu(self, global_pos, subplot=None):
        """
        Show minimal right-click controls for quick visual toggles and isotope labels.

        Args:
            global_pos (Any): Global screen position for menu placement.
            subplot (dict | None): Subplot dict under the click, if any.
        """
        cfg = self.node.config
        menu = QMenu(self)

        tm = menu.addMenu("Quick Toggles")
        for key, lbl in [
            ('show_counts', 'Show Event Number'),
            ('show_data_values', 'Data Values'),
            ('show_percentages', 'Show Percentages'),
            ('show_connection_lines', 'Connection Lines'),
            ('donut', 'Donut Mode'),
            ('legend_show', 'Legend'),
            ('shadow', 'Shadow'),
            ('label_bbox', 'Label Box'),
        ]:
            a = tm.addAction(lbl); a.setCheckable(True)
            a.setChecked(bool(cfg.get(key, False)))
            a.triggered.connect(lambda _, k=key: self._toggle(k))

        lm = menu.addMenu("Isotope Label")
        for mode in LABEL_MODES:
            a = lm.addAction(mode); a.setCheckable(True)
            a.setChecked(cfg.get('label_mode', 'Symbol') == mode)
            a.triggered.connect(lambda _, v=mode: self._set('label_mode', v))

        menu.addSeparator()
        if subplot is not None:
            exp_sub = menu.addAction("Export this subplot...")
            exp_sub.triggered.connect(lambda _, sp=subplot: self._export_subplot(sp))
        else:
            exp_sub = menu.addAction("Export this subplot... (unavailable)")
            exp_sub.setEnabled(False)
            exp_sub.setToolTip("Right-click directly over a pie subplot to export it individually.")

        menu.addSeparator()
        act_copy_fig = menu.addAction("Copy figure")
        act_copy_fig.triggered.connect(
            lambda: copy_figure_to_clipboard(self.canvas_widget))
        menu.exec(global_pos)

    def _toggle(self, key):
        """
        Toggle a lightweight visual option from the Quick Toggles menu.

        Args:
            key (str): Configuration key to toggle.
        """
        self.node.config[key] = not self.node.config.get(key, False)
        self._refresh()

    def _set(self, key, value):
        """
        Set a configuration value from right-click quick controls.

        Args:
            key (str): Configuration key to update.
            value (Any): New value for that key.
        """
        self.node.config[key] = value
        self._refresh()

    def _export_subplot(self, sp: dict):
        self.canvas_widget.export_one_subplot(sp, self)

    def _reset_labels(self):
        """
        Reset persisted dragged label positions for pie labels.

        Preserved behavior:
            This is the existing pie reset mechanism; no new full-layout reset logic
            is introduced.
        """
        self.canvas_widget.reset_label_positions()
        self._refresh()

    def _reset_layout(self):
        """
        Route standardized reset action to existing pie label-position reset behavior.
        """
        self._reset_labels()

    def _export(self):
        """Open the existing pie-chart figure export workflow."""
        self.canvas_widget.export_figure(self)

    def _open_settings(self):
        """
        Open the legacy combined settings dialog.

        Preserved behavior:
            Kept for compatibility; scoped format/quantity dialogs are the primary
            entry points for the migrated UI contract.
        """
        elems = self._get_available_elements()
        dlg = PieChartSettingsDialog(self.node.config, self.node.input_data, elems, self)
        result = dlg.exec()
        release_window(dlg)
        if result == QDialog.Accepted:
            self.node.config.update(dlg.collect())
            self._refresh()

    def _open_plot_format_settings(self):
        """
        Open pie-chart format settings containing visual and presentation controls.
        """
        _snap = dict(self.node.config)
        elems = self._get_available_elements()
        dlg = PieChartSettingsDialog(
            self.node.config, self.node.input_data, elems, self, scope='format')
        dlg.preview_requested.connect(lambda cfg: (self.node.config.update(cfg), self._refresh()))
        result = dlg.exec()
        release_window(dlg)
        if result == QDialog.Accepted:
            self.node.config.update(dlg.collect())
            self._refresh()
        else:
            self.node.config.clear()
            self.node.config.update(_snap)
            self._refresh()

    def _open_configure_plot_quantities(self):
        """
        Open pie-chart quantity settings containing chart/data/threshold controls.
        """
        _snap = dict(self.node.config)
        elems = self._get_available_elements()
        dlg = PieChartSettingsDialog(
            self.node.config, self.node.input_data, elems, self, scope='quantities')
        dlg.preview_requested.connect(lambda cfg: (self.node.config.update(cfg), self._refresh()))
        result = dlg.exec()
        release_window(dlg)
        if result == QDialog.Accepted:
            self.node.config.update(dlg.collect())
            self._refresh()
        else:
            self.node.config.clear()
            self.node.config.update(_snap)
            self._refresh()

    def _get_available_elements(self):
        """
        Collect sortable element keys available in current plot data.

        Returns:
            list[str]: Elements sorted by mass-order helper.
        """
        pd_data = self.node.extract_plot_data()
        elems = set()
        if pd_data:
            if _is_multi(self.node.input_data):
                for sd in pd_data.values():
                    if 'element_data' in sd:
                        elems.update(sd['element_data'].columns)
            elif 'element_data' in pd_data:
                elems.update(pd_data['element_data'].columns)
        return sort_elements_by_mass(list(elems))

    def _refresh(self):
        try:
            plot_data = self.node.extract_plot_data()
            if not plot_data:
                self.canvas_widget.render([])
                return

            cfg = self.node.config
            # Seed per-element slice colors from an upstream Particle
            # Classifier's chosen bucket colors (label_colors), same as the
            # bar-chart nodes do -- only fills colors the user hasn't
            # manually overridden here.
            seed_suggested_element_colors(cfg, self.node.input_data)
            subplots = []
            per_ml = per_ml_active(cfg, self.node.input_data)

            if _is_multi(self.node.input_data):
                mode = cfg.get('display_mode', PIE_DISPLAY_MODES[0])
                if mode == 'Combined Distribution':
                    comb_data, comb_counts = {}, {}
                    for sn, sd in plot_data.items():
                        d, c = self._calc_single(sd, cfg)
                        factor = per_ml_factor(self.node.input_data, sn) if per_ml else 1.0
                        for k, v in d.items():
                            comb_data[k] = comb_data.get(k, 0) + v
                        for k, v in c.items():
                            comb_counts[k] = comb_counts.get(k, 0) + v * factor
                    subplots.append(
                        self._build_sp(comb_data, comb_counts, cfg, 'Combined', 'combined',
                                       per_ml=per_ml))
                else:
                    for sn, sd in plot_data.items():
                        d, cnt = self._calc_single(sd, cfg)
                        factor = per_ml_factor(self.node.input_data, sn) if per_ml else 1.0
                        if per_ml:
                            cnt = {k: v * factor for k, v in cnt.items()}
                        subplots.append(
                            self._build_sp(d, cnt, cfg, get_display_name(sn, cfg), sn,
                                           per_ml=per_ml))
            else:
                d, cnt = self._calc_single(plot_data, cfg)
                sn = single_sample_name(self.node.input_data)
                factor = per_ml_factor(self.node.input_data, sn) if per_ml else 1.0
                if per_ml:
                    cnt = {k: v * factor for k, v in cnt.items()}
                title = get_display_name(sn, cfg) if sn else 'Element Distribution'
                subplots.append(
                    self._build_sp(d, cnt, cfg, title, 'default',
                                   per_ml=per_ml))

            self.canvas_widget.render(subplots)
        except Exception:
            _itk_log.exception("Handled exception in _refresh")
            traceback.print_exc()

    def _calc_single(self, sample_data, cfg):
        """
        Calculate per-element totals and particle counts for one sample.

        Args:
            sample_data (dict): One sample's extracted element matrix payload.
            cfg (dict): Active display configuration.

        Returns:
            tuple[dict, dict]: (data_totals, particle_counts).
        """
        ed = sample_data.get('element_data')
        if ed is None:
            return {}, {}
        chart_type = cfg.get('chart_type', PIE_CHART_TYPES[0])
        data_totals = {}
        particle_counts = {}
        for col in ed.columns:
            pc = int((ed[col] > 0).sum())
            if pc > 0:
                particle_counts[col] = pc
                if chart_type == 'Particle Count Distribution':
                    data_totals[col] = pc
                else:
                    filt = ed[col][ed[col] > 0] if cfg.get('filter_zeros', True) else ed[col]
                    data_totals[col] = filt.sum()
        return data_totals, particle_counts

    def _build_sp(self, data, orig_counts, cfg, title, key, per_ml=False) -> dict:
        """
        Build one subplot payload consumed by ``MplPieCanvas.render``.

        Args:
            data (dict): Aggregated values by element/combo key.
            orig_counts (dict): Raw particle counts (or particles/mL) by key.
            cfg (dict): Active display configuration.
            title (str): Subplot title.
            key (str): Unique key used for label-position persistence.
            per_ml (bool): When True, count labels show particles/mL values.

        Returns:
            dict: Render payload with labels/sizes/text/colors/title/key.
        """
        empty = {'labels': [], 'sizes': [], 'texts': [],
                 'colors': [], 'title': title, 'key': key}
        if not data:
            return empty
        total = sum(data.values())
        if total == 0:
            return empty

        pcts = {k: (v / total) * 100 for k, v in data.items()}
        thresh = cfg.get('threshold', 1.0)
        main = {k: v for k, v in pcts.items() if v >= thresh}
        others = {k: v for k, v in pcts.items() if v < thresh}
        if others:
            main['Others'] = sum(others.values())

        sorted_e = sorted(main.items(), key=lambda x: x[1], reverse=True)
        labels = [x[0] for x in sorted_e]
        sizes = [x[1] for x in sorted_e]
        ec = cfg.get('element_colors', {})

        colors, texts = [], []
        for i, (lbl, sz) in enumerate(zip(labels, sizes)):
            if lbl == 'Others':
                colors.append('#808080')
                count = sum(orig_counts.get(k, 0) for k in others)
            else:
                colors.append(ec.get(lbl, DEFAULT_PIE_COLORS[i % len(DEFAULT_PIE_COLORS)]))
                count = orig_counts.get(lbl, 0)

            parts = [format_combination_label(lbl, cfg.get('label_mode', 'Symbol'), Renderer.MATHTEXT, cfg)]
            if cfg.get('show_counts', True):
                parts.append(f"({format_per_ml(count, Renderer.MATHTEXT, cfg)} P/mL)" if per_ml else f"({count:,})")
            if cfg.get('show_data_values', False):
                dt = cfg.get('data_type_display', 'Counts')
                if lbl == 'Others':
                    dv = sum(data.get(k, 0) for k in others)
                else:
                    dv = data.get(lbl, 0)
                if 'Mass' in dt:
                    parts.append(f"[{dv:.3g} {units.unit('mass')}]")
                elif 'Moles' in dt:
                    parts.append(f"[{dv:.3g} {units.unit('moles')}]")
                else:
                    parts.append(f"[{int(round(dv)):,} counts]")
            if cfg.get('show_percentages', True):  parts.append(f"{sz:.1f}%")
            texts.append('\n'.join(parts))

        return {'labels': labels, 'sizes': sizes, 'texts': texts,
                'colors': colors, 'title': title, 'key': key}

class PieChartPlotNode(QObject):
    position_changed      = Signal(object)
    configuration_changed = Signal()

    def __init__(self, parent_window=None):
        super().__init__()
        self.title           = "Element Distribution"
        self.node_type       = "pie_chart_plot"
        self.parent_window   = parent_window
        self.position        = None
        self._has_input      = True
        self._has_output     = False
        self.input_channels  = ["input"]
        self.output_channels = []

        self.config = {
            'chart_type':            'Element Distribution',
            'data_type_display':     'Counts',
            'y_axis_unit':           'count',
            'threshold':             1.0,
            'filter_zeros':          True,
            'display_mode':          'Individual Subplots',
            'element_colors':        {},
            'sample_name_mappings':  {},
            'show_counts':           True,
            'show_data_values':      False,
            'show_percentages':      True,
            'label_mode':            'Symbol',
            'show_connection_lines': True,
            'connection_line_color': '#888888',
            'connection_line_style': '-',
            'label_bbox':            True,
            'label_distance':        1.25,
            'label_positions':       {},
            'donut':                 False,
            'donut_hole_size':       0.4,
            'donut_center_text':     '',
            'start_angle':           90,
            'shadow':                False,
            'edge_color':            '#FFFFFF',
            'edge_width':            1.5,
            'explode':               {},
            'legend_show':           False,
            'legend_position':       'best',
            'legend_outside':        False,
            'font_family':           'DejaVu Sans',
            'font_size':             10,
            'font_color':            '#000000',
            'bg_color':              '#FFFFFF',
            'export_format':         'svg',
            'export_dpi':            300,
        }
        self.input_data = None

    def set_position(self, pos):
        if self.position != pos:
            self.position = pos
            self.position_changed.emit(pos)

    def configure(self, parent_window):
        """Open this node's figure, reusing one persistent (hide-on-close) window."""
        from results.shared_plot_utils import show_persistent_figure
        return show_persistent_figure(
            self, lambda: PieChartDisplayDialog(self, parent_window))

    def process_data(self, input_data):
        if not input_data:
            return
        input_data = units.convert_input(input_data)
        # Classifier support is NOT shipped for this node type (see
        # classifier_view.CLASSIFIER_WIP_NODE_TYPES). Undo the
        # classifier's destructive composition collapse and its
        # double_count copies, so this chart plots exactly what it
        # would have plotted with no classifier attached instead of
        # treating each bucket label as though it were an isotope.
        from results import classifier_view as _cv
        self.input_data = _cv.adopt_declassified(self, input_data)
        self.configuration_changed.emit()

    def extract_plot_data(self):
        if not self.input_data:
            return None
        dt = self.config.get('data_type_display', 'Counts')
        dk = {
            'Counts':               'elements',
            'Element Mass (fg)':    'element_mass_fg',
            'Particle Mass (fg)':   'particle_mass_fg',
            'Element Moles (fmol)': 'element_moles_fmol',
            'Particle Moles (fmol)':'particle_moles_fmol',
        }.get(dt, 'elements')
        if self.input_data.get('type') == 'sample_data':
            return self._extract_single(dk)
        elif self.input_data.get('type') == 'multiple_sample_data':
            return self._extract_multi(dk)
        return None

    def _extract_single(self, data_key):
        particles = self.input_data.get('particle_data')
        if not particles:
            return None
        all_elems = sort_isotopes_by_mass({e for p in particles for e in p.get(data_key, {})})
        if not all_elems:
            return None
        mat = []
        for p in particles:
            row = []
            for e in all_elems:
                v = p.get(data_key, {}).get(e, 0)
                row.append(v if (v > 0 and (data_key == 'elements' or not np.isnan(v))) else 0)
            mat.append(row)
        return {'element_data': pd.DataFrame(mat, columns=pd.Index(list(all_elems)))} if mat else None

    def _extract_multi(self, data_key):
        particles = self.input_data.get('particle_data', [])
        names     = self.input_data.get('sample_names', [])
        if not particles:
            return None
        all_elems = sort_isotopes_by_mass({e for p in particles for e in p.get(data_key, {})})
        if not all_elems:
            return None
        sd = {n: [] for n in names}
        for p in particles:
            src = p.get('source_sample')
            if src in sd:
                row = []
                for e in all_elems:
                    v = p.get(data_key, {}).get(e, 0)
                    row.append(
                        v if (v > 0 and (data_key == 'elements' or not np.isnan(v))) else 0)
                sd[src].append(row)
        return ({n: {'element_data': pd.DataFrame(m, columns=pd.Index(list(all_elems)))}
                 for n, m in sd.items() if m} or None)


class ElementCompositionSettingsDialog(QDialog):
    preview_requested = Signal(dict)

    def __init__(self, cfg, input_data, available_combos, parent=None, scope='all'):
        """
        Initialize Element Composition settings dialog with optional scope filtering.

        Args:
            cfg (dict): Current plot configuration.
            input_data (dict): Current node input payload.
            available_combos (list[str]): Combination labels available for wedge styling.
            parent (Any): Parent widget.
            scope (str): ``'format'``, ``'quantities'``, or ``'all'``.

        Preserved behavior:
            Existing config key semantics and scientific/rendering logic remain unchanged;
            this only controls which settings groups are shown together.
        """
        super().__init__(parent)
        if scope == 'format':
            self.setWindowTitle("Element composition plot format settings")
        elif scope == 'quantities':
            self.setWindowTitle("Element composition plot quantities configuration")
        else:
            self.setWindowTitle("Element Composition Settings")
        self.setMinimumWidth(540)
        self._cfg = dict(cfg)
        self._input_data = input_data
        self._available_combos = available_combos
        self._scope = scope

        self._analysis = None
        self._data_type = None
        self._y_unit = None
        self._label_mode = None
        self._display_mode = None
        self._p_thresh = None
        self._pct_thresh = None
        self._show_vals = None
        self._show_counts = None
        self._show_pct = None
        self._show_epct = None
        self._sample_edits: dict[str, QLineEdit] = {}
        self._combo_color_btns: dict[str, _ColorBtn] = {}
        self._combo_explode: dict[str, QDoubleSpinBox] = {}
        self._pie_style = None
        self._label_line = None
        self._legend = None
        self._export = None
        self._font_grp = None
        self._classifier_group = None
        self._build_ui()

    def _build_ui(self):
        """
        Build settings controls for the selected scope.

        Scope behavior:
            - ``quantities`` includes analysis/data type, display mode, and thresholds.
            - ``format`` includes isotope label/render toggles, wedge styling, pie style,
              label lines, legend, export appearance, and font controls.

        Preserved behavior:
            Control meanings and downstream config keys are unchanged.
        """
        root = QVBoxLayout(self)
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        inner = QWidget(); lay = QVBoxLayout(inner)
        scroll.setWidget(inner); root.addWidget(scroll)

        if self._scope in ('all', 'quantities'):
            from results.shared_plot_utils import ClassifierViewGroup
            from results import classifier_view as cv
            self._classifier_group = ClassifierViewGroup(
                self._cfg, self._input_data, cv.ARITY_KEY_SET)
            lay.addWidget(self._classifier_group.build())

        if self._scope in ('all', 'quantities'):
            g1 = QGroupBox("Analysis & Data Type"); f1 = QFormLayout(g1)
            self._analysis = QComboBox()
            self._analysis.addItems(COMP_ANALYSIS_TYPES)
            self._analysis.setCurrentText(
                self._cfg.get('analysis_type', COMP_ANALYSIS_TYPES[0]))
            f1.addRow("Analysis:", self._analysis)
            self._data_type = UnitComboBox()
            self._data_type.addItems(PIE_DATA_TYPES)
            self._data_type.setCurrentText(
                self._cfg.get('data_type_display', PIE_DATA_TYPES[0]))
            f1.addRow("Data Type:", self._data_type)
            self._y_unit = QComboBox()
            self._y_unit.addItem("Particle", "count")
            self._y_unit.addItem("Particle per mL", "per_ml")
            _cu = self._cfg.get('y_axis_unit', 'count')
            self._y_unit.setCurrentIndex(1 if _cu == 'per_ml' else 0)
            if not conc_meta_available(getattr(self, '_input_data', None)):
                _ix = self._y_unit.findData('per_ml')
                _it = self._y_unit.model().item(_ix)
                if _it is not None:
                    _it.setEnabled(False)
                if _cu == 'per_ml':
                    self._y_unit.setCurrentIndex(0)
            f1.addRow("Count Unit:", self._y_unit)
            lay.addWidget(g1)

            if _is_multi(self._input_data):
                g2 = QGroupBox("Multiple Sample Display"); f2 = QFormLayout(g2)
                self._display_mode = QComboBox()
                self._display_mode.addItems(
                    ['Individual Subplots', 'Side by Side Subplots',
                     'Combined Analysis', 'Comparative View'])
                self._display_mode.setCurrentText(
                    self._cfg.get('display_mode', 'Individual Subplots'))
                f2.addRow("Mode:", self._display_mode)
                lay.addWidget(g2)

            g3 = QGroupBox("Thresholds"); f3 = QFormLayout(g3)
            self._p_thresh = QSpinBox()
            self._p_thresh.setRange(1, 10000)
            self._p_thresh.setValue(self._cfg.get('particle_threshold', 10))
            f3.addRow("Min Particles:", self._p_thresh)
            self._pct_thresh = QDoubleSpinBox()
            self._pct_thresh.setRange(0.0, 50.0); self._pct_thresh.setSuffix(" %")
            self._pct_thresh.setValue(self._cfg.get('percentage_threshold', 1.0))
            f3.addRow("Min Percentage:", self._pct_thresh)
            lay.addWidget(g3)

        if self._scope in ('all', 'format'):
            gfmt = QGroupBox("Labels"); ffmt = QFormLayout(gfmt)
            self._label_mode = QComboBox()
            self._label_mode.addItems(LABEL_MODES)
            self._label_mode.setCurrentText(self._cfg.get('label_mode', 'Symbol'))
            ffmt.addRow("Isotope Label:", self._label_mode)
            self._show_vals = QCheckBox("Show Data Values")
            self._show_vals.setChecked(self._cfg.get('show_data_values', True))
            self._show_counts = QCheckBox("Show Counts")
            self._show_counts.setChecked(self._cfg.get('show_counts', True))
            self._show_pct = QCheckBox("Show Percentages")
            self._show_pct.setChecked(self._cfg.get('show_percentages', True))
            self._show_epct = QCheckBox("Show Element % in Combos")
            self._show_epct.setChecked(self._cfg.get('show_element_percentages', False))
            for cb in (self._show_vals, self._show_counts, self._show_pct, self._show_epct):
                ffmt.addRow("", cb)
            lay.addWidget(gfmt)

            if self._available_combos:
                g4 = QGroupBox("Wedge Colours & Explode (Top 15)")
                v4 = QVBoxLayout(g4)
                cc = self._cfg.get('combination_colors', {})
                exp_d = self._cfg.get('explode', {})
                hdr = QHBoxLayout()
                hdr.addWidget(QLabel("<b>Combination</b>"), 4)
                hdr.addWidget(QLabel("<b>Colour</b>"), 1)
                hdr.addWidget(QLabel("<b>Explode</b>"), 2)
                v4.addLayout(hdr)
                for i, combo in enumerate(self._available_combos[:15]):
                    row = QHBoxLayout()
                    short = combo if len(combo) <= 28 else combo[:25] + "…"
                    row.addWidget(QLabel(short), 4)
                    btn = _ColorBtn(cc.get(combo, DEFAULT_COMBO_COLORS[i % len(DEFAULT_COMBO_COLORS)]))
                    self._combo_color_btns[combo] = btn
                    row.addWidget(btn, 1)
                    sb = QDoubleSpinBox()
                    sb.setRange(0.0, 0.30); sb.setSingleStep(0.02); sb.setDecimals(2)
                    sb.setValue(exp_d.get(combo, 0.0))
                    self._combo_explode[combo] = sb
                    row.addWidget(sb, 2)
                    w = QWidget(); w.setLayout(row); v4.addWidget(w)
                lay.addWidget(g4)

            sample_names = []
            if _is_multi(self._input_data):
                sample_names = list(self._input_data.get('sample_names', []))
            else:
                sample_name = single_sample_name(self._input_data)
                if sample_name:
                    sample_names = [sample_name]
            if sample_names:
                g5 = QGroupBox("Sample Names")
                v5 = QVBoxLayout(g5)
                mappings = dict(self._cfg.get('sample_name_mappings', {}))
                for sample_name in sample_names:
                    row = QHBoxLayout()
                    row.addWidget(QLabel(sample_name))
                    edit = QLineEdit(mappings.get(sample_name, sample_name))
                    row.addWidget(edit)
                    self._sample_edits[sample_name] = edit
                    reset_btn = QPushButton("Reset")
                    reset_btn.setFixedWidth(50)
                    reset_btn.clicked.connect(
                        lambda _, raw=sample_name: self._sample_edits[raw].setText(raw))
                    row.addWidget(reset_btn)
                    w = QWidget()
                    w.setLayout(row)
                    v5.addWidget(w)
                lay.addWidget(g5)

            self._pie_style = PieStyleGroup(self._cfg)
            self._label_line = LabelLineGroup(self._cfg)
            self._legend = LegendGroup(self._cfg)
            self._export = ExportGroup(self._cfg)
            for grp in (self._pie_style, self._label_line, self._legend, self._export):
                lay.addWidget(grp.build())

            self._font_grp = FontSettingsGroup(self._cfg)
            lay.addWidget(self._font_grp.build())

        _btn_row = QHBoxLayout()
        _btn_row.addStretch()
        _apply_btn = QPushButton("Apply")
        _done_btn = QPushButton("Done")
        _cancel_btn = QPushButton("Cancel")
        _apply_btn.clicked.connect(lambda: self.preview_requested.emit(self.collect()))
        _done_btn.clicked.connect(self.accept)
        _cancel_btn.clicked.connect(self.reject)
        _btn_row.addWidget(_apply_btn)
        _btn_row.addWidget(_done_btn)
        _btn_row.addWidget(_cancel_btn)
        root.addLayout(_btn_row)

    def collect(self) -> dict:
        """
        Collect only settings for controls that exist in the active scope.

        Returns:
            dict: Config updates to merge into node configuration.

        Preserved behavior:
            Prevents scoped-dialog missing-widget errors and preserves existing values
            outside the current scope when callers use ``config.update(...)``.
        """
        d = dict(self._cfg)
        if self._classifier_group is not None:
            d.update(self._classifier_group.collect())
        if self._analysis is not None:
            d['analysis_type'] = self._analysis.currentText()
        if self._data_type is not None:
            d['data_type_display'] = self._data_type.currentText()
        if self._y_unit is not None:
            d['y_axis_unit'] = self._y_unit.currentData()
        if self._p_thresh is not None:
            d['particle_threshold'] = self._p_thresh.value()
        if self._pct_thresh is not None:
            d['percentage_threshold'] = self._pct_thresh.value()
        if self._show_vals is not None:
            d['show_data_values'] = self._show_vals.isChecked()
        if self._show_counts is not None:
            d['show_counts'] = self._show_counts.isChecked()
        if self._show_pct is not None:
            d['show_percentages'] = self._show_pct.isChecked()
        if self._show_epct is not None:
            d['show_element_percentages'] = self._show_epct.isChecked()
        if self._label_mode is not None:
            d['label_mode'] = self._label_mode.currentText()
        if self._combo_color_btns:
            d['combination_colors'] = {k: b.color() for k, b in self._combo_color_btns.items()}
        if self._combo_explode:
            d['explode'] = {k: sb.value() for k, sb in self._combo_explode.items()}
        if self._display_mode is not None:
            d['display_mode'] = self._display_mode.currentText()
        if self._sample_edits:
            d['sample_name_mappings'] = {
                raw_name: edit.text().strip()
                for raw_name, edit in self._sample_edits.items()
                if edit.text().strip() and edit.text().strip() != raw_name
            }
        if self._pie_style is not None:
            d.update(self._pie_style.collect())
        if self._label_line is not None:
            d.update(self._label_line.collect())
        if self._legend is not None:
            d.update(self._legend.collect())
        if self._export is not None:
            d.update(self._export.collect())
        if self._font_grp is not None:
            d.update(self._font_grp.collect())
        return d


class ElementCompositionDisplayDialog(QDialog):
    def __init__(self, node, parent_window=None):
        """Initialize the Element Composition pie-chart display dialog."""
        super().__init__(parent_window)
        self.node = node
        self.setWindowTitle("Element Combination Analysis")
        self.setMinimumSize(1100, 750)
        self._build_ui()
        self._refresh()
        self.node.configuration_changed.connect(self._refresh)

    def _build_ui(self):
        """
        Build display canvas and standardized bottom action buttons.

        The four buttons route format settings, quantity configuration, label reset,
        and figure export while preserving existing rendering behavior.
        """
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)

        self.canvas_widget = MplPieCanvas(self.node.config)
        self.canvas_widget.set_context_menu_callback(self._ctx_menu)
        lay.addWidget(self.canvas_widget)

        bb = QHBoxLayout(); bb.setContentsMargins(0, 4, 0, 0)
        btn_fmt = QPushButton("Plot format settings")
        btn_fmt.clicked.connect(self._open_plot_format_settings)
        btn_qty = QPushButton("Configure plot quantities")
        btn_qty.clicked.connect(self._open_configure_plot_quantities)
        btn_r = QPushButton("Reset layout")
        btn_r.setToolTip("Resets dragged label positions to default.")
        btn_r.clicked.connect(self._reset_layout)
        btn_e = QPushButton("Export figure")
        btn_e.clicked.connect(self._export)
        bb.addWidget(btn_fmt)
        bb.addWidget(btn_qty)
        bb.addWidget(btn_r)
        bb.addWidget(btn_e)
        lay.addLayout(bb)

    def _ctx_menu(self, global_pos, subplot=None):
        """
        Show minimal right-click controls for quick visual toggles and isotope labels.

        Args:
            global_pos (Any): Global screen position for menu placement.
            subplot (dict | None): Subplot dict under the click, if any.
        """
        cfg = self.node.config
        menu = QMenu(self)

        tm = menu.addMenu("Quick Toggles")
        for key, lbl in [
            ('show_data_values', 'Data Values'),
            ('show_counts', 'Event Number'),
            ('show_percentages', 'Percentages'),
            ('show_connection_lines', 'Connection Lines'),
            ('donut', 'Donut Mode'),
            ('legend_show', 'Legend'),
            ('shadow', 'Shadow'),
            ('label_bbox', 'Label Box'),
        ]:
            a = tm.addAction(lbl); a.setCheckable(True)
            a.setChecked(bool(cfg.get(key, False)))
            a.triggered.connect(lambda _, k=key: self._toggle(k))

        lm = menu.addMenu("Isotope Label")
        for mode in LABEL_MODES:
            a = lm.addAction(mode); a.setCheckable(True)
            a.setChecked(cfg.get('label_mode', 'Symbol') == mode)
            a.triggered.connect(lambda _, v=mode: self._set('label_mode', v))

        menu.addSeparator()
        if subplot is not None:
            exp_sub = menu.addAction("Export this subplot...")
            exp_sub.triggered.connect(lambda _, sp=subplot: self._export_subplot(sp))
        else:
            exp_sub = menu.addAction("Export this subplot... (unavailable)")
            exp_sub.setEnabled(False)
            exp_sub.setToolTip("Right-click directly over a pie subplot to export it individually.")

        menu.addSeparator()
        act_copy_fig = menu.addAction("Copy figure")
        act_copy_fig.triggered.connect(
            lambda: copy_figure_to_clipboard(self.canvas_widget))
        menu.exec(global_pos)

    def _toggle(self, key):
        """
        Toggle a quick visual setting from the context menu.

        Args:
            key (str): Config key representing a visual display toggle.
        """
        self.node.config[key] = not self.node.config.get(key, False)
        self._refresh()

    def _set(self, key, value):
        """
        Set a config value from right-click quick controls.

        Args:
            key (str): Config key to update.
            value (Any): New value to set.
        """
        self.node.config[key] = value
        self._refresh()

    def _export_subplot(self, sp: dict):
        self.canvas_widget.export_one_subplot(sp, self)

    def _reset_labels(self):
        """
        Reset persisted dragged label positions for composition pie labels.

        Preserved behavior:
            This keeps the existing pie-label reset path and does not introduce a
            different subplot-layout reset mechanism.
        """
        self.canvas_widget.reset_label_positions()
        self._refresh()

    def _reset_layout(self):
        """Route standardized reset action to existing label-position reset behavior."""
        self._reset_labels()

    def _export(self):
        """Open the existing figure export workflow for composition pie charts."""
        self.canvas_widget.export_figure(self)

    def _get_actual_combos(self) -> list[str]:
        """
        Collect combinations ordered by particle-count prominence.

        Returns:
            list[str]: Combination keys sorted descending by particle count.
        """
        plot_data = self.node.extract_plot_data()
        if not plot_data:
            return []
        all_c: dict = {}
        if _is_multi(self.node.input_data):
            for sd in plot_data.values():
                for c, info in sd.items():
                    all_c[c] = all_c.get(c, 0) + info.get('particle_count', 0)
        else:
            for c, info in plot_data.items():
                all_c[c] = info.get('particle_count', 0)
        return [k for k, _ in sorted(all_c.items(), key=lambda x: x[1], reverse=True)]

    def _open_settings(self):
        """
        Open the legacy all-in-one settings dialog for compatibility.

        Preserved behavior:
            Existing combined settings flow remains available internally; bottom
            buttons use scoped dialogs.
        """
        combos = self._get_actual_combos()
        dlg = ElementCompositionSettingsDialog(
            self.node.config, self.node.input_data, combos, self)
        result = dlg.exec()
        release_window(dlg)
        if result == QDialog.Accepted:
            self.node.config.update(dlg.collect())
            self._refresh()

    def _open_plot_format_settings(self):
        """
        Open format-scoped composition settings dialog.

        This route handles visual/formatting controls only.
        """
        _snap = dict(self.node.config)
        combos = self._get_actual_combos()
        dlg = ElementCompositionSettingsDialog(
            self.node.config, self.node.input_data, combos, self, scope='format')
        dlg.preview_requested.connect(lambda cfg: (self.node.config.update(cfg), self._refresh()))
        result = dlg.exec()
        release_window(dlg)
        if result == QDialog.Accepted:
            self.node.config.update(dlg.collect())
            self._refresh()
        else:
            self.node.config.clear()
            self.node.config.update(_snap)
            self._refresh()

    def _open_configure_plot_quantities(self):
        """
        Open quantities-scoped composition settings dialog.

        This route handles scientific quantity/configuration controls only.
        """
        _snap = dict(self.node.config)
        combos = self._get_actual_combos()
        dlg = ElementCompositionSettingsDialog(
            self.node.config, self.node.input_data, combos, self, scope='quantities')
        dlg.preview_requested.connect(lambda cfg: (self.node.config.update(cfg), self._refresh()))
        result = dlg.exec()
        release_window(dlg)
        if result == QDialog.Accepted:
            self.node.config.update(dlg.collect())
            self._refresh()
        else:
            self.node.config.clear()
            self.node.config.update(_snap)
            self._refresh()

    def _refresh(self):
        """
        Recompute subplot payloads and redraw the composition pie canvas.

        Preserved behavior:
            Analysis/data calculations and display-mode semantics remain unchanged.
        """
        try:
            plot_data = self.node.extract_plot_data()
            if not plot_data:
                self.canvas_widget.render([])
                return

            cfg = self.node.config
            subplots = []
            per_ml = per_ml_active(cfg, self.node.input_data)

            if _is_multi(self.node.input_data):
                mode = cfg.get('display_mode', 'Individual Subplots')
                if mode == 'Combined Analysis':
                    comb: dict = {}
                    comb_pml: dict = {}
                    for sn, sd in plot_data.items():
                        factor = per_ml_factor(self.node.input_data, sn) if per_ml else 0.0
                        for k, v in sd.items():
                            if k not in comb:
                                comb[k] = {'particle_count': 0, 'data_value': 0, 'elements': {}}
                            comb[k]['particle_count'] += v.get('particle_count', 0)
                            comb[k]['data_value'] += v.get('data_value', 0)
                            comb_pml[k] = comb_pml.get(k, 0.0) + v.get('particle_count', 0) * factor
                    subplots.append(
                        self._build_sp(self._calc_data(comb, cfg), cfg, 'Combined', 'combined',
                                       per_ml=per_ml, pml_map=comb_pml))
                else:
                    for sn, sd in plot_data.items():
                        data = self._calc_data(sd, cfg)
                        factor = per_ml_factor(self.node.input_data, sn) if per_ml else 0.0
                        subplots.append(
                            self._build_sp(data, cfg, get_display_name(sn, cfg), sn,
                                           per_ml=per_ml, pml_factor=factor))
            else:
                data = self._calc_data(plot_data, cfg)
                sn = single_sample_name(self.node.input_data)
                factor = per_ml_factor(self.node.input_data, sn) if per_ml else 0.0
                title = get_display_name(sn, cfg) if sn else 'Element Combinations'
                subplots.append(
                    self._build_sp(data, cfg, title, 'default',
                                   per_ml=per_ml, pml_factor=factor))

            self.canvas_widget.render(subplots)
        except Exception:
            _itk_log.exception("Handled exception in _refresh")
            traceback.print_exc()

    def _calc_data(self, plot_data, cfg) -> dict:
        """
        Compute analysis-specific composition buckets from raw plot data.

        Args:
            plot_data (dict): Combination-level data for one view/sample.
            cfg (dict): Active plot configuration.

        Returns:
            dict: Filtered/aggregated composition data used for pie rendering.

        Preserved behavior:
            Scientific meaning of analysis types and thresholds is unchanged.
        """
        at = cfg.get('analysis_type', COMP_ANALYSIS_TYPES[0])
        pt = cfg.get('particle_threshold', 10)
        filtered = {k: v for k, v in plot_data.items()
                    if v.get('particle_count', 0) >= pt}

        if at == 'Single vs Multiple Elements':
            res = {
                'Single Elements': {'particle_count': 0, 'data_value': 0, 'elements': {}},
                'Multiple Elements': {'particle_count': 0, 'data_value': 0, 'elements': {}},
            }
            for k, v in filtered.items():
                tgt = ('Single Elements' if len(k.split(',')) == 1
                       else 'Multiple Elements')
                res[tgt]['particle_count'] += v.get('particle_count', 0)
                res[tgt]['data_value'] += v.get('data_value', 0)
            return {k: v for k, v in res.items() if v['particle_count'] > 0}

        return filtered

    def _build_sp(self, data, cfg, title, key, per_ml=False,
                  pml_factor=0.0, pml_map=None) -> dict:
        """
        Build one subplot payload consumed by ``MplPieCanvas.render``.

        Args:
            data (dict): Composition data bucket.
            cfg (dict): Active plot configuration.
            title (str): Subplot title.
            key (str): Unique key used for label-position persistence.

        Returns:
            dict: Render payload with labels/sizes/text/colors/title/key.

        Preserved behavior:
            Label text and percentages follow existing semantics, including isotope
            label mode formatting and threshold handling.
        """
        empty = {'labels': [], 'sizes': [], 'texts': [],
                 'colors': [], 'title': title, 'key': key}
        if not data:
            return empty
        dt = cfg.get('data_type_display', 'Counts')
        val_key = 'particle_count' if dt == 'Counts' else 'data_value'
        total = sum(v.get(val_key, 0) for v in data.values())
        if total == 0:
            return empty

        pcts = {k: (v.get(val_key, 0) / total) * 100 for k, v in data.items()}
        thresh = cfg.get('percentage_threshold', 1.0)
        main = {k: v for k, v in pcts.items() if v >= thresh}
        others = {k: v for k, v in pcts.items() if v < thresh}
        if others:
            main['Others'] = sum(others.values())

        sorted_c = sorted(main.items(), key=lambda x: x[1], reverse=True)
        labels = [x[0] for x in sorted_c]
        sizes = [x[1] for x in sorted_c]
        cc = cfg.get('combination_colors', {})

        colors, texts = [], []
        for i, (lbl, sz) in enumerate(zip(labels, sizes)):
            if lbl == 'Others':
                colors.append('#808080')
                pc = sum(data[k].get('particle_count', 0) for k in others)
                dv = sum(data[k].get('data_value', 0) for k in others)
                elems = {}
            else:
                colors.append(cc.get(lbl, DEFAULT_COMBO_COLORS[i % len(DEFAULT_COMBO_COLORS)]))
                pc = data[lbl].get('particle_count', 0) if lbl in data else 0
                dv = data[lbl].get('data_value', 0) if lbl in data else 0
                elems = data[lbl].get('elements', {}) if lbl in data else {}

            mode = cfg.get('label_mode', 'Symbol')
            parts = [format_combination_label(lbl, mode, Renderer.MATHTEXT, cfg)]
            if cfg.get('show_counts', True):
                if per_ml:
                    if pml_map is not None:
                        pc_pml = sum(pml_map.get(k, 0.0) for k in others) if lbl == 'Others' else pml_map.get(lbl, 0.0)
                    else:
                        pc_pml = pc * pml_factor
                    parts.append(f"({format_per_ml(pc_pml, Renderer.MATHTEXT, cfg)} P/mL)")
                else:
                    parts.append(f"({pc:,} particles)")
            if cfg.get('show_data_values', True):
                if 'Mass' in dt:
                    parts.append(f"[{dv:.3g} {units.unit('mass')}]")
                elif 'Moles' in dt:
                    parts.append(f"[{dv:.3g} {units.unit('moles')}]")
                else:
                    parts.append(f"[{int(round(dv)):,} counts]")
            if cfg.get('show_percentages', True):
                parts.append(f"{sz:.1f}%")
            if cfg.get('show_element_percentages', False) and elems and len(elems) > 1:
                tot = sum(elems.values())
                if tot > 0:
                    e_txt = []
                    for e, v in sorted(elems.items(), key=lambda x: x[1], reverse=True)[:3]:
                        ep = (v / tot) * 100
                        ef = format_element_label(e, mode, Renderer.MATHTEXT, cfg)
                        e_txt.append(f"{ef}:{ep:.0f}%")
                    parts.append(' | '.join(e_txt))
            texts.append('\n'.join(parts))

        return {'labels': labels, 'sizes': sizes, 'texts': texts,
                'colors': colors, 'title': title, 'key': key}

class ElementCompositionPlotNode(QObject):
    position_changed      = Signal(object)
    configuration_changed = Signal()

    def __init__(self, parent_window=None):
        super().__init__()
        self.title           = "Element Composition"
        self.node_type       = "element_composition_plot"
        self.parent_window   = parent_window
        self.position        = None
        self._has_input      = True
        self._has_output     = False
        self.input_channels  = ["input"]
        self.output_channels = []

        self.config = {
            'analysis_type':             'Single vs Multiple Elements',
            'data_type_display':         'Counts',
            'y_axis_unit':               'count',
            'particle_threshold':        10,
            'percentage_threshold':      1.0,
            'filter_zeros':              True,
            'display_mode':              'Individual Subplots',
            'combination_colors':        {},
            'sample_name_mappings':      {},
            'show_data_values':          True,
            'show_counts':               True,
            'show_percentages':          True,
            'show_element_percentages':  False,
            'label_mode':                'Symbol',
            'show_connection_lines':     True,
            'connection_line_color':     '#888888',
            'connection_line_style':     '-',
            'label_bbox':                True,
            'label_distance':            1.25,
            'label_positions':           {},
            'donut':                     False,
            'donut_hole_size':           0.4,
            'donut_center_text':         '',
            'start_angle':               90,
            'shadow':                    False,
            'edge_color':                '#FFFFFF',
            'edge_width':                1.5,
            'explode':                   {},
            'legend_show':               False,
            'legend_position':           'best',
            'legend_outside':            False,
            'font_family':               'DejaVu Sans',
            'font_size':                 10,
            'font_color':                '#000000',
            'bg_color':                  '#FFFFFF',
            'export_format':             'svg',
            'export_dpi':                300,
        }
        self.input_data = None

    def set_position(self, pos):
        if self.position != pos:
            self.position = pos
            self.position_changed.emit(pos)

    def configure(self, parent_window):
        """Open this node's figure, reusing one persistent (hide-on-close) window."""
        from results.shared_plot_utils import show_persistent_figure
        return show_persistent_figure(
            self, lambda: ElementCompositionDisplayDialog(self, parent_window))

    def process_data(self, input_data):
        if not input_data:
            return
        input_data = units.convert_input(input_data)
        # Classifier support is NOT shipped for this node type (see
        # classifier_view.CLASSIFIER_WIP_NODE_TYPES). Undo the
        # classifier's destructive composition collapse and its
        # double_count copies, so this chart plots exactly what it
        # would have plotted with no classifier attached instead of
        # treating each bucket label as though it were an isotope.
        from results import classifier_view as _cv
        self.input_data = _cv.adopt_declassified(self, input_data)
        self.configuration_changed.emit()

    def extract_plot_data(self):
        if not self.input_data:
            return None
        dt = self.config.get('data_type_display', 'Counts')
        dk = {
            'Counts':               'elements',
            'Element Mass (fg)':    'element_mass_fg',
            'Particle Mass (fg)':   'particle_mass_fg',
            'Element Moles (fmol)': 'element_moles_fmol',
            'Particle Moles (fmol)':'particle_moles_fmol',
        }.get(dt, 'elements')
        if self.input_data.get('type') == 'sample_data':
            return self._extract_single_enhanced(dk)
        elif self.input_data.get('type') == 'multiple_sample_data':
            return self._extract_multi_enhanced(dk)
        return None

    def _extract_single_enhanced(self, data_key):
        particles = self.input_data.get('particle_data')
        if not particles:
            return None
        combos: dict = {}
        for p in particles:
            elems = {
                e: v for e, v in p.get(data_key, {}).items()
                if v > 0 and (data_key == 'elements' or not np.isnan(v))
            }
            if elems:
                c_name = ', '.join(sorted(elems.keys()))
                if c_name not in combos:
                    combos[c_name] = {'particle_count': 0, 'data_value': 0, 'elements': {}}
                combos[c_name]['particle_count'] += 1
                combos[c_name]['data_value']     += sum(elems.values())
                for e, v in elems.items():
                    combos[c_name]['elements'][e] = combos[c_name]['elements'].get(e, 0) + v
        return combos or None

    def _extract_multi_enhanced(self, data_key):
        particles = self.input_data.get('particle_data', [])
        names     = self.input_data.get('sample_names', [])
        if not particles:
            return None
        sd = {n: {} for n in names}
        for p in particles:
            src = p.get('source_sample')
            if src not in sd:
                continue
            elems = {
                e: v for e, v in p.get(data_key, {}).items()
                if v > 0 and (data_key == 'elements' or not np.isnan(v))
            }
            if elems:
                c_name = ', '.join(sorted(elems.keys()))
                if c_name not in sd[src]:
                    sd[src][c_name] = {'particle_count': 0, 'data_value': 0, 'elements': {}}
                sd[src][c_name]['particle_count'] += 1
                sd[src][c_name]['data_value']     += sum(elems.values())
                for e, v in elems.items():
                    sd[src][c_name]['elements'][e] = sd[src][c_name]['elements'].get(e, 0) + v
        return {k: v for k, v in sd.items() if v} or None