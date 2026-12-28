"""The plot of a calibration: its standards, the fit, and the points that are left out."""
import logging

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QTimer, Signal
from PySide6.QtGui import QColor, QFont

from tools.theme import theme
from utils.notation import is_scientific, raised
from widget.custom_plot_widget import StyledPlotWidget

_itk_log = logging.getLogger("IsotopeTrack.widget.calibration_plot")


class CalibrationPlotWidget(StyledPlotWidget):
    """The fit of a calibration. A click on a point leaves it out, or uses it again."""

    point_exclusion_toggled = Signal(int)

    _DOUBLE_CLICK_MS = 350

    def __init__(self, parent=None):
        super().__init__(parent)
        self._x = np.array([])
        self._y = np.array([])
        self._y_std = np.array([])
        self._y_fit = np.array([])
        self._excluded = set()
        self._outliers = set()
        self._folder_names = []
        self._last_fit_stats = None
        self._last_unit_label = None
        self._pending_click_index = None

        self.legend.anchor((1, 1), (1, 1), offset=(-20, -60))
        self._build_calibration_items()
        self.wear_look()

        self._click_timer = QTimer(self)
        self._click_timer.setSingleShot(True)
        self._click_timer.timeout.connect(self._emit_pending_click)

        self.getPlotItem().getViewBox().sigRangeChanged.connect(
            lambda *_: self._reposition_equation())

    def wear_look(self):
        """Look as the user wants, also the error bars, the equation and the text at a point."""
        if hasattr(self, "_tooltip"):
            p, style = theme.palette, self.text_style()
            self._err_item.setData(pen=pg.mkPen(style.color, width=1))
            self.set_usual(self._scatter_included, pen=pg.mkPen(p.plot_bg, width=1))
            self._equation_text.setColor(QColor(style.color))
            self._tooltip.setColor(QColor(p.text_primary))
            self._tooltip.fill = pg.mkBrush(QColor(p.bg_secondary))
            self._tooltip.border = pg.mkPen(QColor(p.border))
            self._tooltip.update()
        super().wear_look()

    # ── Persistent plot items ────────────────────────────────────────────

    def _build_calibration_items(self):
        self._err_item = pg.ErrorBarItem(pen=pg.mkPen((90, 90, 90), width=1))
        self.addItem(self._err_item)

        self._fit_line = pg.PlotDataItem(
            pen=pg.mkPen('#e53935', width=2),
            name='Fit',
        )
        self.addItem(self._fit_line)

        self._scatter_outliers = pg.ScatterPlotItem(
            size=22, symbol='o',
            pen=pg.mkPen('#fb8c00', width=2),
            brush=pg.mkBrush(0, 0, 0, 0),
        )
        self.addItem(self._scatter_outliers)

        self._scatter_included = pg.ScatterPlotItem(
            size=12, symbol='o',
            pen=pg.mkPen('w', width=1),
            brush=pg.mkBrush('#1e88e5'),
            hoverable=True,
            name='Included',
        )
        self.addItem(self._scatter_included)

        self._scatter_excluded = pg.ScatterPlotItem(
            size=14, symbol='x',
            pen=pg.mkPen('#9e9e9e', width=2),
            brush=pg.mkBrush(0, 0, 0, 0),
            hoverable=True,
            name='Excluded',
        )
        self.addItem(self._scatter_excluded)

        self._equation_text = pg.TextItem(anchor=(0, 0), color='#333333')
        self._equation_text.setFont(QFont('Times New Roman', 12))
        self.addItem(self._equation_text, ignoreBounds=True)

        self._tooltip = pg.TextItem(
            anchor=(0, 1),
            color='#000000',
            fill=pg.mkBrush(255, 255, 220, 230),
            border=pg.mkPen('#666666'),
        )
        self._tooltip.setFont(QFont('Helvetica', 10))
        self._tooltip.setZValue(100)
        self.addItem(self._tooltip, ignoreBounds=True)
        self._tooltip.setVisible(False)

        self._scatter_included.sigClicked.connect(self._on_scatter_clicked)
        self._scatter_excluded.sigClicked.connect(self._on_scatter_clicked)

    # ── Public API ───────────────────────────────────────────────────────

    def update_plot(self, x_data, y_data, y_std, method='zero', y_fit=None,
                    key="Data", *,
                    excluded_indices=None, folder_names=None, fit_stats=None,
                    outlier_indices=None, unit_label=None):
        """
        Refresh the plot with new data.

        The first six arguments match the original signature so existing
        callers keep working. The keyword-only args below are the new
        interactive-plot features; pass them to get the new behaviour,
        omit them to get the old look.

        Args:
            excluded_indices: iterable of ints; points rendered as grey X.
            folder_names: list[str] same length as x_data, used in tooltip.
            fit_stats: dict with 'slope', 'intercept', 'r_squared' for the
                on-plot equation annotation.
            outlier_indices: iterable of ints; orange-ring overlay.
            unit_label: e.g. 'ppb'; appears in the equation + tooltip.
        """
        x = np.asarray(x_data, dtype=float)
        y = np.asarray(y_data, dtype=float)
        y_std_arr = (np.asarray(y_std, dtype=float)
                     if y_std is not None and len(y_std)
                     else np.zeros_like(y))
        y_fit_arr = (np.asarray(y_fit, dtype=float)
                     if y_fit is not None and len(y_fit)
                     else np.zeros_like(y))

        self._x = x
        self._y = y
        self._y_std = y_std_arr
        self._y_fit = y_fit_arr
        self._folder_names = (list(folder_names) if folder_names
                              else [f"Point {i + 1}" for i in range(len(x))])
        self._excluded = set(int(i) for i in (excluded_indices or []))
        self._outliers = set(int(i) for i in (outlier_indices or []))
        self._last_fit_stats = fit_stats
        self._last_unit_label = unit_label

        if method:
            self._fit_line.opts['name'] = f'{str(method).capitalize()} fit'

        self._redraw_markers()
        self._redraw_fit_line()
        self._redraw_equation()
        self.getPlotItem().getViewBox().autoRange()

    def clear_plot(self):
        self._x = np.array([])
        self._y = np.array([])
        self._y_std = np.array([])
        self._y_fit = np.array([])
        self._excluded.clear()
        self._outliers.clear()
        self._folder_names = []
        self._last_fit_stats = None
        self._last_unit_label = None

        self._scatter_included.setData([], [])
        self._scatter_excluded.setData([], [])
        self._scatter_outliers.setData([], [])
        self._fit_line.setData([], [])
        self._err_item.setData(x=np.array([]), y=np.array([]),
                               height=np.array([]))
        self._equation_text.setText('')
        self._tooltip.setVisible(False)

    def mouseDoubleClickEvent(self, event):
        if self._click_timer.isActive():
            self._click_timer.stop()
        self._pending_click_index = None
        super().mouseDoubleClickEvent(event)

    # ── Redraw helpers ──────────────────────────────────────────────────

    def _redraw_markers(self):
        x, y = self._x, self._y
        if len(x) == 0:
            self._scatter_included.setData([], [])
            self._scatter_excluded.setData([], [])
            self._scatter_outliers.setData([], [])
            self._err_item.setData(x=np.array([]), y=np.array([]),
                                   height=np.array([]))
            return

        included_idx = [i for i in range(len(x)) if i not in self._excluded]
        excluded_idx = [i for i in range(len(x)) if i in self._excluded]

        inc_spots = [{'pos': (x[i], y[i]), 'data': int(i)}
                     for i in included_idx]
        exc_spots = [{'pos': (x[i], y[i]), 'data': int(i)}
                     for i in excluded_idx]
        self._scatter_included.setData(inc_spots)
        self._scatter_excluded.setData(exc_spots)

        outlier_pts = [i for i in included_idx if i in self._outliers]
        if outlier_pts:
            self._scatter_outliers.setData(x[outlier_pts], y[outlier_pts])
        else:
            self._scatter_outliers.setData([], [])

        if included_idx:
            inc = np.array(included_idx)
            self._err_item.setData(
                x=x[inc], y=y[inc],
                height=2 * self._y_std[inc],
                beam=0.05,
            )
        else:
            self._err_item.setData(x=np.array([]), y=np.array([]),
                                   height=np.array([]))

    def _redraw_fit_line(self):
        if len(self._x) == 0 or len(self._y_fit) == 0:
            self._fit_line.setData([], [])
            return
        included = [i for i in range(len(self._x)) if i not in self._excluded]
        if len(included) < 2:
            self._fit_line.setData([], [])
            return
        inc = np.array(included)
        xi = self._x[inc]
        yi = self._y_fit[inc]
        order = np.argsort(xi)
        self._fit_line.setData(xi[order], yi[order])

    def _redraw_equation(self):
        stats = self._last_fit_stats
        if not stats:
            self._equation_text.setText('')
            return
        slope = float(stats.get('slope', 0.0))
        intercept = float(stats.get('intercept', 0.0))
        r2 = float(stats.get('r_squared', 0.0))

        def written(value):
            """A coefficient; it has a power of ten when the user wants that."""
            return raised(value) if is_scientific() and value else f"{value:.4g}"

        if abs(intercept) < 1e-9:
            eq = f"y = {written(slope)} \u00B7 x"
        elif intercept >= 0:
            eq = f"y = {written(slope)} \u00B7 x + {written(intercept)}"
        else:
            eq = f"y = {written(slope)} \u00B7 x \u2212 {written(abs(intercept))}"

        suffix = f"  [{self._last_unit_label}]" if self._last_unit_label else ""
        lines = [f"{eq}{suffix}",
                 f"R\u00B2 = {r2:.5f}" if np.isfinite(r2) else "manual slope"]
        if self._excluded:
            lines.append(f"({len(self._excluded)} point(s) excluded)")
        self._equation_text.setText('\n'.join(lines))
        self._reposition_equation()

    def _reposition_equation(self):
        try:
            vb = self.getPlotItem().getViewBox()
            (x_min, x_max), (y_min, y_max) = vb.viewRange()
            dx = (x_max - x_min) * 0.02
            dy = (y_max - y_min) * 0.02
            self._equation_text.setPos(x_min + dx, y_max - dy)
        except Exception:
            _itk_log.exception("Handled exception in _reposition_equation")

    # ── Click & hover handlers ──────────────────────────────────────────

    def _on_scatter_clicked(self, _plot, points, event=None):
        """A single press on a scatter fires this. We queue the
        exclusion toggle and let mouseDoubleClickEvent cancel it if a
        second click follows within _DOUBLE_CLICK_MS.
        """
        if not points:
            return
        raw = points[0].data()
        if raw is None:
            return
        try:
            idx = int(raw)
        except (TypeError, ValueError):
            _itk_log.exception("Handled exception in _on_scatter_clicked")
            return
        self._pending_click_index = idx
        self._click_timer.start(self._DOUBLE_CLICK_MS)

    def _emit_pending_click(self):
        if self._pending_click_index is not None:
            self.point_exclusion_toggled.emit(self._pending_click_index)
            self._pending_click_index = None
