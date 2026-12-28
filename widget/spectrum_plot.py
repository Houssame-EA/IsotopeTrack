"""The plot of a resolved mass spectrum, with the check of a peak."""
import logging

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QColor, QFont
from PySide6.QtWidgets import QPushButton

from tools.theme import theme
from widget.custom_plot_widget import CustomPlotItem
from widget.plot_look import Dressed
from widget.plot_settings import open_plot_settings
from widget.plot_tools import add_view_all_button, part_at, place_view_all_button

_itk_log = logging.getLogger("IsotopeTrack.widget.spectrum_plot")


class SpectrumPlotWidget(Dressed, pg.PlotWidget):
    """
    Resolved mass spectrum for the Spectrum view, styled like the signal plot.

    Choosing an isotope zooms onto its peak, shades the integration window
    (green) and the baseline windows (orange), and shows the peak check in a
    box in the top-right corner of the plot.

      Double-click             → Plot Settings, at what was clicked
      ⤢ button                 → full spectrum
      Right-click              → Zoom to isotope / Show full spectrum / Plot Settings…
    """

    open_sample = ""
    ZOOM_HALF_WIDTH = 0.5
    INFO_MAX_SPAN = 2.0
    Y_FLOOR = 1e-3
    look_kind = "time"
    title_kind = "spectrum"
    axis_names = {"left": ("Intensity", "ions / bin"), "bottom": ("m/z", None)}

    def __init__(self, parent=None):
        pi = CustomPlotItem()
        super().__init__(parent, plotItem=pi)
        pi.plot_widget = self
        self._curve = None
        self._sample_key = None
        self._masses = None
        self._y = None
        self._regions = []
        self._target = None
        self._full = False
        self._info_rows = []
        self._markers = []
        self._marker_items = []

        vb = pi.getViewBox()
        self._info = pg.TextItem(anchor=(1, 0))
        self._info.setParentItem(vb)
        self._info.setZValue(100)
        self._info.hide()
        self._message = pg.TextItem(anchor=(0.5, 0.5))
        self._message.setParentItem(vb)
        self._message.setZValue(100)
        self._message.hide()
        vb.sigResized.connect(self._place_overlays)
        vb.sigXRangeChanged.connect(self._update_info_visibility)

        self._zoom_action = QAction("Zoom to selected isotope", self)
        self._zoom_action.triggered.connect(self.zoom_to_isotope)
        self._full_action = QAction("Show full spectrum", self)
        self._full_action.triggered.connect(self.show_full_spectrum)
        first = vb.menu.actions()[0] if vb.menu.actions() else None
        vb.menu.insertAction(first, self._zoom_action)
        vb.menu.insertAction(first, self._full_action)
        vb.menu.insertSeparator(first)

        self._action_btn = QPushButton(self)
        self._action_btn.setCursor(Qt.PointingHandCursor)
        self._action_btn.hide()
        self._action_callback = None
        self._action_btn.clicked.connect(self._on_action)

        pi.hideButtons()
        pi.getAxis("left").enableAutoSIPrefix(False)
        self._begin_look()
        self.wear_look()
        self._view_all_btn = add_view_all_button(self, self.show_full_spectrum,
                                                 "View All (full spectrum)")

    def resizeEvent(self, event):
        """Move the View All button and the overlays with the plot."""
        super().resizeEvent(event)
        if getattr(self, '_info', None) is None:
            return
        place_view_all_button(self, self._view_all_btn)
        self._place_overlays()

    def names_now(self):
        """The open sample, for a title that changes with it."""
        return {"sample": self.open_sample}

    def wear_look(self):
        """Look as the user wants, also the line, the box and the message."""
        if self._curve is not None:
            self.set_usual(self._curve, pen=pg.mkPen(theme.palette.accent, width=1.5))
        super().wear_look()
        self._render_info()
        self._render_markers()
        self._message.setColor(QColor(theme.palette.text_secondary))
        self._style_action_button()

    def open_plot_settings(self):
        """Let the user change how the plot looks."""
        open_plot_settings(self)

    def mouseDoubleClickEvent(self, event):
        """Let the user change what is under the mouse."""
        event.accept()
        open_plot_settings(self, part_at(self, self.mapToScene(event.position().toPoint())))

    def set_units(self, units):
        """Show the unit of the intensity.

        Args:
            units (str): The unit.
        """
        self.setLabel("left", self.axis_names["left"][0], units)

    def _style_action_button(self):
        """Give the button under the message the theme's accent colour."""
        btn = getattr(self, '_action_btn', None)
        if btn is None:
            return
        p = theme.palette
        btn.setStyleSheet(
            f"QPushButton{{background:{p.accent};color:#ffffff;border:none;"
            f"border-radius:6px;padding:8px 18px;font-size:14px;font-weight:600;}}"
            f"QPushButton:hover{{background:{QColor(p.accent).lighter(115).name()};}}"
            f"QPushButton:pressed{{background:{QColor(p.accent).darker(115).name()};}}"
            f"QPushButton:disabled{{background:{p.text_secondary};}}")

    def _on_action(self):
        """Run the callback of the button under the message."""
        if self._action_callback is not None:
            self._action_callback()

    def set_spectrum(self, key, masses, intensity):
        """Show a spectrum; nothing is redrawn when the same one is shown again.

        Args:
            key: Any object that belongs to this spectrum alone.
            masses (np.ndarray): m/z of every point.
            intensity (np.ndarray): Intensity of every point.
        """
        self._message.hide()
        self._action_btn.hide()
        self._action_callback = None
        self.getPlotItem().showAxis('left')
        self.getPlotItem().showAxis('bottom')
        if key is self._sample_key and self._curve is not None:
            return
        if self._curve is not None:
            self.removeItem(self._curve)
        self._masses = np.asarray(masses, dtype=np.float64)
        self._y = np.maximum(np.asarray(intensity, dtype=np.float64), self.Y_FLOOR)
        self._curve = self.plot(self._masses, self._y, pen=pg.mkPen(theme.palette.accent, width=1.5),
                                antialias=True)
        self._curve.part = "Spectrum"
        self._dress(self._curve, self.look)
        self._sample_key = key

    def set_isotope(self, target, windows, rows, markers=None):
        """Mark the selected isotope and zoom onto its peak.

        Args:
            target (float | None): m/z of the isotope; None shows the full spectrum.
            windows (list): ``(lo, hi, kind)`` regions, kind is 'window' or 'baseline'.
            rows (list): ``(name, value, alert)`` rows of the peak check box. A
                row whose value is None is a section title; a row with an empty
                name is a centred verdict. ``alert`` is False, True or 'warn'.
            markers (list | None): ``(m/z, label, kind)`` vertical lines, kind is
                'expected' or 'interferer'.
        """
        p = theme.palette
        for region in self._regions:
            self.removeItem(region)
        self._regions = []
        for lo, hi, kind in windows or []:
            brush = QColor(p.success if kind == 'window' else p.warning)
            brush.setAlpha(60 if kind == 'window' else 45)
            region = pg.LinearRegionItem(values=(lo, hi), movable=False, brush=brush)
            for line in region.lines:
                line.setPen(pg.mkPen(None))
            region.setZValue(-10)
            self.addItem(region)
            self._regions.append(region)
        self._target = target
        self._info_rows = list(rows or [])
        self._markers = list(markers or [])
        self._render_info()
        self._render_markers()
        if target is None:
            self.show_full_spectrum()
        else:
            self.zoom_to_isotope()

    def zoom_to_isotope(self):
        """Zoom onto the selected isotope."""
        if self._target is None or self._masses is None:
            return
        self._full = False
        pi = self.getPlotItem()
        lo, hi = self._target - self.ZOOM_HALF_WIDTH, self._target + self.ZOOM_HALF_WIDTH
        near = (self._masses >= lo) & (self._masses <= hi)
        top = float(self._y[near].max()) if near.any() else 1.0
        pi.setXRange(lo, hi, padding=0)
        pi.setYRange(0, max(top, 1e-2) * 1.15, padding=0)
        self._update_info_visibility()

    def show_full_spectrum(self):
        """Show the whole mass range."""
        if self._masses is None:
            return
        self._full = True
        pi = self.getPlotItem()
        pi.setXRange(float(self._masses[0]), float(self._masses[-1]), padding=0.01)
        pi.setYRange(0, max(float(self._y.max()), 1e-2) * 1.05, padding=0)
        self._update_info_visibility()

    def show_message(self, text, action=None):
        """Clear the plot and show a message in its centre.

        Args:
            text (str): Message to show.
            action (tuple | None): ``(label, callback)`` for a button shown
                under the message, or None for no button.
        """
        for region in self._regions:
            self.removeItem(region)
        self._regions = []
        if self._curve is not None:
            self.removeItem(self._curve)
        self._curve = None
        self._sample_key = None
        self._masses = self._y = None
        self._target = None
        self._info_rows = []
        self._markers = []
        self._render_markers()
        self._info.hide()
        self.getPlotItem().setRange(xRange=(0, 1), yRange=(0, 1), padding=0)
        self.getPlotItem().hideAxis('left')
        self.getPlotItem().hideAxis('bottom')
        self._message.setTextWidth(620)
        self._message.setColor(QColor(theme.palette.text_secondary))
        self._message.setHtml(
            "<div style=\"font-family:'Times New Roman'; font-size:16pt;\" align=\"center\">"
            + text.replace("\n", "<br>") + "</div>")
        self._message.show()
        if action:
            label, callback = action
            self._action_btn.setText(label)
            self._action_btn.setEnabled(True)
            self._action_btn.adjustSize()
            self._action_callback = callback
            self._style_action_button()
            self._action_btn.show()
            self._action_btn.raise_()
        else:
            self._action_callback = None
            self._action_btn.hide()
        self._place_overlays()

    def _render_info(self):
        """Draw the peak check box from the stored rows."""
        if not self._info_rows:
            self._info.hide()
            return
        p = theme.palette
        cells = "".join(self._info_row_html(p, name, value, alert)
                        for name, value, alert in self._info_rows)
        self._info.setHtml(
            "<div style=\"font-family:'Times New Roman'; font-size:13pt;\">"
            f"<div style='color:{p.plot_fg}; font-weight:bold; font-size:14pt;'>Peak check</div>"
            f"<table cellspacing='0'>{cells}</table></div>")
        fill = QColor(p.plot_bg)
        fill.setAlpha(235)
        self._info.fill = pg.mkBrush(fill)
        self._info.border = pg.mkPen(p.border)
        self._info.update()
        self._update_info_visibility()
        self._place_overlays()

    def _update_info_visibility(self, *args):
        """Show the peak check box only while the view is zoomed onto the selected isotope."""
        visible = False
        if self._info_rows and self._target is not None:
            lo, hi = self.getPlotItem().getViewBox().viewRange()[0]
            visible = lo <= self._target <= hi and (hi - lo) <= self.INFO_MAX_SPAN
        self._info.setVisible(visible)

    @staticmethod
    def _alert_color(p, alert, default):
        """Return the colour of a value: danger, warning or the default."""
        if alert == 'warn':
            return p.warning
        return p.danger if alert else default

    def _info_row_html(self, p, name, value, alert):
        """Return one table row of the peak check box."""
        if value is None:
            return (f"<tr><td colspan='2' style='color:{p.plot_fg}; font-weight:bold;"
                    f" font-size:14pt; padding:10px 0 1px 0;'>{name}</td></tr>")
        if not name:
            color = self._alert_color(p, alert, p.success)
            return (f"<tr><td colspan='2' align='center' style='color:{color}; font-weight:bold;"
                    f" padding:6px 0 1px 0;'>{value}</td></tr>")
        return (f"<tr><td style='color:{p.text_secondary}; padding:1px 14px 1px 0;'>{name}</td>"
                f"<td align='right' style='color:{self._alert_color(p, alert, p.plot_fg)};"
                f" font-weight:bold;'>{value}</td></tr>")

    def _render_markers(self):
        """Draw the expected and interfering m/z as labelled vertical lines."""
        for item in self._marker_items:
            self.removeItem(item)
        self._marker_items = []
        p = theme.palette
        for mz, label, kind in self._markers:
            color = p.danger if kind == 'interferer' else p.plot_fg
            style = Qt.DashLine if kind == 'interferer' else Qt.DotLine
            line = pg.InfiniteLine(
                pos=mz, angle=90, movable=False, pen=pg.mkPen(color, width=1.6, style=style),
                label=label,
                labelOpts={'position': 0.55 if kind == 'interferer' else 0.75, 'color': color,
                           'rotateAxis': (1, 0), 'fill': pg.mkBrush(QColor(p.plot_bg)),
                           'anchors': [(1, 0.5), (1, 0.5)] if kind == 'interferer'
                           else [(0, 0.5), (0, 0.5)]})
            line.label.setFont(QFont('Times New Roman', 12, QFont.Bold))
            line.setZValue(20)
            self.addItem(line)
            self._marker_items.append(line)

    def _place_overlays(self, *args):
        """Keep the peak check box in the top-right corner and the message centred."""
        vb = self.getPlotItem().getViewBox()
        rect = vb.boundingRect()
        top = rect.top() + 10
        btn = getattr(self, '_view_all_btn', None)
        if btn is not None:
            below = vb.mapFromScene(self.mapToScene(0, btn.geometry().bottom() + 8)).y()
            top = max(top, below)
        self._info.setPos(rect.right() - 10, top)
        self._message.setPos(rect.center())
        btn = getattr(self, '_action_btn', None)
        if btn is not None and btn.isVisible():
            centre = self.mapFromScene(vb.mapToScene(rect.center()))
            text_h = self._message.boundingRect().height()
            btn.move(int(centre.x() - btn.width() / 2), int(centre.y() + text_h / 2 + 18))

