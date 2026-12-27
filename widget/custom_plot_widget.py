"""The plots of signals over time, and of what is calculated from them.

How they look is changed in :mod:`widget.plot_settings` and kept by
:mod:`widget.plot_look`.
"""
import logging

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Signal
from PySide6.QtGui import QAction, QColor, QCursor

from tools.theme import theme as _app_theme
from widget.exclusion_region import ExclusionRegion
from widget.plot_look import Dressed
from widget.plot_settings import open_plot_settings
from widget.plot_tools import add_view_all_button, part_at, place_view_all_button

_itk_log = logging.getLogger("IsotopeTrack.widget.custom_plot_widget")


class CustomPlotItem(pg.PlotItem):
    """A plot whose right-click menu opens the plot settings."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.plot_widget = None
        self._settings_action = None

    def getContextMenus(self, event):
        menu = super().getContextMenus(event)
        if self.plot_widget is not None:
            existing = [a.text() for a in menu.actions()]
            if "Plot Settings..." not in existing:
                menu.addSeparator()
                if self._settings_action is None:
                    self._settings_action = QAction("Plot Settings...", self.plot_widget)
                    self._settings_action.triggered.connect(self.plot_widget.open_plot_settings)
                menu.addAction(self._settings_action)
        return menu


class EnhancedPlotWidget(Dressed, pg.PlotWidget):
    """The plot of a signal over time, with a cross under the mouse and time ranges that are left out."""

    exclusionRegionsChanged = Signal()
    look_kind = "time"
    axis_names = {"left": ("Intensity", "counts"), "bottom": ("Time", "s")}

    def __init__(self, parent=None):
        self.custom_plot_item = CustomPlotItem()
        super().__init__(parent, plotItem=self.custom_plot_item)
        self.custom_plot_item.plot_widget = self
        self.setup_appearance()
        self.setup_interaction_features()

        self._excluded_regions = []
        self._suppress_exclusion_signal = False
        self._last_context_menu_x = None
        self._install_exclusion_context_menu()

    def setup_interaction_features(self):
        self.setMouseEnabled(x=True, y=True)
        vb = self.getPlotItem().getViewBox()
        vb.setMouseMode(vb.RectMode)
        try:
            _cross = QColor(_app_theme.palette.plot_fg)
            self.vertical_line = pg.InfiniteLine(angle=90, movable=False, pen=pg.mkPen(_cross, width=0.5))
            self.horizontal_line = pg.InfiniteLine(angle=0, movable=False, pen=pg.mkPen(_cross, width=0.5))
            self.addItem(self.vertical_line)
            self.addItem(self.horizontal_line)
            self.scene().sigMouseMoved.connect(self.mouse_moved)
        except Exception as e:
            _itk_log.exception("Handled exception in setup_interaction_features")
            _itk_log.error(f"Warning: Could not setup crosshair: {e}")
        self._view_all_btn = add_view_all_button(
            self, lambda: self.getPlotItem().getViewBox().autoRange())

    def setup_appearance(self):
        """Give the plot its axes and its legend, as the user wants them to look."""
        plot = self.getPlotItem()
        plot.hideButtons()
        for side in ("left", "bottom"):
            plot.getAxis(side).setGrid(False)
        plot.getAxis("left").enableAutoSIPrefix(False)
        self.legend = self.addLegend(offset=(-30, 30))
        self._begin_look()
        self.wear_look()

    def wear_look(self):
        """Look as the user wants, also the cross under the mouse."""
        super().wear_look()
        for line in (getattr(self, "vertical_line", None), getattr(self, "horizontal_line", None)):
            if line is not None:
                line.setPen(pg.mkPen(self.text_style().color, width=0.5))

    def open_plot_settings(self):
        """Let the user change how the plot looks."""
        open_plot_settings(self)

    def mouseDoubleClickEvent(self, event):
        """Let the user change what is under the mouse, but not in a range that is left out."""
        place = self.mapToScene(event.position().toPoint())
        moment = self.getPlotItem().getViewBox().mapSceneToView(place).x()
        event.accept()
        if not any(low <= moment <= high for low, high, _ in self.get_exclusion_regions()):
            open_plot_settings(self, part_at(self, place))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        place_view_all_button(self, getattr(self, '_view_all_btn', None))

    # ── Exclusion regions ────────────────────────────────────────────────

    def _install_exclusion_context_menu(self):
        """
        Add 'Add exclusion region here (this element / whole sample)' and
        'Clear all exclusion regions' entries to the ViewBox right-click
        menu.

        We also remember the X-coordinate of the click so 'Add here' can
        place the new band under the cursor.
        """
        try:
            vb = self.getPlotItem().getViewBox()
            menu = vb.menu

            menu.addSeparator()

            self._action_add_exclusion_element = QAction(
                "Add exclusion region here (this element)", menu)
            self._action_add_exclusion_element.triggered.connect(
                lambda: self._add_exclusion_region_at_cursor(scope='element'))
            menu.addAction(self._action_add_exclusion_element)

            self._action_add_exclusion_sample = QAction(
                "Add exclusion region here (whole sample)", menu)
            self._action_add_exclusion_sample.triggered.connect(
                lambda: self._add_exclusion_region_at_cursor(scope='sample'))
            menu.addAction(self._action_add_exclusion_sample)

            self._action_clear_exclusions = QAction(
                "Clear all exclusion regions", menu)
            self._action_clear_exclusions.triggered.connect(
                self.clear_exclusion_regions)
            menu.addAction(self._action_clear_exclusions)

            menu.aboutToShow.connect(self._capture_context_menu_position)
        except Exception as e:
            _itk_log.exception("Handled exception in _install_exclusion_context_menu")
            _itk_log.error(f"Warning: Could not install exclusion context menu: {e}")

    def _capture_context_menu_position(self):
        """Cache the data-X under the cursor when the context menu opens."""
        try:
            vb = self.getPlotItem().getViewBox()
            global_pos = QCursor.pos()
            scene_pos = self.mapToScene(self.mapFromGlobal(global_pos))
            data_pos = vb.mapSceneToView(scene_pos)
            self._last_context_menu_x = float(data_pos.x())
        except Exception:
            _itk_log.exception("Handled exception in _capture_context_menu_position")
            self._last_context_menu_x = None

    def _add_exclusion_region_at_cursor(self, scope='element'):
        """Create a new band centred on the last right-click X-position.

        Falls back to the centre of the current X view-range if the
        click position couldn't be captured. Width defaults to 5% of the
        current X-range so the band is immediately visible and grabbable.
        """
        try:
            vb = self.getPlotItem().getViewBox()
            (x_min, x_max), _ = vb.viewRange()
            span = (x_max - x_min) * 0.05
            if span <= 0:
                span = 1.0
            cx = (self._last_context_menu_x
                  if self._last_context_menu_x is not None
                  else 0.5 * (x_min + x_max))
            self.add_exclusion_region(cx - span / 2.0, cx + span / 2.0,
                                      scope=scope)
        except Exception as e:
            _itk_log.exception("Handled exception in _add_exclusion_region_at_cursor")
            _itk_log.error(f"Warning: Could not add exclusion region: {e}")

    def add_exclusion_region(self, x_min, x_max, scope='element'):
        """Add a new exclusion band spanning [x_min, x_max] (data coords).

        ``scope`` is either ``'element'`` (red, applies only to the
        currently displayed element) or ``'sample'`` (blue, applies to
        every element in the sample). MainWindow uses these to decide
        which signals to mask before particle detection.

        Returns the created ExclusionRegion. Emits exclusionRegionsChanged.
        """
        try:
            x_min = float(x_min); x_max = float(x_max)
            if x_min > x_max:
                x_min, x_max = x_max, x_min
            region = ExclusionRegion(values=(x_min, x_max), owner=self,
                                     scope=scope)
            self.addItem(region, ignoreBounds=True)
            region.sigRegionChangeFinished.connect(self._on_region_edited)
            self._excluded_regions.append(region)
            self._emit_exclusion_changed()
            return region
        except Exception as e:
            _itk_log.exception("Handled exception in add_exclusion_region")
            _itk_log.error(f"Warning: add_exclusion_region failed: {e}")
            return None

    def remove_exclusion_region(self, region):
        """Remove a single exclusion band. Emits exclusionRegionsChanged."""
        try:
            if region in self._excluded_regions:
                self._excluded_regions.remove(region)
            try:
                self.removeItem(region)
            except Exception:
                _itk_log.exception("Handled exception in remove_exclusion_region")
            self._emit_exclusion_changed()
        except Exception as e:
            _itk_log.exception("Handled exception in remove_exclusion_region")
            _itk_log.error(f"Warning: remove_exclusion_region failed: {e}")

    def clear_exclusion_regions(self):
        """Remove every exclusion band. Emits exclusionRegionsChanged."""
        if not self._excluded_regions:
            return
        for region in list(self._excluded_regions):
            try:
                self.removeItem(region)
            except Exception:
                _itk_log.exception("Handled exception in clear_exclusion_regions")
        self._excluded_regions.clear()
        self._emit_exclusion_changed()

    def exclusion_items(self):
        """The exclusion bands on the plot.

        Returns:
            list[ExclusionRegion]: In the order they were added.
        """
        return list(self._excluded_regions)

    def get_exclusion_regions(self):
        """Return excluded X-ranges as a list of (x_min, x_max, scope).

        Bands are returned in the order they were added so MainWindow can
        match per-region scope without re-merging. (Merging happens only
        in get_exclusion_mask, which is what cares about it.)
        """
        out = []
        for r in self._excluded_regions:
            try:
                lo, hi = sorted(r.getRegion())
                out.append((float(lo), float(hi), r.scope()))
            except Exception:
                _itk_log.exception("Handled exception in get_exclusion_regions")
                continue
        return out

    def set_exclusion_regions(self, regions):
        """Replace the current set of exclusion bands with the given list.

        ``regions`` is an iterable whose elements may be either:
          - (x_min, x_max)               -> implicitly scope='element'
          - (x_min, x_max, scope)        -> explicit scope
          - {'bounds': (x0, x1), 'scope': ...}  -> dict form

        Used by MainWindow when the active sample or element changes —
        it rebuilds the visible band set from its bookkeeping store.

        Emits exclusionRegionsChanged exactly once at the end.
        """
        self._suppress_exclusion_signal = True
        try:
            self.clear_exclusion_regions()
            for entry in (regions or []):
                if isinstance(entry, dict):
                    lo, hi = entry.get('bounds', (None, None))
                    sc = entry.get('scope', 'element')
                else:
                    if len(entry) == 3:
                        lo, hi, sc = entry
                    else:
                        lo, hi = entry; sc = 'element'
                if lo is None or hi is None:
                    continue
                self.add_exclusion_region(lo, hi, scope=sc)
        finally:
            self._suppress_exclusion_signal = False
        self._emit_exclusion_changed()

    def get_exclusion_mask(self, x_array):
        """Boolean mask the same length as `x_array`.

        True  = keep this sample (NOT inside any exclusion band)
        False = exclude this sample (inside at least one band)

        Note: this mask is built from ALL visible bands regardless of
        scope. Per-element masking on the back-end is MainWindow's job.
        """
        x = np.asarray(x_array)
        mask = np.ones(len(x), dtype=bool)
        for lo, hi, _scope in self.get_exclusion_regions():
            mask &= ~((x >= lo) & (x <= hi))
        return mask

    def _on_region_edited(self, *_):
        self._emit_exclusion_changed()

    def _emit_exclusion_changed(self):
        if not self._suppress_exclusion_signal:
            try:
                self.exclusionRegionsChanged.emit()
            except Exception:
                _itk_log.exception("Handled exception in _emit_exclusion_changed")

    # ── Override clear() so exclusion bands + crosshair survive ──────────
    def clear(self):
        detached = list(self._excluded_regions)
        for region in detached:
            try:
                try:
                    region.sigRegionChangeFinished.disconnect(
                        self._on_region_edited)
                except Exception:
                    _itk_log.exception("Handled exception in clear")
                self.removeItem(region)
            except Exception:
                _itk_log.exception("Handled exception in clear")

        super().clear()

        try:
            if hasattr(self, 'vertical_line') and self.vertical_line is not None:
                self.addItem(self.vertical_line)
            if hasattr(self, 'horizontal_line') and self.horizontal_line is not None:
                self.addItem(self.horizontal_line)
        except Exception:
            _itk_log.exception("Handled exception in clear")

        self._suppress_exclusion_signal = True
        try:
            for region in detached:
                try:
                    self.addItem(region, ignoreBounds=True)
                    region.sigRegionChangeFinished.connect(
                        self._on_region_edited)
                except Exception:
                    _itk_log.exception("Handled exception in clear")
        finally:
            self._suppress_exclusion_signal = False

    # ── Wheel zoom ────────────────────────────────────────────────────────

    def wheelEvent(self, event):
        try:
            xr, yr = self.getPlotItem().getViewBox().viewRange()
            zf = 0.5 if event.angleDelta().y() > 0 else 2.0
            mp = self.getPlotItem().vb.mapSceneToView(event.position())
            mx, my = mp.x(), mp.y()
            pr = self.getPlotItem().vb.sceneBoundingRect()
            rx = (event.position().x() - pr.left()) / pr.width()
            ry = (event.position().y() - pr.top()) / pr.height()
            m = 0.1
            if rx >= 0 and rx <= 1 and ry > (1 - m):
                self.getPlotItem().setXRange(mx - (mx - xr[0]) * zf, mx + (xr[1] - mx) * zf, padding=0)
            elif ry >= 0 and ry <= 1 and rx < m:
                self.getPlotItem().setYRange(my - (my - yr[0]) * zf, my + (yr[1] - my) * zf, padding=0)
            event.accept()
        except Exception as e:
            _itk_log.exception("Handled exception in wheelEvent")
            _itk_log.error(f"Warning: wheel zoom error: {e}")

    def mouse_moved(self, pos):
        try:
            if self.sceneBoundingRect().contains(pos):
                mp = self.getPlotItem().vb.mapSceneToView(pos)
                self.vertical_line.setPos(mp.x()); self.horizontal_line.setPos(mp.y())
        except Exception:
            _itk_log.exception("Handled exception in mouse_moved")


class StyledPlotWidget(EnhancedPlotWidget):
    """IsotopeTrack-styled plot for non-time data (regressions, histograms).

    Same fonts, axes, legend and light/dark theming as the main time plot, but
    without the crosshair and the time-exclusion right-click entries.
    """

    look_kind = "calibration"

    def setup_interaction_features(self):
        """Mouse zoom only; no crosshair lines."""
        self.setMouseEnabled(x=True, y=True)
        vb = self.getPlotItem().getViewBox()
        vb.setMouseMode(vb.RectMode)
        self.vertical_line = None
        self.horizontal_line = None
        self._view_all_btn = add_view_all_button(
            self, lambda: self.getPlotItem().getViewBox().autoRange())

    def _install_exclusion_context_menu(self):
        """Time-exclusion bands do not apply to these plots."""
