from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QComboBox,
    QSpinBox, QDoubleSpinBox, QCheckBox, QGroupBox, QPushButton,
    QLineEdit, QScrollArea, QWidget, QMenu, QDialogButtonBox, QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox,
    QColorDialog, QTabWidget,
)
from PySide6.QtCore import Qt, Signal, QObject, QEvent
from PySide6.QtGui import QColor, QCursor
import pyqtgraph as pg
import numpy as np
import re

from results.shared_plot_utils import copy_figure_to_clipboard, equalize_panels
from results.utils_sort import sort_isotopes_by_mass
from results.shared_plot_utils import (
    FONT_FAMILIES, FontSettingsGroup, DATA_TYPE_OPTIONS, DATA_KEY_MAPPING, get_font_config,
    apply_font_to_pyqtgraph, set_axis_labels, LABEL_MODES, format_label_text_tokens,
    Renderer, apply_saturation_filter, concat_frames,
    apply_zero_filter, apply_log_transform,
    evaluate_equation_array, build_element_matrix, find_top_correlations,
    create_single_color_scatter, create_color_mapped_scatter, add_trend_line,
    CustomColorBar, make_viridis_colormap,
    get_sample_color, get_display_name,
    download_pyqtgraph_figure, pick_color_hex, _QT_LINE,
    _apply_box, parse_element_label, release_window, clear_plot_layout)
from results import trend_selection as _sel
from utils.unit import units
from widget.unit_combo import UnitComboBox
import logging
_itk_log = logging.getLogger("IsotopeTrack.results.results_correlation")

try:
    from results.results_bar_charts import (
        EnhancedGraphicsLayoutWidget, _PlotWidgetAdapter,
    )
    try:
        from widget.custom_plot_widget import PlotSettingsDialog as _PlotSettingsDialog
        _CUSTOM_PLOT_AVAILABLE = True
    except Exception:
        _itk_log.exception("Handled exception in <module>")
        _PlotSettingsDialog = None
        _CUSTOM_PLOT_AVAILABLE = False
except Exception:
    _itk_log.exception("Handled exception in <module>")
    EnhancedGraphicsLayoutWidget = pg.GraphicsLayoutWidget
    _PlotWidgetAdapter = None
    _CUSTOM_PLOT_AVAILABLE = False


TREND_LINE_CHOICES = {
    '1': 'One line',
    'auto': 'Find how many (1 to 3)',
    '2': 'Two lines',
    '3': 'Three lines',
}
"""How many straight trend lines the correlation plot fits."""

TREND_LINE_COLORS = ['#1D4ED8', '#047857', '#B45309']
"""Colours of the second and third lines when one sample's points split."""


def _log_user_action(description: str, context: dict | None = None):
    """Record a click in the user-action log, if logging is running."""
    try:
        from tools.logging_utils import logging_manager
        ual = logging_manager.get_user_action_logger()
    except Exception:
        _itk_log.debug("User-action logger unavailable")
        return
    if ual is not None:
        ual.log_action("CLICK", description, context or {})


STATS_MAX_LINES = 6
"""Samples listed in one plot's statistics box before the rest are counted."""

QUANTITY_NAMES = {
    'Counts': 'counts',
    'Element Mass (fg)': 'mass (fg)',
    'Particle Mass (fg)': 'particle mass (fg)',
    'Element Moles (fmol)': 'moles (fmol)',
    'Particle Moles (fmol)': 'particle moles (fmol)',
    'Element Diameter (nm)': 'diameter (nm)',
    'Particle Diameter (nm)': 'particle diameter (nm)',
}
"""How each data type reads after an element name, as in the Figure Builder."""


def quantity_name(data_type: str) -> str:
    """Quantity and unit written after an element, e.g. ``mass (fg)`` for Element Mass (fg)."""
    return QUANTITY_NAMES.get(data_type, data_type.lower())


def _num(value: float) -> str:
    """A fitted coefficient with three significant figures, large or small ones as a × 10ⁿ."""
    if value == 0 or 1e-3 <= abs(value) < 1e4:
        return f"{value:.3g}"
    mantissa, exponent = f"{value:.2e}".split('e')
    return f"{float(mantissa):.3g}×10<sup>{int(exponent)}</sup>"


def line_equation_html(slope: float, intercept: float, log_x: bool, log_y: bool) -> str:
    """The fitted line written in the data's own terms, as the Figure Builder writes it.

    The line is fitted in plotted space. With both axes logarithmic it is the
    power law ``y = A·x^b``; with one log axis the matching semi-log form.
    """
    sign = '+' if intercept >= 0 else '−'
    if log_x and log_y:
        return f"y = {_num(10 ** intercept)}·x<sup>{_num(slope)}</sup>"
    if log_y:
        return f"log y = {_num(slope)}x {sign} {_num(abs(intercept))}"
    if log_x:
        return f"y = {_num(slope)}·log x {sign} {_num(abs(intercept))}"
    return f"y = {_num(slope)}x {sign} {_num(abs(intercept))}"


def _stats_line(x, y, cfg) -> str:
    """Fitted line, Pearson r and particle count of one series, for the statistics box.

    The equation follows the trend-line toggle and r the correlation toggle;
    r is the same Pearson coefficient as before, on the plotted values.
    """
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    parts = []
    if cfg.get('show_trendline', True) and len(x) > 1 and np.ptp(x) > 0:
        slope, intercept = np.polyfit(x, y, 1)
        parts.append(line_equation_html(float(slope), float(intercept),
                                        bool(cfg.get('log_x')), bool(cfg.get('log_y'))))
    if cfg.get('show_correlation', True):
        r = float(np.corrcoef(x, y)[0, 1])
        if np.isfinite(r):
            parts.append(f"r = {r:.3f}")
    if not parts:
        return ''
    parts.append(f"n = {len(x):,}")
    return ' &nbsp;·&nbsp; '.join(parts)


def _tidy_axes(pi):
    """Plain tick numbers on both axes and room for the y title.

    Values are never rescaled with an SI factor such as ``×1e+12``; log
    tick labels are thinned app-wide (see ``utils.pyqtgraph_patches``).
    """
    for side in ('bottom', 'left'):
        pi.getAxis(side).enableAutoSIPrefix(False)
    left = pi.getAxis('left')
    if not getattr(left, '_itk_room', False):
        left._updateWidth = _with_label_room(left, left._updateWidth)
        left._itk_room = True
        left._updateWidth()


def _with_label_room(axis, update_width):
    """Widen a left axis so its title never sits on top of the tick numbers.

    PyQtGraph leaves room for only 80 % of the title's height, which a large
    title font overflows.
    """
    def update():
        update_width()
        if axis.fixedWidth is None and axis.label.isVisible():
            w = axis.maximumWidth() + axis.label.boundingRect().height() * 0.5 + 6
            axis.setMaximumWidth(w)
            axis.setMinimumWidth(w)
    return update


def _matrix_with_counts(particles, data_key):
    """Particles × elements table of *data_key*, carrying the counts for the saturation check.

    Saturation is a detector limit in counts, so the particles' counts ride
    along in ``attrs['counts']`` whatever quantity is plotted.
    """
    df = build_element_matrix(particles, data_key)
    if df is not None and data_key != 'elements':
        df.attrs['counts'] = build_element_matrix(particles, 'elements')
    return df


def _fit_trend_lines(x, y, cfg):
    """Fit the configured number of lines to already-prepared plot data.

    Returns ``None`` with too few points, so the caller draws the usual
    single line instead.
    """
    from results.multi_trend import fit_trends
    choice = str(cfg.get('trend_lines', '1'))
    try:
        return fit_trends(x, y, 'auto' if choice == 'auto' else int(choice))
    except Exception:
        _itk_log.exception("Several-line fit failed")
        return None


def _draw_trend_lines(pi, x, y, trends, cfg, color, series=None):
    """Draw each fitted line over its own particles, with its r and ratio.

    A one-line result is drawn like the usual trend line. With several,
    each line gets its own colour (the first keeps the sample's colour), is
    drawn over the x range of its own particles, and is named in the plot's
    legend with its r and, on log-log axes with a slope near one, the ratio
    it stands for. Points can be recoloured to show which line each belongs
    to; they are drawn first so every line stays on top.
    """
    from results.multi_trend import describe
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    log_xy = bool(cfg.get('log_x')) and bool(cfg.get('log_y'))
    several = len(trends.lines) > 1
    colors = [color if j == 0 else TREND_LINE_COLORS[(j - 1) % len(TREND_LINE_COLORS)]
              for j in range(len(trends.lines))]
    if several and cfg.get('trend_color_points', False):
        for j in range(len(trends.lines)):
            pick = trends.labels == j
            if pick.any():
                create_single_color_scatter(pi, x[pick], y[pick], cfg, colors[j])
    if several and cfg.get('show_correlation', True) and pi.legend is None:
        pi.addLegend(offset=(10, 10), labelTextSize='9pt')
    for j, line in enumerate(trends.lines):
        pick = trends.labels == j
        if int(pick.sum()) < 2:
            continue
        lo, hi = np.percentile(x[pick], [2, 98])
        xs = np.linspace(lo, hi, 100)
        name = None
        if several and cfg.get('show_correlation', True):
            ratio = (f", ratio {10 ** line.intercept:.3g}" if log_xy and abs(line.slope - 1) <= 0.1
                     else "")
            prefix = f"{series}, " if series else ""
            name = f"{prefix}line {j + 1}: r = {line.r:.3f}{ratio} (n = {line.n:,})"
        ys = line.intercept + line.slope * xs
        if several:
            halo = pg.PlotDataItem(x=xs, y=ys, pen=pg.mkPen(color='w', width=5.5))
            halo.setZValue(10)
            pi.addItem(halo)
            shade = QColor(colors[j]).darker(150)
        else:
            shade = QColor(colors[j])
        item = pg.PlotDataItem(x=xs, y=ys, name=name,
                               pen=pg.mkPen(color=shade, style=Qt.DashLine, width=2.5))
        item.setZValue(11)
        pi.addItem(item)
        _itk_log.debug("Trend line %d: %s", j + 1, describe(line, bool(cfg.get('log_x')),
                                                            bool(cfg.get('log_y'))))


class CorrelationSettingsDialog(QDialog):
    """Full settings dialog opened from the right-click → Configure… action."""

    preview_requested = Signal(dict)

    def __init__(self, config: dict, available_elements: list,
                 is_multi: bool, sample_names: list,
                 scope: str = "all", parent=None, plot_data=None,
                 input_data=None):
        super().__init__(parent)
        self._scope = scope if scope in {"format", "quantities", "all"} else "all"
        self._plot_data = plot_data
        self._input_data = input_data
        self._classifier_group = None
        if self._scope == "format":
            self.setWindowTitle("Correlation plot format settings")
        elif self._scope == "quantities":
            self.setWindowTitle("Correlation quantities configuration")
        else:
            self.setWindowTitle("Correlation Plot Settings")
        self.setMinimumWidth(460)
        self._config = dict(config)
        self._elements = available_elements
        self._is_multi = is_multi
        self._sample_names = sample_names
        self.display_mode = None
        self._sample_name_edits = None
        self._sample_color_buttons = None
        self._sample_colors = dict(self._config.get('sample_colors', {}))
        self._single_sample_color = self._config.get('single_sample_color', '#3B82F6')
        self._single_sample_color_btn = None
        self._show_r_checkboxes = {}
        self._format_groups = []
        self._quantity_groups = []
        self._build_ui()

    # ── UI construction ──────────────────────

    def _sample_point_colors_available(self) -> bool:
        """Return whether sample-owned colors currently drive scatter points.

        Returns:
            bool: ``True`` when Correlation is not using element-based
                color-mapped points through the active ``Color by`` selection.

        Preserved behavior:
            This only gates format-settings controls. It does not change
            plotted values, correlation math, or the existing color-mapped
            scatter rendering path.
        """
        if self._config.get('mode', 'Simple Element Correlation') != 'Simple Element Correlation':
            return True
        return self._config.get('color_element', 'None') == 'None'

    def _sample_point_color_unavailable_text(self) -> str:
        """Return the explanatory note for disabled sample point colors.

        Returns:
            str: Short user-facing explanation shown when ``Color by`` owns
                point appearance instead of per-sample colors.
        """
        color_element = self._config.get('color_element', 'None')
        if color_element and color_element != 'None':
            return (
                "Sample point colors are unavailable because points are "
                f"colored by the selected Color By element: {color_element}."
            )
        return "Sample point colors are unavailable for the current plot mode."

    def _style_color_button(self, button: QPushButton, color: str) -> None:
        """Apply a compact swatch preview to a Correlation color button.

        Args:
            button (QPushButton): Swatch button to update.
            color (str): Hex color string to preview.
        """
        button.setStyleSheet(f"background:{color};")

    def _sample_display_label(self, sample_name: str) -> str:
        """Return the visible display label for one raw sample key.

        Args:
            sample_name (str): Raw canonical sample key.

        Returns:
            str: Current display label, falling back to the raw sample key.
        """
        return get_display_name(sample_name, self._config)

    def _pick_single_sample_color(self) -> None:
        """Pick the actual single-sample scatter point color."""
        picked = pick_color_hex(
            self._single_sample_color,
            owner=self,
            title="Point Color",
        )
        if picked:
            self._single_sample_color = picked
            if self._single_sample_color_btn is not None:
                self._style_color_button(self._single_sample_color_btn, picked)

    def _pick_sample_color(self, sample_name: str, button: QPushButton) -> None:
        """Pick one canonical scatter color for a raw multi-sample key.

        Args:
            sample_name (str): Raw canonical sample key whose point color is
                being edited.
            button (QPushButton): Swatch button previewing the current color.
        """
        initial = self._sample_colors.get(sample_name, '#3B82F6')
        picked = pick_color_hex(initial, owner=self, title="Sample Point Color")
        if picked:
            self._sample_colors[sample_name] = picked
            self._style_color_button(button, picked)

    def _reset_sample_color(self, sample_name: str, sample_index: int,
                            button: QPushButton) -> None:
        """Reset one sample color override back to palette fallback.

        Args:
            sample_name (str): Raw canonical sample key to clear.
            sample_index (int): Stable palette index for this sample.
            button (QPushButton): Swatch button to refresh after clearing.
        """
        self._sample_colors.pop(sample_name, None)
        fallback = get_sample_color(sample_name, sample_index, {'sample_colors': {}})
        self._style_color_button(button, fallback)

    def _build_ui(self):
        """
        Build settings UI sections and mark each section as format or quantities.

        A single dialog class is reused for both bottom-button routes. Scope
        visibility and scope-aware collection prevent duplicated/no-op controls.
        """
        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(8)
        scroll.setWidget(container)
        outer.addWidget(scroll)

        from results.shared_plot_utils import ClassifierViewGroup
        from results import classifier_view as cv
        self._classifier_group = ClassifierViewGroup(
            self._config, self._input_data, cv.ARITY_MULTI_KEY)
        g = self._classifier_group.build()
        layout.addWidget(g)
        self._quantity_groups.append(g)

        if self._is_multi:
            g = QGroupBox("Multiple Sample Display")
            fl = QFormLayout(g)
            self.display_mode = QComboBox()
            self.display_mode.addItems([
                'Overlaid (Different Colors)', 'Side by Side Subplots',
                'Individual Subplots'
            ])
            self.display_mode.setCurrentText(
                CorrelationPlotDisplayDialog.normalize_display_mode(
                    self._config.get('display_mode', 'Overlaid (Different Colors)')
                )
            )
            fl.addRow("Display Mode:", self.display_mode)
            layout.addWidget(g)
            self._quantity_groups.append(g)

        g = QGroupBox("Analysis Mode")
        vl = QVBoxLayout(g)
        self.mode_combo = QComboBox()
        self.mode_combo.addItems(['Simple Element Correlation', 'Custom Mathematical Expressions'])
        self.mode_combo.setCurrentText(self._config.get('mode', 'Simple Element Correlation'))
        self.mode_combo.currentTextChanged.connect(self._on_mode_changed)
        vl.addWidget(self.mode_combo)
        layout.addWidget(g)
        self._quantity_groups.append(g)

        self.simple_group = QGroupBox("Element Selection")
        fl = QFormLayout(self.simple_group)
        self.x_elem = QComboBox(); self.x_elem.addItems(self._elements)
        self.x_elem.setCurrentText(self._config.get('x_element', self._elements[0] if self._elements else ''))
        fl.addRow("X-axis:", self.x_elem)
        self.y_elem = QComboBox(); self.y_elem.addItems(self._elements)
        y_def = self._config.get('y_element', self._elements[1] if len(self._elements) > 1 else '')
        if y_def in self._elements:
            self.y_elem.setCurrentText(y_def)
        fl.addRow("Y-axis:", self.y_elem)
        self.color_elem = QComboBox(); self.color_elem.addItems(["None"] + self._elements)
        self.color_elem.setCurrentText(self._config.get('color_element', 'None'))
        fl.addRow("Color by:", self.color_elem)
        layout.addWidget(self.simple_group)
        self._quantity_groups.append(self.simple_group)

        self.custom_group = QGroupBox("Custom Equations")
        cl = QFormLayout(self.custom_group)

        eq_hint = QLabel(
            "Write equations using element names as variables.\n"
            "Operators: + - * /   Parentheses allowed.\n"
            "Examples:   Fe/Ti     Ca + Mg     (Fe+Al)/Si\n"
            "Axis label is set from the equation text automatically.")
        eq_hint.setWordWrap(True)
        eq_hint.setStyleSheet(
            "color:#1D4ED8; font-size:10px; padding:5px 6px;"
            "background:#DBEAFE; border-radius:4px;")
        cl.addRow(eq_hint)

        self.x_eq = QLineEdit(self._config.get('x_equation', ''))
        self.x_eq.setPlaceholderText("e.g. Fe/Ti")
        self.x_eq.setToolTip(
            "Element names as variables. Examples:\n"
            "  Fe/Ti    Ca + Mg    (Fe+Al)/Si\n"
            "The X-axis label is auto-set from this text.")
        self.x_eq.textChanged.connect(self._on_eq_changed)
        cl.addRow("X equation:", self.x_eq)

        self.x_lbl = QLineEdit(self._config.get('x_label', 'X-axis'))
        self.x_lbl.setPlaceholderText("Auto-filled from equation")
        cl.addRow("X label:", self.x_lbl)

        self.y_eq = QLineEdit(self._config.get('y_equation', ''))
        self.y_eq.setPlaceholderText("e.g. Ca + Mg")
        self.y_eq.setToolTip(
            "Element names as variables. Examples:\n"
            "  Ca+Mg    Pb/Al    (Ce+La)/Nd\n"
            "The Y-axis label is auto-set from this text.")
        self.y_eq.textChanged.connect(self._on_eq_changed)
        cl.addRow("Y equation:", self.y_eq)

        self.y_lbl = QLineEdit(self._config.get('y_label', 'Y-axis'))
        self.y_lbl.setPlaceholderText("Auto-filled from equation")
        cl.addRow("Y label:", self.y_lbl)

        if self._elements:
            info = QLabel(f"Available elements: {', '.join(self._elements)}")
            info.setWordWrap(True)
            info.setStyleSheet("color:#3B82F6; font-size:10px; padding:4px; "
                               "background:#DBEAFE; border-radius:4px;")
            cl.addRow(info)
        layout.addWidget(self.custom_group)
        self._quantity_groups.append(self.custom_group)

        g = QGroupBox("Data Type")
        fl = QFormLayout(g)
        self.data_type = UnitComboBox(); self.data_type.addItems(DATA_TYPE_OPTIONS)
        self.data_type.setCurrentText(self._config.get('data_type_display', 'Counts'))
        fl.addRow("Data Type:", self.data_type)
        layout.addWidget(g)
        self._quantity_groups.append(g)

        g = QGroupBox("Plot Options")
        fl = QFormLayout(g)
        self.filter_sat = QCheckBox(); self.filter_sat.setChecked(self._config.get('filter_saturated', True))
        fl.addRow("Filter saturated:", self.filter_sat)
        self.sat_thresh = QSpinBox(); self.sat_thresh.setRange(1, 1_000_000)
        self.sat_thresh.setValue(self._config.get('saturation_threshold', 10000))
        fl.addRow("Saturation threshold:", self.sat_thresh)
        self.filter_outliers_cb = QCheckBox()
        self.filter_outliers_cb.setChecked(self._config.get('filter_outliers', False))
        fl.addRow("Filter outliers:", self.filter_outliers_cb)
        self.outlier_pct = QDoubleSpinBox(); self.outlier_pct.setRange(90.0, 99.9)
        self.outlier_pct.setDecimals(1)
        self.outlier_pct.setValue(self._config.get('outlier_percentile', 99.0))
        fl.addRow("Keep below percentile:", self.outlier_pct)
        self.log_x = QCheckBox(); self.log_x.setChecked(self._config.get('log_x', False))
        fl.addRow("Log X:", self.log_x)
        self.log_y = QCheckBox(); self.log_y.setChecked(self._config.get('log_y', False))
        fl.addRow("Log Y:", self.log_y)
        layout.addWidget(g)
        self._quantity_groups.append(g)

        if self._is_multi and self._plot_data:
            g = QGroupBox("Sample Analysis")
            gl = QVBoxLayout(g)
            corr_btn = QPushButton("Show sample correlations…")
            corr_btn.setToolTip(
                "Open a table of per-sample r values and a cross-sample CDF correlation matrix.")
            corr_btn.clicked.connect(self._open_sample_correlations)
            gl.addWidget(corr_btn)
            layout.addWidget(g)
            self._quantity_groups.append(g)

        g = QGroupBox("Trend lines")
        fl = QFormLayout(g)
        self.trend_lines_combo = QComboBox()
        for key, label in TREND_LINE_CHOICES.items():
            self.trend_lines_combo.addItem(label, key)
        current = str(self._config.get('trend_lines', '1'))
        self.trend_lines_combo.setCurrentIndex(max(0, list(TREND_LINE_CHOICES).index(current)
                                                   if current in TREND_LINE_CHOICES else 0))
        self.trend_lines_combo.setToolTip(
            "Fit one straight line, or let the plot find two or three separate trends (for "
            "example two Fe/Mn ratios from two particle types). A line is only added when the "
            "data clearly support it.")
        fl.addRow("Lines:", self.trend_lines_combo)
        self.trend_color_points_cb = QCheckBox()
        self.trend_color_points_cb.setChecked(self._config.get('trend_color_points', False))
        fl.addRow("Colour points by their line:", self.trend_color_points_cb)
        layout.addWidget(g)
        self._format_groups.append(g)

        g = QGroupBox("SD Envelope (around trend line)")
        fl = QFormLayout(g)
        self.show_sd_band = QCheckBox()
        self.show_sd_band.setChecked(self._config.get('show_sd_band', False))
        fl.addRow("Show SD band:", self.show_sd_band)
        sd_row = QHBoxLayout()
        self._sd_color = self._config.get('sd_band_color', '#3B82F6')
        self._sd_color_btn = QPushButton(); self._sd_color_btn.setFixedSize(26, 22)
        self._sd_color_btn.setStyleSheet(f"background:{self._sd_color};")
        self._sd_color_btn.clicked.connect(self._pick_sd_color)
        self._sd_alpha = QDoubleSpinBox(); self._sd_alpha.setRange(0.01, 1.0)
        self._sd_alpha.setDecimals(2); self._sd_alpha.setValue(self._config.get('sd_band_alpha', 0.18))
        sd_row.addWidget(self._sd_color_btn); sd_row.addWidget(QLabel("alpha:"))
        sd_row.addWidget(self._sd_alpha); sd_row.addStretch()
        fl.addRow("Color / alpha:", sd_row)
        layout.addWidget(g)
        self._format_groups.append(g)

        g = QGroupBox("Reference Diagonal Line")
        fl = QFormLayout(g)
        self.show_ref_cb = QCheckBox()
        self.show_ref_cb.setChecked(self._config.get('show_ref_line', False))
        fl.addRow("Show reference line:", self.show_ref_cb)
        self.ref_slope = QDoubleSpinBox(); self.ref_slope.setRange(-1e6, 1e6)
        self.ref_slope.setDecimals(4); self.ref_slope.setValue(self._config.get('ref_line_slope', 1.0))
        fl.addRow("Slope:", self.ref_slope)
        self.ref_intercept = QDoubleSpinBox(); self.ref_intercept.setRange(-1e9, 1e9)
        self.ref_intercept.setDecimals(4); self.ref_intercept.setValue(self._config.get('ref_line_intercept', 0.0))
        fl.addRow("Intercept:", self.ref_intercept)
        self.ref_label_edit = QLineEdit(self._config.get('ref_line_label', ''))
        self.ref_label_edit.setPlaceholderText("Auto  (e.g.  y = x)")
        fl.addRow("Label:", self.ref_label_edit)
        ref_style_row = QHBoxLayout()
        self._ref_color = self._config.get('ref_line_color', '#A32D2D')
        self._ref_color_btn = QPushButton(); self._ref_color_btn.setFixedSize(26, 22)
        self._ref_color_btn.setStyleSheet(f"background:{self._ref_color};")
        self._ref_color_btn.clicked.connect(self._pick_ref_color)
        self._ref_style = QComboBox(); self._ref_style.addItems(['solid', 'dash', 'dot'])
        self._ref_style.setCurrentText(self._config.get('ref_line_style', 'dash'))
        self._ref_style.setFixedWidth(70)
        self._ref_width = QSpinBox(); self._ref_width.setRange(1, 5)
        self._ref_width.setValue(self._config.get('ref_line_width', 2)); self._ref_width.setFixedWidth(44)
        ref_style_row.addWidget(self._ref_color_btn); ref_style_row.addWidget(self._ref_style)
        ref_style_row.addWidget(QLabel("w:")); ref_style_row.addWidget(self._ref_width)
        ref_style_row.addStretch()
        fl.addRow("Style:", ref_style_row)
        layout.addWidget(g)
        self._format_groups.append(g)

        g = QGroupBox("Marker")
        fl = QFormLayout(g)
        self.m_size = QSpinBox(); self.m_size.setRange(1, 20)
        self.m_size.setValue(self._config.get('marker_size', 6))
        fl.addRow("Size:", self.m_size)
        self.m_alpha = QDoubleSpinBox(); self.m_alpha.setRange(0.1, 1.0)
        self.m_alpha.setSingleStep(0.1); self.m_alpha.setDecimals(1)
        self.m_alpha.setValue(self._config.get('marker_alpha', 0.7))
        fl.addRow("Alpha:", self.m_alpha)
        self.show_box_cb = QCheckBox(); self.show_box_cb.setChecked(self._config.get('show_box', True))
        fl.addRow("Figure box (frame):", self.show_box_cb)
        self.show_box_cb_ticks = QCheckBox()
        self.show_box_cb_ticks.setChecked(self._config.get('ticks_inside', False))
        self.show_box_cb_ticks.setToolTip("Draw the axis ticks inside the plot instead of outside")
        fl.addRow("Ticks Inside:", self.show_box_cb_ticks)
        layout.addWidget(g)
        self._format_groups.append(g)

        if self._is_multi:
            g = QGroupBox("Sample Point Colors")
            sl = QVBoxLayout(g)
            if self._sample_point_colors_available():
                self._sample_color_buttons = {}
                show_r_cfg = self._config.get('show_r_per_sample', {})
                for index, sn in enumerate(self._sample_names):
                    row = QHBoxLayout()
                    label = QLabel(self._sample_display_label(sn)[:28])
                    label.setToolTip(f"Raw key: {sn}")
                    row.addWidget(label)
                    btn = QPushButton()
                    btn.setFixedSize(26, 22)
                    color = get_sample_color(sn, index, self._config)
                    self._style_color_button(btn, color)
                    btn.clicked.connect(
                        lambda _, sample_name=sn, swatch=btn: self._pick_sample_color(sample_name, swatch))
                    row.addWidget(btn)
                    rst = QPushButton("Reset")
                    rst.setFixedHeight(22)
                    rst.clicked.connect(
                        lambda _, sample_name=sn, sample_index=index, swatch=btn:
                            self._reset_sample_color(sample_name, sample_index, swatch))
                    row.addWidget(rst)
                    show_r_cb = QCheckBox("Show r")
                    show_r_cb.setChecked(show_r_cfg.get(sn, True))
                    show_r_cb.setToolTip("Show Pearson r label on the plot for this sample")
                    row.addWidget(show_r_cb)
                    self._show_r_checkboxes[sn] = show_r_cb
                    row.addStretch()
                    w = QWidget(); w.setLayout(row)
                    sl.addWidget(w)
                    self._sample_color_buttons[sn] = btn
            else:
                note = QLabel(self._sample_point_color_unavailable_text())
                note.setWordWrap(True)
                note.setStyleSheet("color:#6B7280;")
                sl.addWidget(note)
            layout.addWidget(g)
            self._format_groups.append(g)
        else:
            g = QGroupBox("Point Color")
            fl = QFormLayout(g)
            if self._sample_point_colors_available():
                row = QHBoxLayout()
                self._single_sample_color_btn = QPushButton()
                self._single_sample_color_btn.setFixedSize(26, 22)
                self._style_color_button(self._single_sample_color_btn, self._single_sample_color)
                self._single_sample_color_btn.clicked.connect(self._pick_single_sample_color)
                row.addWidget(self._single_sample_color_btn)
                row.addStretch()
                fl.addRow("Scatter points:", row)
            else:
                note = QLabel(self._sample_point_color_unavailable_text())
                note.setWordWrap(True)
                note.setStyleSheet("color:#6B7280;")
                fl.addRow(note)
            layout.addWidget(g)
            self._format_groups.append(g)

        self._font_group = FontSettingsGroup(self._config)
        layout.addWidget(self._font_group.build())
        self._format_groups.append(g)


        if self._is_multi:
            g = QGroupBox("Sample Names")
            sl = QVBoxLayout(g)
            self._sample_name_edits = {}
            nm = self._config.get('sample_name_mappings', {})
            for sn in self._sample_names:
                row = QHBoxLayout()
                row.addWidget(QLabel(sn[:20]))
                ne = QLineEdit(nm.get(sn, sn))
                ne.setFixedWidth(200)
                row.addWidget(ne)
                self._sample_name_edits[sn] = ne
                rst = QPushButton("\u21ba")
                rst.setFixedSize(22, 22)
                rst.clicked.connect(
                    lambda _, o=sn: self._sample_name_edits[o].setText(o))
                row.addWidget(rst)
                row.addStretch()
                w = QWidget(); w.setLayout(row)
                sl.addWidget(w)
            layout.addWidget(g)
            self._format_groups.append(g)

        g = QGroupBox("Axis Ranges")
        fl = QFormLayout(g)

        def _range_row(min_key, max_key, auto_key, min_def, max_def):
            rw = QWidget(); rh = QHBoxLayout(rw); rh.setContentsMargins(0,0,0,0)
            auto_cb = QCheckBox("Auto"); auto_cb.setChecked(self._config.get(auto_key, True))
            mn = QDoubleSpinBox(); mn.setRange(-1e9, 1e9); mn.setDecimals(4)
            mn.setValue(self._config.get(min_key, min_def))
            mx = QDoubleSpinBox(); mx.setRange(-1e9, 1e9); mx.setDecimals(4)
            mx.setValue(self._config.get(max_key, max_def))
            mn.setEnabled(not auto_cb.isChecked())
            mx.setEnabled(not auto_cb.isChecked())
            auto_cb.stateChanged.connect(lambda s, a=mn, b=mx: (
                a.setEnabled(not auto_cb.isChecked()),
                b.setEnabled(not auto_cb.isChecked())))
            rh.addWidget(auto_cb); rh.addWidget(mn)
            rh.addWidget(QLabel("to")); rh.addWidget(mx)
            rh.addStretch()
            return rw, auto_cb, mn, mx

        xr, self._x_auto, self._x_min, self._x_max = _range_row(
            'x_min', 'x_max', 'auto_x', 0.0, 1000.0)
        fl.addRow("X Range:", xr)
        yr, self._y_auto, self._y_min, self._y_max = _range_row(
            'y_min', 'y_max', 'auto_y', 0.0, 1000.0)
        fl.addRow("Y Range:", yr)
        layout.addWidget(g)
        self._quantity_groups.append(g)

        layout.addStretch()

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
        outer.addLayout(_btn_row)

        self._apply_scope_visibility()
        self._on_mode_changed()

    def _apply_scope_visibility(self):
        """Show only relevant setting groups for the current route scope.

        Format routes show visual controls; quantities routes show scientific
        controls. This avoids duplicated/no-op controls while preserving one
        dialog implementation.
        """
        show_format = self._scope in {"format", "all"}
        show_quantities = self._scope in {"quantities", "all"}
        for grp in self._format_groups:
            if grp is not None:
                grp.setVisible(show_format)
        for grp in self._quantity_groups:
            if grp is not None:
                grp.setVisible(show_quantities)

    def _on_mode_changed(self):
        """Toggle simple/custom selector groups for quantity-editing routes."""
        if self._scope == "format":
            return
        simple = self.mode_combo.currentText() == 'Simple Element Correlation'
        self.simple_group.setVisible(simple)
        self.custom_group.setVisible(not simple)

    def _on_eq_changed(self):
        """Auto-populate axis labels from equation text when label is blank or was auto."""
        x_eq = self.x_eq.text().strip()
        y_eq = self.y_eq.text().strip()
        if x_eq:
            self.x_lbl.setPlaceholderText(x_eq)
        if y_eq:
            self.y_lbl.setPlaceholderText(y_eq)

    def _move_up(self):
        if not hasattr(self, '_order_list') or self._order_list is None:
            return
        row = self._order_list.currentRow()
        if row > 0:
            item = self._order_list.takeItem(row)
            self._order_list.insertItem(row - 1, item)
            self._order_list.setCurrentRow(row - 1)

    def _move_down(self):
        if not hasattr(self, '_order_list') or self._order_list is None:
            return
        row = self._order_list.currentRow()
        if row < self._order_list.count() - 1:
            item = self._order_list.takeItem(row)
            self._order_list.insertItem(row + 1, item)
            self._order_list.setCurrentRow(row + 1)

    def _pick_sd_color(self):
        from PySide6.QtWidgets import QColorDialog
        from PySide6.QtGui import QColor
        c = QColorDialog.getColor(QColor(self._sd_color), self)
        if c.isValid():
            self._sd_color = c.name()
            self._sd_color_btn.setStyleSheet(f"background:{self._sd_color};")

    def _pick_ref_color(self):
        from PySide6.QtWidgets import QColorDialog
        from PySide6.QtGui import QColor
        c = QColorDialog.getColor(QColor(self._ref_color), self)
        if c.isValid():
            self._ref_color = c.name()
            self._ref_color_btn.setStyleSheet(f"background:{self._ref_color};")

    def _pick_font_color(self):
        """Pick the font/text color used for axis labels and overlay text."""
        c = QColorDialog.getColor(QColor(self._font_color), self)
        if c.isValid():
            self._font_color = c.name()
            self.font_color_btn.setStyleSheet(f"background:{self._font_color};")

    def _open_sample_correlations(self):
        """Open the SampleCorrelationsDialog as a non-modal child window."""
        dlg = SampleCorrelationsDialog(self._config, self._plot_data, parent=self)
        dlg.exec()
        release_window(dlg)

    def collect(self) -> dict:
        """Return scope-safe config updates for format/quantities routes.

        The active scope controls which keys are collected so the dialog never
        reads missing/deleted widgets from sections not created for that route.
        """
        cfg = dict(self._config)
        if self._scope in {"quantities", "all"}:
            if self._classifier_group is not None:
                cfg.update(self._classifier_group.collect())
            cfg['mode'] = self.mode_combo.currentText()
            cfg['x_element'] = self.x_elem.currentText()
            cfg['y_element'] = self.y_elem.currentText()
            cfg['color_element'] = self.color_elem.currentText()
            cfg['x_equation'] = self.x_eq.text()
            cfg['y_equation'] = self.y_eq.text()
            x_lbl = self.x_lbl.text().strip()
            y_lbl = self.y_lbl.text().strip()
            cfg['x_label'] = x_lbl or self.x_eq.text().strip() or 'X-axis'
            cfg['y_label'] = y_lbl or self.y_eq.text().strip() or 'Y-axis'
            cfg['auto_x'] = self._x_auto.isChecked()
            cfg['x_min'] = self._x_min.value()
            cfg['x_max'] = self._x_max.value()
            cfg['auto_y'] = self._y_auto.isChecked()
            cfg['y_min'] = self._y_min.value()
            cfg['y_max'] = self._y_max.value()
            cfg['data_type_display'] = self.data_type.currentText()
            cfg['filter_saturated'] = self.filter_sat.isChecked()
            cfg['saturation_threshold'] = self.sat_thresh.value()
            cfg['filter_outliers'] = self.filter_outliers_cb.isChecked()
            cfg['outlier_percentile'] = self.outlier_pct.value()
            cfg['log_x'] = self.log_x.isChecked()
            cfg['log_y'] = self.log_y.isChecked()
            if self._is_multi and self.display_mode is not None:
                cfg['display_mode'] = CorrelationPlotDisplayDialog.normalize_display_mode(
                    self.display_mode.currentText()
                )

        if self._scope in {"format", "all"}:
            cfg['show_box'] = self.show_box_cb.isChecked()
            cfg['ticks_inside'] = self.show_box_cb_ticks.isChecked()
            cfg['trend_lines'] = self.trend_lines_combo.currentData()
            cfg['trend_color_points'] = self.trend_color_points_cb.isChecked()
            cfg['show_sd_band'] = self.show_sd_band.isChecked()
            cfg['sd_band_color'] = self._sd_color
            cfg['sd_band_alpha'] = self._sd_alpha.value()
            cfg['show_ref_line'] = self.show_ref_cb.isChecked()
            cfg['ref_line_slope'] = self.ref_slope.value()
            cfg['ref_line_intercept'] = self.ref_intercept.value()
            cfg['ref_line_label'] = self.ref_label_edit.text().strip()
            cfg['ref_line_color'] = self._ref_color
            cfg['ref_line_style'] = self._ref_style.currentText()
            cfg['ref_line_width'] = self._ref_width.value()
            cfg['marker_size'] = self.m_size.value()
            cfg['marker_alpha'] = self.m_alpha.value()
            if self._is_multi and self._sample_color_buttons is not None:
                cfg['sample_colors'] = dict(self._sample_colors)
            if self._is_multi and self._show_r_checkboxes:
                cfg['show_r_per_sample'] = {
                    sn: cb.isChecked() for sn, cb in self._show_r_checkboxes.items()
                }
            if (not self._is_multi and self._single_sample_color_btn is not None
                    and self._sample_point_colors_available()):
                cfg['single_sample_color'] = self._single_sample_color
            cfg.update(self._font_group.collect())
            if self._is_multi and self._sample_name_edits is not None:
                nm = {}
                for sn, ne in self._sample_name_edits.items():
                    if ne.text() != sn:
                        nm[sn] = ne.text()
                cfg['sample_name_mappings'] = nm
        return cfg


class AutoCorrelationDialog(QDialog):
    """Table of top correlations — double-click to jump to that pair."""

    pair_selected = Signal(str, str)

    def __init__(self, top_pairs: list, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Automated Correlation Detection")
        self.setMinimumSize(520, 400)
        self._pairs = top_pairs
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        lbl = QLabel("Top element-pair correlations (by |r|). Double-click to plot.")
        lbl.setWordWrap(True)
        layout.addWidget(lbl)

        self.table = QTableWidget(len(self._pairs), 4)
        self.table.setHorizontalHeaderLabels(["X Element", "Y Element", "r", "N points"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)

        for i, p in enumerate(self._pairs):
            self.table.setItem(i, 0, QTableWidgetItem(p['x']))
            self.table.setItem(i, 1, QTableWidgetItem(p['y']))
            ri = QTableWidgetItem(f"{p['r']:.4f}")
            ri.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(i, 2, ri)
            ni = QTableWidgetItem(str(p['n']))
            ni.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(i, 3, ni)

            abs_r = abs(p['r'])
            if abs_r > 0.7:
                color = QColor(209, 250, 229) if p['r'] > 0 else QColor(254, 226, 226)
            elif abs_r > 0.4:
                color = QColor(236, 253, 245) if p['r'] > 0 else QColor(254, 242, 242)
            else:
                color = QColor(255, 255, 255)
            for c in range(4):
                self.table.item(i, c).setBackground(color)

        self.table.doubleClicked.connect(self._on_double_click)
        layout.addWidget(self.table)

        btn = QDialogButtonBox(QDialogButtonBox.Close)
        btn.rejected.connect(self.reject)
        layout.addWidget(btn)

    def _on_double_click(self, index):
        row = index.row()
        if 0 <= row < len(self._pairs):
            p = self._pairs[row]
            self.pair_selected.emit(p['x'], p['y'])
            self.accept()


class SampleCorrelationsDialog(QDialog):
    """Two-tab popup showing per-sample r and a cross-sample CDF correlation matrix.

    Tab 1 — Per-sample r: Pearson r(x_element, y_element) computed within
    each sample's own particle population.

    Tab 2 — Cross-sample matrix: Pearson r between the empirical CDFs of a
    chosen element across sample pairs. Uses np.quantile on a shared grid so
    unequal sample sizes are handled naturally. Diagonal = 1.
    """

    _N_QUANTILES = 200  # grid resolution for ECDF comparison

    def __init__(self, cfg: dict, plot_data: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Sample Correlations")
        self.setMinimumSize(540, 460)
        self._cfg = cfg
        self._plot_data = plot_data or {}
        self._build()

    # ── helpers ──────────────────────────────────────────────────────────

    def _valid_samples(self):
        return [(sn, sd['element_data'])
                for sn, sd in self._plot_data.items()
                if sd and 'element_data' in sd]

    def _get_xy(self, df):
        """Return (x, y) arrays for current x/y elements, zero-filtered."""
        xe = self._cfg.get('x_element', '')
        ye = self._cfg.get('y_element', '')
        if not (xe and ye and xe in df.columns and ye in df.columns):
            return None, None
        x = df[xe].values.astype(float)
        y = df[ye].values.astype(float)
        if self._cfg.get('filter_zeros', True):
            mask = (x > 0) & (y > 0)
            x, y = x[mask], y[mask]
        return x, y

    def _ecdf_corr(self, vals_a, vals_b):
        """Pearson r between empirical CDFs evaluated on a shared quantile grid."""
        q = np.linspace(0, 1, self._N_QUANTILES)
        cdf_a = np.quantile(vals_a, q)
        cdf_b = np.quantile(vals_b, q)
        return float(np.corrcoef(cdf_a, cdf_b)[0, 1])

    @staticmethod
    def _r_color(r):
        if np.isnan(r):
            return QColor(245, 245, 245)
        abs_r = abs(r)
        if abs_r > 0.7:
            return QColor(209, 250, 229) if r > 0 else QColor(254, 226, 226)
        if abs_r > 0.4:
            return QColor(236, 253, 245) if r > 0 else QColor(254, 242, 242)
        return QColor(255, 255, 255)

    # ── UI ───────────────────────────────────────────────────────────────

    def _build(self):
        layout = QVBoxLayout(self)
        tabs = QTabWidget()

        # Tab 1: per-sample r
        t1 = QWidget()
        self._build_per_sample_tab(t1)
        tabs.addTab(t1, "Per-sample r")

        # Tab 2: cross-sample matrix (needs ≥ 2 samples)
        samples = self._valid_samples()
        if len(samples) >= 2:
            t2 = QWidget()
            self._build_matrix_tab(t2)
            tabs.addTab(t2, "Cross-sample matrix")

        layout.addWidget(tabs)
        btn = QDialogButtonBox(QDialogButtonBox.Close)
        btn.rejected.connect(self.reject)
        layout.addWidget(btn)

    def _build_per_sample_tab(self, widget):
        layout = QVBoxLayout(widget)
        xe = self._cfg.get('x_element', '?')
        ye = self._cfg.get('y_element', '?')
        lbl = QLabel(
            f"Pearson r({xe}, {ye}) computed within each sample's particle population "
            f"after the current zero and saturation filters.")
        lbl.setWordWrap(True)
        lbl.setStyleSheet("color:#6B7280; font-size:11px; padding:4px;")
        layout.addWidget(lbl)

        samples = self._valid_samples()
        table = QTableWidget(len(samples), 3)
        table.setHorizontalHeaderLabels(["Sample", "N", f"r  ({xe} vs {ye})"])
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectRows)
        table.setAlternatingRowColors(True)

        for i, (sn, df) in enumerate(samples):
            x, y = self._get_xy(df)
            if x is None or len(x) < 2:
                r, n = float('nan'), 0
            else:
                r = float(np.corrcoef(x, y)[0, 1])
                n = len(x)

            dname = get_display_name(sn, self._cfg)
            col = self._r_color(r)
            items = [
                QTableWidgetItem(dname),
                QTableWidgetItem(str(n)),
                QTableWidgetItem("—" if np.isnan(r) else f"{r:.4f}"),
            ]
            items[1].setTextAlignment(Qt.AlignCenter)
            items[2].setTextAlignment(Qt.AlignCenter)
            for c_idx, it in enumerate(items):
                it.setBackground(col)
                table.setItem(i, c_idx, it)

        layout.addWidget(table)

    def _build_matrix_tab(self, widget):
        layout = QVBoxLayout(widget)

        xe = self._cfg.get('x_element', '')
        ye = self._cfg.get('y_element', '')
        elements = [e for e in [xe, ye] if e]

        # Element chooser row
        row = QHBoxLayout()
        row.addWidget(QLabel("Element:"))
        self._elem_combo = QComboBox()
        self._elem_combo.addItems(elements)
        row.addWidget(self._elem_combo)
        row.addStretch()
        layout.addLayout(row)

        lbl = QLabel(
            "Pearson r between empirical CDFs of the chosen element across sample pairs. "
            "Diagonal = 1 (self-comparison). Higher r = more similar distributions.")
        lbl.setWordWrap(True)
        lbl.setStyleSheet("color:#6B7280; font-size:11px; padding:4px;")
        layout.addWidget(lbl)

        # Container rebuilt each time the element changes
        self._matrix_container = QVBoxLayout()
        layout.addLayout(self._matrix_container)

        self._elem_combo.currentTextChanged.connect(self._rebuild_matrix)
        if elements:
            self._rebuild_matrix(elements[0])

    def _rebuild_matrix(self, elem):
        # Clear old table widget
        while self._matrix_container.count():
            item = self._matrix_container.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not elem:
            return

        # Collect per-sample value arrays
        sample_vals = {}
        for sn, df in self._valid_samples():
            if elem not in df.columns:
                continue
            vals = df[elem].values.astype(float)
            if self._cfg.get('filter_zeros', True):
                vals = vals[vals > 0]
            if len(vals) >= 5:
                sample_vals[sn] = vals

        sns = list(sample_vals.keys())
        n = len(sns)
        if n == 0:
            self._matrix_container.addWidget(
                QLabel("No valid data for this element."))
            return

        dnames = [get_display_name(sn, self._cfg) for sn in sns]
        table = QTableWidget(n, n)
        table.setHorizontalHeaderLabels(dnames)
        table.setVerticalHeaderLabels(dnames)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)

        for i in range(n):
            for j in range(n):
                if i == j:
                    r = 1.0
                    col = QColor(220, 220, 220)
                else:
                    try:
                        r = self._ecdf_corr(sample_vals[sns[i]], sample_vals[sns[j]])
                        col = self._r_color(r)
                    except Exception:
                        r = float('nan')
                        col = QColor(245, 245, 245)
                it = QTableWidgetItem(f"{r:.3f}")
                it.setTextAlignment(Qt.AlignCenter)
                it.setBackground(col)
                table.setItem(i, j, it)

        self._matrix_container.addWidget(table)


class CorrelationPlotDisplayDialog(QDialog):
    """
    Full-figure correlation dialog.

    The dialog follows the four-button Results contract for settings, reset, and
    export. Right-click stays minimal with quick visual toggles, isotope-label
    rendering modes, and the correlation-specific auto-detect action.
    """

    DISPLAY_MODE_OVERLAID = 'Overlaid (Different Colors)'
    DISPLAY_MODE_SIDE = 'Side by Side Subplots'
    DISPLAY_MODE_SUBPLOTS = 'Individual Subplots'
    DISPLAY_MODE_LEGACY_COMBINED = 'Combined with Legend'

    @staticmethod
    def normalize_display_mode(mode: str) -> str:
        """Normalize legacy Correlation display modes to active UI modes.

        The old ``Combined with Legend`` mode is treated as overlaid because both
        routes share the same combined draw path in current Correlation behavior.
        """
        if mode == CorrelationPlotDisplayDialog.DISPLAY_MODE_LEGACY_COMBINED:
            return CorrelationPlotDisplayDialog.DISPLAY_MODE_OVERLAID
        if mode in {
            CorrelationPlotDisplayDialog.DISPLAY_MODE_OVERLAID,
            CorrelationPlotDisplayDialog.DISPLAY_MODE_SIDE,
            CorrelationPlotDisplayDialog.DISPLAY_MODE_SUBPLOTS,
        }:
            return mode
        return CorrelationPlotDisplayDialog.DISPLAY_MODE_OVERLAID

    def __init__(self, correlation_node, parent_window=None):
        super().__init__(parent_window)
        self.node = correlation_node
        self.parent_window = parent_window
        self.setWindowTitle("Element Correlation Analysis")
        self.setMinimumSize(1000, 700)

        pg.setConfigOptions(antialias=True, useOpenGL=False)
        pg.setConfigOption('background', 'w')
        pg.setConfigOption('foreground', 'k')

        self.active_color_bars: list[CustomColorBar] = []
        self._subplot_context_by_plotitem = {}
        self._current_display_mode = self.DISPLAY_MODE_OVERLAID
        self._setup_ui()
        self._refresh()
        self.node.configuration_changed.connect(self._refresh)

    # ── helpers ─────────────────────────────

    def _is_multi(self) -> bool:
        return bool(self.node.input_data and
                    self.node.input_data.get('type') == 'multiple_sample_data')

    def _sample_names(self) -> list:
        if self._is_multi():
            return self.node.input_data.get('sample_names', [])
        return []

    def _ordered_plot_data_items(self, plot_data):
        """Return plot_data items in configured sample order when available.

        This preserves backward compatibility with existing ``sample_order``
        config while avoiding a no-op sample-order editor in Phase 1 UI.
        """
        if not isinstance(plot_data, dict):
            return []
        keys = list(plot_data.keys())
        order = self.node.config.get('sample_order', [])
        if not order:
            return list(plot_data.items())
        ordered_keys = [k for k in order if k in plot_data]
        ordered_keys += [k for k in keys if k not in ordered_keys]
        return [(k, plot_data[k]) for k in ordered_keys]

    def _available_elements(self) -> list:
        try:
            pd = self.node.extract_plot_data()
            if pd:
                if self._is_multi():
                    elems = set()
                    for sd in pd.values():
                        if isinstance(sd, dict) and 'element_data' in sd:
                            elems.update(sd['element_data'].columns)
                    return sort_isotopes_by_mass(elems)
                elif 'element_data' in pd:
                    return list(pd['element_data'].columns)
        except Exception:
            _itk_log.exception("Handled exception in _available_elements")
        sel = (self.node.input_data or {}).get('selected_isotopes', [])
        return sort_isotopes_by_mass(iso['label'] for iso in sel)

    # ── UI ──────────────────────────────────

    def _setup_ui(self):
        """Build the Correlation dialog with a full-width four-button action row.

        The bottom actions are kept in the standardized Results order and each
        button is given equal layout stretch so the row spans the dialog width
        consistently with other migrated result plots.
        """
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        self._plot_container = QWidget()
        self._plot_container_layout = QVBoxLayout(self._plot_container)
        self._plot_container_layout.setContentsMargins(0, 0, 0, 0)
        self._plot_container_layout.setSpacing(0)

        self.plot_widget = CorrelationGraphicsLayoutWidget()
        self.plot_widget.setBackground('w')
        self.plot_widget.setContextMenuPolicy(Qt.CustomContextMenu)
        self.plot_widget.customContextMenuRequested.connect(self._show_context_menu)
        self.plot_widget._itk_on_double_click = self._open_plot_format_settings
        self._select_hint = QWidget()
        self._select_hint.setObjectName("selectBar")
        self._select_hint.setStyleSheet(
            "#selectBar { background: #FDF2F8; border: 1px solid #F9A8D4; border-radius: 4px; }"
            " QLabel { color: #9D174D; font-weight: 600; }")
        hint_row = QHBoxLayout(self._select_hint)
        hint_row.setContentsMargins(8, 3, 4, 3)
        hint_row.addWidget(QLabel(
            "Draw a loop around the points to fit a line to them. "
            "Draw another loop for another line."), 1)
        done = QPushButton("Done")
        done.clicked.connect(self.stop_point_selection)
        hint_row.addWidget(done)
        self._select_hint.setVisible(False)
        self._plot_container_layout.addWidget(self._select_hint)
        self._plot_container_layout.addWidget(self.plot_widget)
        self._selecting = False
        self._lasso = None
        self._points_by_plot = {}
        self._plot_keys = {}
        self.plot_widget.viewport().installEventFilter(self)
        self.plot_widget.installEventFilter(self)
        self._primary_plot_item = None
        layout.addWidget(self._plot_container, stretch=1)

        bottom = QHBoxLayout()
        bottom.setContentsMargins(6, 0, 6, 0)
        bottom.setSpacing(8)
        self.format_btn = QPushButton("Plot format settings")
        self.format_btn.clicked.connect(self._open_plot_format_settings)
        bottom.addWidget(self.format_btn, 1)
        self.quantities_btn = QPushButton("Configure plot quantities")
        self.quantities_btn.clicked.connect(self._open_configure_plot_quantities)
        bottom.addWidget(self.quantities_btn, 1)
        self.reset_btn = QPushButton("Reset layout")
        self.reset_btn.clicked.connect(self._reset_layout)
        bottom.addWidget(self.reset_btn, 1)
        self.export_btn = QPushButton("Export figure")
        self.export_btn.clicked.connect(self._export_figure)
        bottom.addWidget(self.export_btn, 1)
        layout.addLayout(bottom)

    # ── Context menu ────────────────────────

    def _show_context_menu(self, pos):
        """Show Correlation right-click actions with mode-aware subplot export.

        ``Export this subplot...`` is intentionally enabled only in
        ``Individual Subplots`` mode. Other modes keep a disabled action with
        an explanatory tooltip.
        """
        cfg = self.node.config
        menu = QMenu(self)

        tm = menu.addMenu("Quick Toggles")
        for key, label, default in [
            ('show_trendline',  'Trend Line',         True),
            ('show_correlation','Correlation r',      True),
            ('show_sd_band',    'SD Envelope',        False),
            ('show_ref_line',   'Reference Line',     False),
            ('show_box',        'Figure Box (frame)', True),
            ('ticks_inside',        'Ticks Inside', False),
        ]:
            a = tm.addAction(label); a.setCheckable(True)
            a.setChecked(cfg.get(key, default))
            a.triggered.connect(lambda checked, k=key: self._toggle(k, checked))

        tl_menu = menu.addMenu("Trend Lines")
        current = str(cfg.get('trend_lines', '1'))
        for key, label in TREND_LINE_CHOICES.items():
            a = tl_menu.addAction(label); a.setCheckable(True)
            a.setChecked(key == current)
            a.triggered.connect(lambda _, k=key: self._set_elem('trend_lines', k))
        tl_menu.addSeparator()
        a = tl_menu.addAction("Colour points by their line"); a.setCheckable(True)
        a.setChecked(cfg.get('trend_color_points', False))
        a.triggered.connect(lambda checked: self._toggle('trend_color_points', checked))
        tl_menu.addSeparator()
        tl_menu.addAction("Select points for a trend line…").triggered.connect(
            self.start_point_selection)
        shown = _sel.active_selections(cfg)
        a = tl_menu.addAction("Remove the last selected-point line")
        a.setEnabled(bool(shown))
        a.triggered.connect(self.remove_last_selection)
        a = tl_menu.addAction(f"Remove all selected-point lines ({len(shown)})")
        a.setEnabled(bool(shown))
        a.triggered.connect(self.remove_all_selections)

        lm_menu = menu.addMenu("Isotope Label")
        cur_lm = cfg.get('label_mode', 'Symbol')
        for mode in LABEL_MODES:
            a = lm_menu.addAction(mode); a.setCheckable(True)
            a.setChecked(mode == cur_lm)
            a.triggered.connect(lambda _, m=mode: self._set_elem('label_mode', m))
        menu.addAction("Auto-Detect Correlations...").triggered.connect(
            self._auto_detect_correlations)

        clicked_plot = self._plot_item_at(pos)
        subplot_ctx = self._subplot_context_by_plotitem.get(clicked_plot)
        can_export_subplot = (
            self._current_display_mode == self.DISPLAY_MODE_SUBPLOTS
            and clicked_plot is not None
            and subplot_ctx is not None
        )
        if can_export_subplot:
            action = menu.addAction("Export this subplot...")
            action.triggered.connect(
                lambda: self._export_subplot(clicked_plot, subplot_ctx)
            )
        else:
            disabled = menu.addAction("Export this subplot... (unavailable here)")
            disabled.setEnabled(False)
            if self._current_display_mode == self.DISPLAY_MODE_SIDE:
                reason = (
                    "Individual subplot export is only available in "
                    "Individual Subplots mode."
                )
            else:
                reason = "Right-click an individual subplot panel to export only that panel."
            disabled.setToolTip(reason)
            disabled.setStatusTip(reason)

        menu.addSeparator()
        act_copy_fig = menu.addAction("Copy figure")
        act_copy_fig.triggered.connect(
            lambda: copy_figure_to_clipboard(self.plot_widget))
        menu.exec(QCursor.pos())

    def _add_toggle(self, menu, label, key):
        a = menu.addAction(label)
        a.setCheckable(True)
        a.setChecked(self.node.config.get(key, False))
        a.triggered.connect(lambda checked, k=key: self._toggle(k, checked))

    def _toggle(self, key, value):
        self.node.config[key] = value
        self._refresh()

    def _set_data_type(self, dt):
        self.node.config['data_type_display'] = dt
        self._refresh()

    def _set_elem(self, key, elem):
        self.node.config[key] = elem
        self._refresh()

    def _set_display_mode(self, mode):
        """Set display mode using alias-normalized values and refresh."""
        self.node.config['display_mode'] = self.normalize_display_mode(mode)
        self._refresh()

    def _open_plot_format_settings(self):
        """Open scoped visual formatting controls and refresh on apply."""
        _snap = dict(self.node.config)
        dlg = CorrelationSettingsDialog(
            self.node.config, self._available_elements(),
            self._is_multi(), self._sample_names(), scope="format", parent=self,
            input_data=self.node.input_data)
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
        """Open scoped quantity controls and refresh on apply."""
        _snap = dict(self.node.config)
        try:
            _plot_data = self.node.extract_plot_data() if self._is_multi() else None
        except Exception:
            _plot_data = None
        dlg = CorrelationSettingsDialog(
            self.node.config, self._available_elements(),
            self._is_multi(), self._sample_names(), scope="quantities", parent=self,
            plot_data=_plot_data, input_data=self.node.input_data)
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

    def _reset_layout(self):
        """Reset current view layout by re-enabling axis autorange and redrawing."""
        self.node.config['auto_x'] = True
        self.node.config['auto_y'] = True
        self._refresh()

    def _export_figure(self):
        """Export the full Correlation figure with the shared export workflow."""
        download_pyqtgraph_figure(self.plot_widget, self, "correlation_plot.png")

    def start_point_selection(self):
        """Let the user draw loops around points, each giving its own trend line.

        Panning and zooming are paused while selecting. Each loop is stored in
        the plot settings as soon as it is closed, and the mode stays on so
        several groups can be selected one after the other.
        """
        self._selecting = True
        self._select_hint.setVisible(True)
        self.plot_widget.viewport().setCursor(Qt.CrossCursor)
        self.plot_widget.setFocus()
        _log_user_action("Correlation: started selecting points for a trend line")

    def stop_point_selection(self):
        """Leave selection mode, dropping a loop that is still being drawn."""
        if self._lasso is not None:
            try:
                self._lasso['pi'].removeItem(self._lasso['curve'])
            except Exception:
                _itk_log.debug("Loop outline already gone")
        self._lasso = None
        self._selecting = False
        self._select_hint.setVisible(False)
        self.plot_widget.viewport().unsetCursor()

    def remove_last_selection(self):
        """Remove the newest selected-point line shown on these axes."""
        cfg = self.node.config
        shown = _sel.active_selections(cfg)
        if not shown:
            return
        index = shown[-1][0]
        cfg['trend_selections'] = [s for i, s in enumerate(cfg.get('trend_selections') or [])
                                   if i != index]
        _log_user_action("Correlation: removed the last selected-point line")
        self._refresh()

    def remove_all_selections(self):
        """Remove every selected-point line shown on these axes."""
        cfg = self.node.config
        drop = {i for i, _s in _sel.active_selections(cfg)}
        cfg['trend_selections'] = [s for i, s in enumerate(cfg.get('trend_selections') or [])
                                   if i not in drop]
        _log_user_action("Correlation: removed all selected-point lines",
                         {"removed": len(drop)})
        self._refresh()

    def eventFilter(self, watched, event):
        """Turn mouse drags on the plot into selection loops while selecting."""
        if not self._selecting:
            return super().eventFilter(watched, event)
        kind = event.type()
        if kind == QEvent.Type.KeyPress and event.key() == Qt.Key_Escape:
            self.stop_point_selection()
            return True
        if watched is not self.plot_widget.viewport():
            return super().eventFilter(watched, event)
        if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.LeftButton:
            self._begin_loop(event.position().toPoint())
            return True
        if kind == QEvent.Type.MouseMove and self._lasso is not None:
            self._extend_loop(event.position().toPoint())
            return True
        if kind == QEvent.Type.MouseButtonRelease and event.button() == Qt.LeftButton:
            self._close_loop()
            return True
        if kind == QEvent.Type.MouseButtonDblClick:
            return True
        return super().eventFilter(watched, event)

    def _view_point(self, pi, pos):
        """Plot coordinates of a widget position inside *pi*."""
        pt = pi.getViewBox().mapSceneToView(self.plot_widget.mapToScene(pos))
        return float(pt.x()), float(pt.y())

    def _begin_loop(self, pos):
        """Start a loop on the panel under the pointer."""
        pi = self._plot_item_at(pos)
        if pi is None or pi not in self._points_by_plot:
            return
        curve = pg.PlotCurveItem(pen=pg.mkPen('#DB2777', width=1.6, style=Qt.DashLine))
        curve.setZValue(30)
        pi.addItem(curve, ignoreBounds=True)
        self._lasso = {'pi': pi, 'pts': [self._view_point(pi, pos)], 'curve': curve}

    def _extend_loop(self, pos):
        """Add the pointer position to the loop and redraw its outline."""
        lasso = self._lasso
        lasso['pts'].append(self._view_point(lasso['pi'], pos))
        pts = np.asarray(lasso['pts'] + lasso['pts'][:1])
        lasso['curve'].setData(pts[:, 0], pts[:, 1])

    def _close_loop(self):
        """Store the finished loop and redraw, or drop it if it is too small."""
        lasso, self._lasso = self._lasso, None
        if lasso is None:
            return
        try:
            lasso['pi'].removeItem(lasso['curve'])
        except Exception:
            _itk_log.debug("Loop outline already gone")
        if len(lasso['pts']) < 3:
            return
        cfg = self.node.config
        sel = _sel.new_selection(lasso['pts'], self._plot_keys.get(lasso['pi'], ''), cfg)
        xs, ys = self._plot_points(lasso['pi'])
        held = int(_sel.inside(sel['polygon'], xs, ys).sum())
        cfg.setdefault('trend_selections', []).append(sel)
        _log_user_action("Correlation: fitted a trend line to selected points",
                         {"points": held, "panel": sel['plot'] or "main"})
        self._refresh()
        if self._selecting:
            self.plot_widget.viewport().setCursor(Qt.CrossCursor)

    def _plot_points(self, pi):
        """All points drawn on *pi*, pooled across its samples."""
        series = self._points_by_plot.get(pi) or []
        if not series:
            return np.array([]), np.array([])
        return (np.concatenate([a for a, _b in series]),
                np.concatenate([b for _a, b in series]))

    def _draw_selections(self, cfg):
        """Draw a line through the points inside each stored loop, on its own panel.

        The selected points are recoloured in the loop's colour and the loop
        is outlined faintly, so it is clear which points each line describes.
        Lines are refitted on the current data each time, so filters and
        sample changes are respected.
        """
        shown = _sel.active_selections(cfg)
        if not shown:
            return
        numbers = {i: k + 1 for k, (i, _s) in enumerate(shown)}
        log_x, log_y = bool(cfg.get('log_x')), bool(cfg.get('log_y'))
        for pi in list(self._points_by_plot):
            key = self._plot_keys.get(pi, '')
            x, y = self._plot_points(pi)
            for i, sel in _sel.active_selections(cfg, key):
                color = sel.get('color') or _sel.SELECTION_COLORS[0]
                poly = np.asarray(sel['polygon'] + sel['polygon'][:1])
                outline = pg.PlotCurveItem(poly[:, 0], poly[:, 1],
                                           pen=pg.mkPen(color, width=1, style=Qt.DotLine))
                outline.setZValue(9)
                pi.addItem(outline, ignoreBounds=True)
                mask, line = _sel.fit_selection(sel, x, y)
                if mask.any():
                    marked = create_single_color_scatter(pi, x[mask], y[mask], cfg, color)
                    if marked is not None:
                        marked.setZValue(8)
                if line is None:
                    _itk_log.debug("Selection %d holds too few points for a line", numbers[i])
                    continue
                lo, hi = np.percentile(x[mask], [2, 98])
                xs = np.linspace(lo, hi, 100)
                ys = line.intercept + line.slope * xs
                halo = pg.PlotDataItem(x=xs, y=ys, pen=pg.mkPen(color='w', width=6))
                halo.setZValue(12)
                pi.addItem(halo)
                name = None
                if cfg.get('show_correlation', True):
                    name = _sel.legend_text(numbers[i], line, log_x, log_y)
                    if pi.legend is None:
                        pi.addLegend(offset=(10, 10), labelTextSize='9pt')
                item = pg.PlotDataItem(x=xs, y=ys, name=name,
                                       pen=pg.mkPen(QColor(color).darker(260), width=3))
                item.setZValue(13)
                pi.addItem(item)

    def _plot_item_at(self, pos):
        """Resolve the clicked PlotItem using scene-space hit testing.

        This mirrors the reliable subplot hit-testing pattern used in other
        migrated result plots for item-targeted export actions.
        """
        scene_pos = self.plot_widget.mapToScene(pos)
        for item in self.plot_widget.scene().items():
            if isinstance(item, pg.PlotItem):
                rect = item.mapRectToScene(item.boundingRect())
                if rect.contains(scene_pos):
                    return item
        return None

    def _sanitize_filename_token(self, text: str) -> str:
        """Sanitize subplot names for use in export filename stems."""
        cleaned = re.sub(r'[^A-Za-z0-9._-]+', '_', (text or '').strip())
        return cleaned.strip('_') or "subplot"

    def _export_subplot(self, plot_item, subplot_ctx: dict):
        """Export only the clicked subplot while reusing full export options."""
        name_hint = subplot_ctx.get("title") or subplot_ctx.get("sample") or "subplot"
        token = self._sanitize_filename_token(name_hint)
        default_name = f"correlation_{token}" if token else "correlation_subplot"
        download_pyqtgraph_figure(
            self.plot_widget,
            self,
            default_name,
            export_item=plot_item,
        )

    def _open_plot_settings(self):
        """Open PlotSettingsDialog via the adapter bridge."""
        if not _CUSTOM_PLOT_AVAILABLE or _PlotSettingsDialog is None \
                or _PlotWidgetAdapter is None:
            return
        pi = next(
            (item for item in self.plot_widget.scene().items()
             if isinstance(item, pg.PlotItem)),
            None,
        )
        if pi is not None:
            _PlotSettingsDialog(
                _PlotWidgetAdapter(self.plot_widget, pi), self).exec()

    # ── Annotation helpers ──────────────────────

    def _click_to_data_coords(self, widget_pos) -> tuple:
        """Convert a right-click position in plot_widget coords to data coords
        on the primary plot item. Returns (x, y) as floats.
        """
        pi = getattr(self, '_primary_plot_item', None)
        if pi is None:
            return 0.0, 0.0
        vb = pi.getViewBox()
        if vb is None:
            return 0.0, 0.0
        try:
            scene_pt = self.plot_widget.mapToScene(widget_pos)
            data_pt = vb.mapSceneToView(scene_pt)
            return float(data_pt.x()), float(data_pt.y())
        except Exception:
            _itk_log.exception("Handled exception in _click_to_data_coords")
            return 0.0, 0.0

    def _current_xy_arrays(self):
        """Return (x_array, y_array) pooled across samples in the plot's
        rendered coordinate space (i.e. the same values the scatter points use).
        Returns (None, None) if unavailable."""
        cfg = self.node.config
        try:
            plot_data = self.node.extract_plot_data()
        except Exception:
            _itk_log.exception("Handled exception in _current_xy_arrays")
            return None, None
        if not plot_data:
            return None, None

        xs, ys = [], []
        if self._is_multi():
            for sd in plot_data.values():
                if not (sd and 'element_data' in sd):
                    continue
                x, y, _ = self._prepare_data(sd['element_data'], cfg)
                if len(x):
                    xs.append(np.asarray(x)); ys.append(np.asarray(y))
        else:
            if 'element_data' in plot_data:
                x, y, _ = self._prepare_data(plot_data['element_data'], cfg)
                if len(x):
                    xs.append(np.asarray(x)); ys.append(np.asarray(y))

        if not xs:
            return None, None
        return np.concatenate(xs), np.concatenate(ys)

    def _build_smart_actions(self) -> list:
        """Data-aware smart actions for correlation plots.

        All annotation coordinates are placed in the SAME coordinate system
        the scatter points use (i.e. what `_prepare_data` returns). Placements
        are additionally clamped to the data's (min, max) bounds so they never
        blow out pyqtgraph's autoRange — annotation items are also added with
        ignoreBounds=True for belt-and-suspenders.
        """
        # Annotation actions were intentionally removed in Correlation Phase 1.
        return []

    # ── Auto-detect ─────────────────────────

    def _auto_detect_correlations(self):
        pd_data = self.node.extract_plot_data()
        if not pd_data:
            QMessageBox.warning(self, "No Data", "No data available for correlation analysis.")
            return

        if self._is_multi():
            import pandas
            frames = []
            for sd in pd_data.values():
                if isinstance(sd, dict) and 'element_data' in sd:
                    frames.append(sd['element_data'])
            if not frames:
                return
            df = concat_frames(frames, ignore_index=True)
            counts = [f.attrs.get('counts') for f in frames]
            if all(c is not None for c in counts):
                df.attrs['counts'] = pandas.concat(counts, ignore_index=True)
        else:
            df = pd_data.get('element_data')

        if df is None or df.empty:
            QMessageBox.warning(self, "No Data", "Element data is empty.")
            return

        df = apply_saturation_filter(df, self.node.config)

        top = find_top_correlations(df, n_top=20, min_nonzero=10)
        if not top:
            QMessageBox.information(self, "No Correlations",
                                    "No significant correlations found.")
            return

        dlg = AutoCorrelationDialog(top, self)
        dlg.pair_selected.connect(self._apply_auto_pair)
        dlg.exec()
        release_window(dlg)

    def _apply_auto_pair(self, x_elem, y_elem):
        self.node.config['mode'] = 'Simple Element Correlation'
        self.node.config['x_element'] = x_elem
        self.node.config['y_element'] = y_elem
        self._refresh()

    # ── Refresh / draw ──────────────────────

    def _cleanup_color_bars(self):
        """Remove any existing per-plot color bars before a redraw."""
        for cb in self.active_color_bars:
            try:
                cb.remove()
            except Exception:
                _itk_log.exception("Handled exception in _cleanup_color_bars")
        self.active_color_bars.clear()

    def _suppress_native_plot_menus(self):
        """Disable native PyQtGraph right-click menus for Correlation plot items."""
        for item in self.plot_widget.scene().items():
            if isinstance(item, pg.PlotItem):
                try:
                    item.setMenuEnabled(False)
                except Exception:
                    _itk_log.exception("Handled exception in _suppress_native_plot_menus")
                vb = item.getViewBox()
                if vb is not None:
                    try:
                        vb.setMenuEnabled(False)
                    except Exception:
                        _itk_log.exception("Handled exception in _suppress_native_plot_menus")

    def _refresh(self):
        """Redraw Correlation plots from current config without changing math semantics."""
        try:
            self._cleanup_color_bars()
            self._subplot_context_by_plotitem = {}
            self._points_by_plot = {}
            self._plot_keys = {}
            self._stats_by_plot = {}
            self._lasso = None

            clear_plot_layout(self.plot_widget)
            self.plot_widget.setBackground('w')

            plot_data = self.node.extract_plot_data()

            primary_plot = None

            if not plot_data:
                pi = self.plot_widget.addPlot()
                ti = pg.TextItem(
                    "No data available\nRight-click for options",
                    anchor=(0.5, 0.5), color='gray')
                pi.addItem(ti); ti.setPos(0.5, 0.5)
                pi.hideAxis('left'); pi.hideAxis('bottom')
                primary_plot = pi
            else:
                cfg = self.node.config
                self._current_display_mode = self.normalize_display_mode(
                    cfg.get('display_mode', self.DISPLAY_MODE_OVERLAID)
                )
                cfg['display_mode'] = self._current_display_mode

                if self._is_multi():
                    dm = self._current_display_mode
                    if dm == self.DISPLAY_MODE_SUBPLOTS:
                        self._draw_subplots(plot_data, cfg)
                        equalize_panels(self.plot_widget, fit_y=cfg.get('auto_y', True))
                        primary_plot = self.plot_widget.getItem(0, 0)
                    elif dm == self.DISPLAY_MODE_SIDE:
                        self._draw_side_by_side(plot_data, cfg)
                        equalize_panels(self.plot_widget, fit_y=cfg.get('auto_y', True))
                        primary_plot = self.plot_widget.getItem(0, 0)
                    else:
                        pi = self.plot_widget.addPlot()
                        self._draw_combined(pi, plot_data, cfg)
                        apply_font_to_pyqtgraph(pi, cfg)
                        primary_plot = pi
                else:
                    pi = self.plot_widget.addPlot()
                    self._draw_single(pi, plot_data, cfg)
                    apply_font_to_pyqtgraph(pi, cfg)
                    primary_plot = pi

            if plot_data:
                self._draw_stats_boxes(self.node.config)
                self._draw_selections(self.node.config)
            self._primary_plot_item = primary_plot
            self._suppress_native_plot_menus()
            self.plot_widget.reapply_inline_overrides()

        except Exception as e:
            _itk_log.exception("Handled exception in _refresh")
            _itk_log.error(f"Error refreshing correlation display: {e}")
            import traceback; traceback.print_exc()

    # ── Drawing helpers ─────────────────────

    def _extract_xy_color(self, df, cfg):
        """Extract (x, y, color_or_None) arrays from a DataFrame and config."""
        mode = cfg.get('mode', 'Simple Element Correlation')

        if mode == 'Simple Element Correlation':
            xn = cfg.get('x_element', '')
            yn = cfg.get('y_element', '')
            if not (xn and yn and xn in df.columns and yn in df.columns):
                return np.array([]), np.array([]), None
            x = df[xn].values
            y = df[yn].values
            cn = cfg.get('color_element', 'None')
            c = df[cn].values if (cn != 'None' and cn in df.columns) else None
            return x, y, c
        else:
            xeq = cfg.get('x_equation', '').strip()
            yeq = cfg.get('y_equation', '').strip()
            if not (xeq and yeq):
                return np.array([]), np.array([]), None
            xa = evaluate_equation_array(xeq, df)
            ya = evaluate_equation_array(yeq, df)
            mask = ~(np.isnan(xa) | np.isnan(ya) | np.isinf(xa) | np.isinf(ya))
            return xa[mask], ya[mask], None

    def _prepare_data(self, df, cfg):
        """Filter + log-transform + outlier removal. Returns (x, y, color) ready for plotting."""
        df = apply_saturation_filter(df, cfg)
        if df.empty:
            return np.array([]), np.array([]), None

        x, y, c = self._extract_xy_color(df, cfg)
        if len(x) == 0:
            return x, y, c

        if cfg.get('filter_zeros', True):
            x, y, c = apply_zero_filter(x, y, c)

        if cfg.get('log_x') and len(x):
            others = [y] + ([c] if c is not None else [])
            x, others = apply_log_transform(x, others)
            y = others[0]
            c = others[1] if len(others) > 1 else None

        if cfg.get('log_y') and len(y):
            others = [x] + ([c] if c is not None else [])
            y, others = apply_log_transform(y, others)
            x = others[0]
            c = others[1] if len(others) > 1 else None

        if cfg.get('filter_outliers', False) and len(y) > 3:
            y_arr = np.asarray(y)
            pct = float(cfg.get('outlier_percentile', 99.0))
            lo, hi = np.percentile(y_arr, [100.0 - pct, pct])
            mask = (y_arr >= lo) & (y_arr <= hi)
            x = np.asarray(x)[mask]
            y = y_arr[mask]
            if c is not None:
                c = np.asarray(c)[mask]

        return x, y, c

    def _plot_scatter(
        self, pi, x, y, c, cfg, color,
        correlation_label: str | None = None,
        correlation_index: int = 0,
        correlation_count: int = 1,
        show_r: bool = True,
        is_single: bool = False,
        sample_key: str | None = None,
    ):
        """Add scatter + overlays to a PlotItem using already-prepared sample data.

        Trendline and correlation text visibility are owned by quick-toggle config
        keys. In overlaid multi-sample mode, optional ``correlation_label`` and
        index parameters place one visible r label per sample with capped lines
        to avoid dense label clutter.
        Args:
            pi (Any): The pi.
            x (Any): Input array or value.
            y (Any): Input array or value.
            c (Any): The c.
            cfg (Any): The cfg.
            color (Any): Colour value.
            correlation_label (str | None): Optional series label prefix for r
                text (e.g. sample display name).
            correlation_index (int): Series index used for r label vertical
                offset in overlaid plots.
            correlation_count (int): Number of series in the overlaid panel.
        """
        from PySide6.QtGui import QColor as _QC
        self._points_by_plot.setdefault(pi, []).append(
            (np.asarray(x, dtype=float), np.asarray(y, dtype=float)))
        self._plot_keys[pi] = sample_key or ''
        mode = cfg.get('mode', 'Simple Element Correlation')
        if (mode == 'Simple Element Correlation' and c is not None
                and cfg.get('color_element', 'None') != 'None'):
            scatter = create_color_mapped_scatter(pi, x, y, c, cfg, color)
            self._add_color_bar(pi, cfg, c)
        else:
            scatter = create_single_color_scatter(pi, x, y, cfg, color)
            if scatter is not None:
                if is_single:
                    scatter._color_identity_role = 'single'
                elif sample_key is not None:
                    scatter._color_identity_role = 'sample'
                    scatter._color_identity_key = sample_key

        trends = None
        if cfg.get('show_trendline', True) and str(cfg.get('trend_lines', '1')) != '1':
            trends = _fit_trend_lines(x, y, cfg)
        if trends is not None:
            _draw_trend_lines(pi, x, y, trends, cfg, color, sample_key or correlation_label)
        elif cfg.get('show_trendline', True) and len(x) > 1:
            add_trend_line(pi, x, y, color)

            if cfg.get('show_sd_band', False) and len(x) > 2:
                try:
                    coeffs = np.polyfit(x, y, 1)
                    y_hat = np.polyval(coeffs, x)
                    residuals = y - y_hat
                    sd_r = float(np.std(residuals))
                    x_sorted = np.sort(x)
                    y_fit = np.polyval(coeffs, x_sorted)
                    band_color = cfg.get('sd_band_color', '#3B82F6')
                    band_alpha = int(cfg.get('sd_band_alpha', 0.18) * 255)
                    qc = _QC(band_color); qc.setAlpha(band_alpha)
                    upper = y_fit + sd_r
                    lower = y_fit - sd_r
                    fill = pg.FillBetweenItem(
                        pg.PlotDataItem(x=x_sorted, y=upper),
                        pg.PlotDataItem(x=x_sorted, y=lower),
                        brush=pg.mkBrush(qc),
                    )
                    fill.setZValue(-5)
                    pi.addItem(fill)
                except Exception as e:
                    _itk_log.exception("Handled exception in _plot_scatter")
                    _itk_log.error(f'[SD envelope] {e}')

        if trends is not None and len(trends.lines) > 1:
            pass
        elif show_r and len(x) > 1:
            line = _stats_line(x, y, cfg)
            if line:
                self._stats_by_plot.setdefault(pi, []).append((correlation_label, color, line))

        if cfg.get('show_ref_line', False) and len(x) > 0:
            try:
                slope = float(cfg.get('ref_line_slope', 1.0))
                intercept = float(cfg.get('ref_line_intercept', 0.0))
                x_min, x_max = float(np.min(x)), float(np.max(x))
                xr = np.array([x_min - 0.05*(x_max - x_min),
                                x_max + 0.05*(x_max - x_min)])
                yr = slope * xr + intercept
                ref_color = cfg.get('ref_line_color', '#A32D2D')
                ref_style = _QT_LINE.get(cfg.get('ref_line_style', 'dash'),
                                         pg.QtCore.Qt.DashLine)
                ref_width = int(cfg.get('ref_line_width', 2))
                pi.addItem(pg.PlotDataItem(
                    x=xr, y=yr,
                    pen=pg.mkPen(color=ref_color, style=ref_style, width=ref_width)))
                custom_lbl = cfg.get('ref_line_label', '').strip()
                label = custom_lbl if custom_lbl else (
                    f'y = {slope:g}x' + (f' + {intercept:g}' if intercept else ''))
                lbl_item = pg.TextItem(label, color=ref_color, anchor=(0, 1))
                lbl_item.setPos(float(xr[-1]), float(yr[-1]))
                pi.addItem(lbl_item)
            except Exception as e:
                _itk_log.exception("Handled exception in _plot_scatter")
                _itk_log.error(f'[ref line] {e}')

        _apply_box(pi, cfg)
        return scatter

    def _apply_labels(self, pi, cfg):
        """Name both axes like the Figure Builder: element, quantity and unit.

        On a log axis the ticks already read as powers of ten, so the name
        carries no ``log`` of its own.
        """
        if cfg.get('mode') != 'Simple Element Correlation':
            xl = cfg.get('x_label', '') or cfg.get('x_equation', 'X-axis')
            yl = cfg.get('y_label', '') or cfg.get('y_equation', 'Y-axis')
        else:
            noun = quantity_name(cfg.get('data_type_display', 'Counts'))
            xl = f"{cfg.get('x_element', 'X')} {noun}"
            yl = f"{cfg.get('y_element', 'Y')} {noun}"
            lm = cfg.get('label_mode', 'Symbol')
            xl = format_label_text_tokens(xl, lm, Renderer.HTML)
            yl = format_label_text_tokens(yl, lm, Renderer.HTML)
        set_axis_labels(pi, xl, yl, cfg)

        pi.getAxis('bottom').setLogMode(bool(cfg.get('log_x', False)))
        pi.getAxis('left').setLogMode(bool(cfg.get('log_y', False)))
        _tidy_axes(pi)

        if not cfg.get('auto_x', True):
            pi.setXRange(cfg.get('x_min', 0), cfg.get('x_max', 1000), padding=0)
        if not cfg.get('auto_y', True):
            pi.setYRange(cfg.get('y_min', 0), cfg.get('y_max', 1000), padding=0)

    # ── Single sample ───────────────────────

    def _draw_single(self, pi, plot_data, cfg):
        df = plot_data.get('element_data')
        if df is None or df.empty:
            return
        x, y, c = self._prepare_data(df, cfg)
        if len(x) == 0:
            pi.addItem(pg.TextItem("No valid data", anchor=(0.5, 0.5), color='red'))
            return
        color = cfg.get('single_sample_color', '#3B82F6')
        self._plot_scatter(pi, x, y, c, cfg, color, is_single=True)
        self._apply_labels(pi, cfg)

    # ── Multiple samples ────────────────────

    def _draw_subplots(self, plot_data, cfg):
        """Draw one subplot per sample and register subplot-export context.

        Empty panels after filtering show a clear message so users can
        distinguish filtered-out samples from rendering failures.
        """
        items = self._ordered_plot_data_items(plot_data)
        names = [sn for sn, _ in items]
        cols = min(3, len(names))
        for i, (sn, sd) in enumerate(items):
            pi = self.plot_widget.addPlot(row=i // cols, col=i % cols)
            if sd and 'element_data' in sd:
                x, y, c = self._prepare_data(sd['element_data'], cfg)
                if len(x):
                    color = get_sample_color(sn, i, cfg)
                    self._plot_scatter(pi, x, y, c, cfg, color, sample_key=sn)
                else:
                    self._add_no_valid_data_message(pi)
                title = get_display_name(sn, cfg)
                pi.setTitle(title)
                self._apply_labels(pi, cfg)
                apply_font_to_pyqtgraph(pi, cfg)
                self._subplot_context_by_plotitem[pi] = {
                    "sample": sn,
                    "title": title,
                    "mode": self.DISPLAY_MODE_SUBPLOTS,
                }

    def _draw_side_by_side(self, plot_data, cfg):
        """Draw one panel per sample in one row and register export context.

        Panels with no valid paired data after filtering display an explicit
        message instead of remaining unexplained blank plots.
        """
        first_pi = None
        for i, (sn, sd) in enumerate(self._ordered_plot_data_items(plot_data)):
            pi = self.plot_widget.addPlot(row=0, col=i)
            if sd and 'element_data' in sd:
                x, y, c = self._prepare_data(sd['element_data'], cfg)
                if len(x):
                    color = get_sample_color(sn, i, cfg)
                    self._plot_scatter(pi, x, y, c, cfg, color, sample_key=sn)
                else:
                    self._add_no_valid_data_message(pi)
            title = get_display_name(sn, cfg)
            pi.setTitle(title)
            if first_pi is None:
                first_pi = pi
                self._apply_labels(pi, cfg)
            else:
                pi.setYLink(first_pi)
                pi.getAxis('left').setLabel('')
                pi.getAxis('left').setStyle(showValues=False)
                pi.getAxis('bottom').setLogMode(bool(cfg.get('log_x', False)))
                pi.getAxis('left').setLogMode(bool(cfg.get('log_y', False)))
                _tidy_axes(pi)
                if not cfg.get('auto_x', True):
                    pi.setXRange(cfg.get('x_min', 0), cfg.get('x_max', 1000), padding=0)
            apply_font_to_pyqtgraph(pi, cfg)
            self._subplot_context_by_plotitem[pi] = {
                "sample": sn,
                "title": title,
                "mode": self.DISPLAY_MODE_SIDE,
            }

    def _draw_combined(self, pi, plot_data, cfg):
        """Draw all samples overlaid in one panel with capped per-sample r labels."""
        legend_items = []
        valid_series = []
        for i, (sn, sd) in enumerate(self._ordered_plot_data_items(plot_data)):
            if not (sd and 'element_data' in sd):
                continue
            x, y, c = self._prepare_data(sd['element_data'], cfg)
            if len(x) == 0:
                continue
            valid_series.append((i, sn, x, y, c))

        if not valid_series:
            self._add_no_valid_data_message(pi)
            self._apply_labels(pi, cfg)
            return

        show_r_cfg = cfg.get('show_r_per_sample', {})
        r_count = sum(1 for _, sn, *_ in valid_series if show_r_cfg.get(sn, True))
        r_index = 0
        for idx, (i, sn, x, y, c) in enumerate(valid_series):
            color = get_sample_color(sn, i, cfg)
            sample_label = get_display_name(sn, cfg)
            show_r = show_r_cfg.get(sn, True)
            scatter = self._plot_scatter(
                pi, x, y, c, cfg, color,
                correlation_label=sample_label,
                correlation_index=r_index,
                correlation_count=r_count,
                show_r=show_r,
            )
            if show_r:
                r_index += 1
            legend_items.append((scatter, sample_label))

        self._apply_labels(pi, cfg)
        if legend_items and not self._stats_by_plot.get(pi):
            leg = pi.addLegend()
            for item, name in legend_items:
                leg.addItem(item, name)

    def _add_color_bar(self, pi, cfg, c):
        """Colour scale of the colouring element, in the top-right corner of the plot.

        It is pinned to the corner of the plot area, so zooming or resizing
        never moves it over the points or out of view.
        """
        from results.results_isotope import InsetColorBarItem
        values = np.asarray(c, dtype=float)
        values = values[np.isfinite(values)]
        if not values.size or np.nanmin(values) == np.nanmax(values):
            return
        noun = quantity_name(cfg.get('data_type_display', 'Counts'))
        element = cfg.get('color_element', '')
        if cfg.get('label_mode', 'Symbol') == 'Symbol':
            element = parse_element_label(element)[0] or element
        name = f"{element} {noun}"
        cmap = make_viridis_colormap()
        stops = [(p, tuple(int(v) for v in col[:3])) for p, col in zip(*cmap.getStops('byte'))]
        bar = InsetColorBarItem(units.relabel(name), vmin=float(values.min()),
                                vmax=float(values.max()), log=False, stops=stops)
        bar.setParentItem(pi.vb)

        def place(*_):
            rect = pi.vb.boundingRect()
            bar.setPos(max(0.0, rect.width() - bar.boxWidth() - 10), 10)

        pi.vb.sigResized.connect(place)
        place()

    def _draw_stats_boxes(self, cfg):
        """Write each plot's fitted line, r and particle count in a box, top left.

        The box is pinned to the corner of the plot area like the Figure
        Builder's legend, so it stays readable whatever the axis range. With
        several samples in one plot, each gets a line in its own colour.
        """
        fc = get_font_config(cfg)
        size = max(int(fc.get('size', 12)) - 4, 8)
        for pi, rows in self._stats_by_plot.items():
            shown = rows[:STATS_MAX_LINES]
            html = []
            for label, color, line in shown:
                if label:
                    html.append(f"<span style='color:{color}'>&#9632;</span> "
                                f"<b>{label}</b>&nbsp; {line}")
                else:
                    html.append(line)
            if len(rows) > len(shown):
                html.append(f"+{len(rows) - len(shown)} more")
            box = pg.TextItem(anchor=(0, 0), fill=pg.mkBrush(255, 255, 255, 225),
                              border=pg.mkPen('#CBD5E1', width=1))
            box.setHtml(f"<div style='font-family:{fc.get('family', 'Arial')}; "
                        f"font-size:{size}pt; color:#1f2937'>{'<br>'.join(html)}</div>")
            box.setZValue(90)
            box.setParentItem(pi.vb)
            box.setPos(10, 10)

    def _add_no_valid_data_message(self, pi, text: str = "No valid paired data after filtering."):
        """Show a centered non-modal empty-data message in the given PlotItem."""
        ti = pg.TextItem(text, anchor=(0.5, 0.5), color='gray')
        pi.addItem(ti)
        try:
            vr = pi.getViewBox().state['viewRange']
            x_mid = vr[0][0] + 0.5 * (vr[0][1] - vr[0][0])
            y_mid = vr[1][0] + 0.5 * (vr[1][1] - vr[1][0])
            ti.setPos(x_mid, y_mid)
        except Exception:
            _itk_log.exception("Handled exception in _add_no_valid_data_message")
            ti.setPos(0.5, 0.5)


class CorrelationGraphicsLayoutWidget(EnhancedGraphicsLayoutWidget):
    """Correlation GraphicsLayout widget.

    Uses the shared inline double-click editors, uniform with the other plots:
    clicking a sample's scatter series opens a colour picker that persists to
    config (``single_sample_color`` / ``sample_colors``), while the axis, title,
    legend and background use the shared editors. The scatter series are tagged
    with their colour identity in ``_plot_scatter`` so no override is needed.
    """


class CorrelationPlotNode(QObject):
    """
    Correlation plot node with multiple sample support and auto-detection.
    """

    position_changed = Signal(object)
    configuration_changed = Signal()

    DEFAULT_CONFIG = {
        'mode': 'Simple Element Correlation',
        'x_element': '', 'y_element': '', 'color_element': 'None',
        'x_equation': '', 'y_equation': '',
        'x_label': 'X-axis', 'y_label': 'Y-axis',
        'label_mode': 'Symbol',
        'data_type_display': 'Counts',
        'filter_zeros': True, 'filter_saturated': True,
        'filter_outliers': False,
        'outlier_percentile': 99.0,
        'saturation_threshold': 10000,
        'show_correlation': True, 'show_trendline': True,
        'trend_lines': '1', 'trend_color_points': False,
        'show_sd_band': False,
        'sd_band_color': '#3B82F6',
        'sd_band_alpha': 0.18,
        'show_ref_line': False,
        'ref_line_slope': 1.0,
        'ref_line_intercept': 0.0,
        'ref_line_color': '#A32D2D',
        'ref_line_style': 'dash',
        'ref_line_width': 2,
        'ref_line_label': '',
        'log_x': False, 'log_y': False,
        'auto_x': True, 'x_min': 0.0, 'x_max': 1000.0,
        'auto_y': True, 'y_min': 0.0, 'y_max': 1000.0,
        'marker_size': 6, 'marker_alpha': 0.7,
        'single_sample_color': '#3B82F6',
        'display_mode': 'Overlaid (Different Colors)',
        'show_box': True,
        'sample_colors': {}, 'sample_name_mappings': {},
        'sample_order': [],
        'show_r_per_sample': {},
        'font_family': 'Times New Roman', 'font_size': 18,
        'font_bold': False, 'font_italic': False, 'font_color': '#000000',
    }

    def __init__(self, parent_window=None):
        super().__init__()
        self.title = "Element Correlation"
        self.node_type = "correlation_plot"
        self.parent_window = parent_window
        self.position = None
        self._has_input = True
        self._has_output = False
        self.input_channels = ["input"]
        self.output_channels = []
        from results.shared_plot_utils import deep_copy_config
        self.config = deep_copy_config(self.DEFAULT_CONFIG)
        self.input_data = None

    def set_position(self, pos):
        if self.position != pos:
            self.position = pos
            self.position_changed.emit(pos)

    def configure(self, parent_window):
        """Open this node's figure, reusing one persistent (hide-on-close) window."""
        from results.shared_plot_utils import show_persistent_figure
        return show_persistent_figure(
            self, lambda: CorrelationPlotDisplayDialog(self, parent_window))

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
        if not self.config.get('x_element') or not self.config.get('y_element'):
            self._auto_configure_elements()
        self.configuration_changed.emit()

    def _auto_configure_elements(self):
        elems = self._get_elements()
        if len(elems) >= 2:
            self.config['x_element'] = elems[0]
            self.config['y_element'] = elems[1]

    def _get_elements(self) -> list:
        if not self.input_data:
            return []
        sel = self.input_data.get('selected_isotopes', [])
        return sort_isotopes_by_mass(iso['label'] for iso in sel)

    def extract_plot_data(self):
        if not self.input_data:
            return None
        dk = DATA_KEY_MAPPING.get(
            self.config.get('data_type_display', 'Counts'), 'elements')
        itype = self.input_data.get('type')

        if itype == 'sample_data':
            particles = self.input_data.get('particle_data')
            df = _matrix_with_counts(particles, dk) if particles else None
            return {'element_data': df} if df is not None else None

        elif itype == 'multiple_sample_data':
            particles = self.input_data.get('particle_data', [])
            names = self.input_data.get('sample_names', [])
            if not particles:
                return None
            grouped = {n: [] for n in names}
            for p in particles:
                src = p.get('source_sample')
                if src in grouped:
                    grouped[src].append(p)
            result = {}
            for sn, plist in grouped.items():
                df = _matrix_with_counts(plist, dk)
                if df is not None:
                    result[sn] = {'element_data': df}
            return result or None

        return None
