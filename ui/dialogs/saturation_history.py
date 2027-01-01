"""The window with the limits of all earlier sessions, and the fit of the mass curve from them."""
from __future__ import annotations

import csv
import logging
from datetime import date

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QMessageBox,
    QTableWidget,
    QTableWidgetItem,
)

from app.limit_history import INSTRUMENTS, history, most_used, shape_for
from calibration_methods.result_tiles import ResultTiles
from core.checks.curve_fit import fit_shape, hidden, summary, why_not
from core.checks.mass_curve import CurveShape, curve_through
from core.model import Isotope
from tools.theme import theme
from widget.modern_controls import check_icon
from widget.page_window import PageWindow, button, label, make_card, set_up_table

_itk_log = logging.getLogger("IsotopeTrack.ui.dialogs.saturation_history")

FONT = "Times New Roman"

ABOUT = ("Every sample that shows its own limits is added here by itself. "
         "The mass curve can be fitted again from the sessions with a tick.")

FIELDS = ("date", "project", "sample", "instrument", "dwell_ms", "element", "mass", "limit_above_background", "error",
          "particles")
"""What the CSV file has of each limit."""

COLUMNS = ("Fit", "Date", "Project", "Instrument", "Dwell time", "Samples", "Elements with a limit", "Height")
FIT, INSTRUMENT, HEIGHT = 0, 3, 7

KEY = Qt.ItemDataRole.UserRole

DATE_WIDTH = 0.2
"""Room for a date below the plot of the heights, as a part of its width. Those without room are left out."""

BESIDE_MASS, BESIDE_HEIGHT = 11.0, 0.075
"""Points closer than this, in u and as a part of the plot, share a name."""

FLAT = CurveShape(0.0, 0.0, {})
"""Used to show sessions of an instrument without a known curve: their limits over the middle one."""


def draw_axes(plot, left, bottom):
    """Give a plot the look of the figures.

    Args:
        plot (pg.PlotWidget): The plot.
        left (str): What goes up.
        bottom (str): What goes to the right.
    """
    p = theme.palette
    plot.setBackground(p.bg_secondary)
    for side, text in (("left", left), ("bottom", bottom)):
        axis = plot.getAxis(side)
        axis.setPen(p.text_primary)
        axis.setTextPen(p.text_primary)
        axis.setTickFont(QFont(FONT, 12))
        plot.setLabel(side, text, **{"font-family": FONT, "font-size": "13pt", "color": p.text_primary})


def tiles_qss(p):
    """str: The look of the cards with the results, in the colours of palette *p*."""
    return f"""
        QFrame#resultMain, QFrame#resultCard {{ background: {p.bg_secondary}; border: 1px solid {p.border_subtle};
            border-radius: 10px; }}
        QFrame#resultMain {{ border-left: 3px solid {p.accent}; }}
        QDialog#pageWindow QLabel#resultTitle {{ font-size: 11px; color: {p.text_secondary}; }}
        QDialog#pageWindow QLabel#resultValue {{ font-size: 20px; font-weight: 600; }}
        QDialog#pageWindow QFrame#resultMain QLabel#resultValue {{ font-size: 22px; color: {p.accent}; }}
        QDialog#pageWindow QLabel#resultUnit {{ font-size: 12px; color: {p.text_secondary}; padding-top: 5px; }}
    """


def _name(element, mass):
    return Isotope.named(f"{round(mass)}{element}").superscript


def _percent(part):
    return f"{100 * part:.1f} %"


def _arrow(before, after):
    """What a value was and is, once when nothing was fitted."""
    return after if before in (None, after) else f"{before} → {after}"


class SaturationHistoryWindow(PageWindow):
    """The limits of all sessions over the mass, and the curve that suits them.

    Attributes:
        shapes (dict[str, dict]): The shapes that the project uses, by
            instrument. Another one than at the start when the user chose it.
    """

    def __init__(self, shapes, parent=None, instrument=None, kept=None):
        """Show the sessions.

        Args:
            shapes (dict[str, dict]): The shapes that the project uses.
            parent (QWidget | None): The window that it is shown over.
            instrument (str | None): The one to show first; None for the one with the most sessions.
            kept (LimitHistory | None): The history; None for the one of the user.
        """
        super().__init__("Saturation history", ABOUT, parent)
        self.resize(1120, 880)
        self.setMinimumSize(860, 640)
        self.shapes, self._history, self.fit = dict(shapes), kept or history(), None
        self._days = self._history.days()
        there = [one for one in INSTRUMENTS if any(day.instrument == one for day in self._days)]
        self.instrument = instrument if instrument in there else most_used(self._days)
        self.tiles = ResultTiles()
        self.tiles.setToolTip("How good the curve is: one element of a sample is hidden, and worked out from the others")
        self.page.addWidget(self.tiles)
        self.page.addLayout(self._plots(), 6)
        self.page.addWidget(self._sessions_card(there), 5)
        self.fit_button = button("Fit from the ticked sessions", self._fit, tip="Work out the shape of the curve again")
        self.use_button = button("Use this fit", lambda: self._choose(self.fit.form), "primaryBtn",
                                 "In this project and in new ones. Other projects keep theirs.")
        self.back_button = button("Back to the curve of the app", lambda: self._choose(None),
                                  tip="In this project and in new ones. Other projects keep theirs.")
        self.export_button = button("Export…", self._export, tip="Save every limit as a CSV file")
        self.remove_button = button("Remove", self._remove, tip="Take the chosen sessions out of the history")
        self.add_buttons([self.export_button, self.remove_button, self.back_button],
                         [self.fit_button, self.use_button, button("Close", self.reject)])
        self._fill()
        self._show()

    @property
    def used(self):
        """CurveShape | None: The shape that the project uses now, None when none is known for the instrument."""
        return shape_for(self.shapes, self.instrument)

    def _plots(self):
        row = QHBoxLayout()
        row.setSpacing(10)
        self.over_mass, self.by_session = pg.PlotWidget(), pg.PlotWidget()
        self.titles = []
        for plot, title, stretch in ((self.over_mass, "Limits of the ticked sessions", 11),
                                     (self.by_session, "From session to session", 9)):
            plot.setMenuEnabled(False)
            plot.setMinimumHeight(180)
            card, inside = make_card()
            self.titles.append((title, label(title, "cardTitle")))
            inside.addWidget(self.titles[-1][1])
            inside.addWidget(plot, 1)
            row.addWidget(card, stretch)
        self.legend = self.over_mass.addLegend(offset=(14, 8))
        return row

    def _sessions_card(self, there):
        card, inside = make_card()
        row = QHBoxLayout()
        row.addWidget(label("Sessions", "cardTitle"))
        row.addStretch(1)
        self.chooser_label = label("Instrument in the plots and in the fit", "cardNote")
        self.chooser_label.setVisible(len(there) > 1)
        row.addWidget(self.chooser_label)
        self.chooser = QComboBox()
        for one in there:
            self.chooser.addItem(INSTRUMENTS[one], one)
        self.chooser.setCurrentIndex(self.chooser.findData(self.instrument))
        self.chooser.setVisible(len(there) > 1)
        self.chooser.setToolTip("The instruments are never put together in a fit")
        self.chooser.currentIndexChanged.connect(self._other_instrument)
        row.addWidget(self.chooser)
        inside.addLayout(row)
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        set_up_table(self.table, (44, 100, 170, 100, 90, 76, 300, 80), stretched=6, row_height=24)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.itemChanged.connect(self._ticked)
        self.table.itemSelectionChanged.connect(self._rows_chosen)
        inside.addWidget(self.table)
        self.note = label("", "cardNote", wrap=True)
        inside.addWidget(self.note)
        return card

    def _other_instrument(self, _):
        self.instrument, self.fit = self.chooser.currentData(), None
        self._fill()
        self._show()

    def _rows_chosen(self):
        """Show the instrument of the rows that were clicked, when it is another one."""
        chosen = self._chosen()
        instruments = {day.instrument for day in self._days if day.key in chosen}
        if len(instruments) == 1 and self.instrument not in instruments:
            self.chooser.setCurrentIndex(self.chooser.findData(instruments.pop()))
            self._choose_rows(chosen)
        self._say_state()

    def _choose_rows(self, keys):
        """Choose the rows of some sessions again, after the table was filled."""
        self.table.blockSignals(True)
        for row in range(self.table.rowCount()):
            if self.table.item(row, FIT).data(KEY) in keys:
                self.table.selectRow(row)
        self.table.blockSignals(False)

    def _here(self):
        """list[Day]: The sessions of the instrument that is shown."""
        return [day for day in self._days if day.instrument == self.instrument]

    def _for_fit(self):
        """list[Session]: What the ticked sessions have for a fit."""
        return [day.session() for day in self._here() if day.used]

    def _height(self, day, form):
        """The middle height of the curves of a session."""
        return float(np.median([curve_through(limits, day.dwell, form).height for limits in day.session().samples]))

    def _fill(self):
        """Show the sessions in the table again."""
        self.table.blockSignals(True)
        self.table.setRowCount(len(self._days))
        for row, day in enumerate(self._days):
            form = shape_for(self.shapes, day.instrument)
            texts = ("", day.date or "not known", day.project or "not known",
                     INSTRUMENTS.get(day.instrument, day.instrument), f"{day.dwell:.3f} ms", str(len(day.records)),
                     ", ".join(day.elements()), "–" if form is None else f"{self._height(day, form):,.0f}")
            for column, text in enumerate(texts):
                item = QTableWidgetItem(text)
                item.setData(KEY, day.key)
                item.setToolTip(text)
                if day.instrument != self.instrument:
                    item.setForeground(QColor(theme.palette.text_muted))
                if column == FIT:
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                    item.setCheckState(Qt.CheckState.Checked if day.used else Qt.CheckState.Unchecked)
                self.table.setItem(row, column, item)
        self.table.horizontalHeaderItem(HEIGHT).setToolTip("Limit at mass 60, in counts above the background")
        self.table.blockSignals(False)

    def _ticked(self, item):
        if item.column() != FIT:
            return
        self._history.use_day(item.data(KEY), item.checkState() == Qt.CheckState.Checked)
        self._days, self.fit = self._history.days(), None
        self._show()

    def _chosen(self):
        """set[str]: The keys of the sessions whose rows are chosen."""
        return {self.table.item(index.row(), FIT).data(KEY) for index in self.table.selectionModel().selectedRows()}

    def _say_state(self):
        self.export_button.setEnabled(bool(self._days))
        self.remove_button.setEnabled(bool(self._chosen()))
        self.fit_button.setEnabled(not why_not(self._for_fit()))
        self.use_button.setEnabled(self.fit is not None)
        self.back_button.setVisible(self.instrument in self.shapes)

    def _show(self):
        self._say_state()
        self._tell()
        self._draw()

    def _tell(self):
        """Write the numbers of the curve, and what can be done."""
        sessions, used, fit = self._for_fit(), self.used, self.fit
        form = fit.form if fit is not None else used
        results = []
        if form is not None and sessions:
            now = summary(hidden(sessions, used)) if used is not None else None
            new = fit.after if fit is not None else now
            if new is not None:
                results.append(("Middle error of a hidden element", _arrow(now and _percent(now[0]), _percent(new[0])),
                                f"95 % within {_percent(new[1])}"))
        if form is not None:
            for title, key in (("Slope", "slope"), ("Bend", "bend")):
                results.append((title, _arrow(used and f"{getattr(used, key):.3f}", f"{getattr(form, key):.3f}"),
                                f"± {fit.spreads[key]:.3f}" if fit is not None else ""))
            if form.beside:
                results.append(("Beside the curve", ",  ".join(
                    f"{element} × {table[0][1]:.2f}" for element, table in form.beside.items()), ""))
        self.tiles.show_results(results)
        self.note.setText(self._about(sessions))

    def _about(self, sessions):
        """What stands below the table."""
        if not self._days:
            return "No session yet. Open a project with large particles, its limits are added here."
        if self.fit is not None:
            before, after = self.fit.before, self.fit.after
            if before is not None and after[0] >= before[0]:
                return (f"The new fit is not better than the curve that is used now: hidden elements are "
                        f"{_percent(after[0])} off, and {_percent(before[0])} now.")
            return ("The new fit was tested on sessions that were left out of it. Only this project and new ones use it; "
                    "other projects keep their curve.")
        lacking = why_not(sessions)
        if lacking:
            return lacking
        used = self.used
        now = ("No curve is known for this instrument yet." if used is None else "This project uses the curve of the app."
               if not used.sessions else f"This project uses the fit of {used.sessions} sessions from {used.day}.")
        return f"{now} Take a tick away to leave a session out of the fit."

    def _draw(self):
        """Draw the limits over the mass, and the heights."""
        for title, shown in self.titles:
            shown.setText(f"{title}, {INSTRUMENTS[self.instrument]}")
        for plot in (self.over_mass, self.by_session):
            plot.clear()
        form = self.fit.form if self.fit is not None else self.used
        level = "height" if form is not None else "middle limit"
        draw_axes(self.over_mass, f"Limit ÷ {level}", "Mass (u)")
        draw_axes(self.by_session, "Height at mass 60 (counts)" if form is not None else "Middle limit (counts)", "")
        self._draw_heights([day for day in reversed(self._here()) if day.used], form or FLAT)
        self._draw_limits(form)

    def _draw_limits(self, form):
        p, spots, heights = theme.palette, [], self.fit.heights if self.fit is not None else {}
        for day in self._here():
            if not day.used:
                continue
            height = heights.get(day.key) or self._height(day, form or FLAT)
            for element, (mass, limit, _) in day.session().middle().items():
                spots.append((mass, limit / height, element, f"{_name(element, mass)}  {limit:,.0f} counts\n"
                                                             f"{day.project} {day.date}, {day.dwell:.3f} ms"))
        self.legend.clear()
        self.legend.setLabelTextColor(p.text_primary)
        self.legend.setLabelTextSize("10pt")
        if not spots:
            return
        masses = [spot[0] for spot in spots]
        line = np.linspace(max(min(masses) - 3, 6), max(masses) + 7, 200)
        for shape, color, style, title in (
                (self.used, p.text_secondary if self.fit is not None else p.accent, Qt.PenStyle.SolidLine, "used now"),
                (self.fit and self.fit.form, p.accent, Qt.PenStyle.DashLine, "new fit")):
            if shape is not None:
                self.legend.addItem(self.over_mass.plot(line, [shape.at(mass) for mass in line], antialias=True,
                                                        pen=pg.mkPen(color, width=2, style=style)), title)
        points = self._points(self.over_mass, [(mass, high, tip) for mass, high, _, tip in spots], 8)
        self.legend.addItem(points, "measured, one point per session")
        self._name_elements(spots, form)
        self.over_mass.autoRange(padding=0.12)

    @staticmethod
    def _points(plot, spots, size):
        p = theme.palette
        points = pg.ScatterPlotItem(size=size, brush=pg.mkBrush(p.accent), pen=pg.mkPen(p.bg_secondary, width=1),
                                    hoverable=True, tip=lambda x, y, data: data)
        points.addPoints([{"pos": (x, y), "data": tip} for x, y, tip in spots])
        plot.addItem(points)
        return points

    def _name_elements(self, spots, form):
        """Write the elements beside their points, first of those that are far from the curve."""
        reach = max(max(spot[1] for spot in spots) - min(spot[1] for spot in spots), 0.1)
        places = {}
        for mass, high, element, _ in spots:
            places.setdefault(element, (mass, []))[1].append(high)
        away = {element: np.median(heights) / form.at(mass) - 1 if form is not None else 0.0
                for element, (mass, heights) in places.items()}
        named = []
        for element, (mass, heights) in sorted(places.items(), key=lambda one: -abs(away[one[0]])):
            below = away[element] < -0.04
            end = min(heights) if below else max(heights)
            if any(abs(mass - other) < BESIDE_MASS and abs(end - high) < BESIDE_HEIGHT * reach and below == under
                   for other, high, under in named):
                continue
            named.append((mass, end, below))
            self._write(self.over_mass, _name(element, mass), mass, end, (0.5, -0.15) if below else (0.5, 1.15), 13)

    @staticmethod
    def _write(plot, text, x, y, anchor, size):
        item = pg.TextItem(text, color=theme.palette.text_primary, anchor=anchor)
        item.setFont(QFont(FONT, size))
        item.setPos(x, y)
        plot.addItem(item)

    def _draw_heights(self, days, form):
        """Draw the height of each session, from the oldest; those with the same dwell time are joined."""
        axis = self.by_session.getAxis("bottom")
        axis.setTicks([[]])
        if not days:
            return
        heights = [self._height(day, form) for day in days]
        rows = {}
        for place, day in enumerate(days):
            rows.setdefault(f"{day.dwell:.2g}", []).append(place)
        for places in rows.values():
            self.by_session.plot(places, [heights[place] for place in places], antialias=True,
                                 pen=pg.mkPen(theme.palette.text_muted, width=1.5))
        self._points(self.by_session, [
            (place, height, f"{day.project} {day.date}\n{height:,.0f} counts, {day.dwell:.3f} ms, {len(day.records)} samples")
            for place, (day, height) in enumerate(zip(days, heights))], 10)
        if len(rows) > 1:
            for dwell, places in rows.items():
                self._write(self.by_session, f"{dwell} ms", places[-1], heights[places[-1]], (0.5, 1.25), 12)
        dates = {}
        for place, day in enumerate(days):
            dates.setdefault(day.date, []).append(place)
        ticks = []
        for when, places in dates.items():
            middle = float(np.mean(places))
            if not ticks or middle - ticks[-1][0] >= DATE_WIDTH * len(days):
                ticks.append((middle, when[2:]))
        axis.setTicks([ticks])
        self.by_session.setXRange(-0.5, len(days) - 0.5)
        self.by_session.setYRange(0, max(heights) * 1.15)

    def _fit(self):
        """Fit the ticked sessions, still without using it."""
        self.fit = fit_shape(self._for_fit(), self.instrument, self.used, date.today().isoformat())
        self._show()

    def _choose(self, form):
        """Use a shape in this project and in new ones, and close the window.

        Args:
            form (CurveShape | None): The shape; None for the one of the app.
        """
        self.shapes.pop(self.instrument, None)
        if form is not None:
            self.shapes[self.instrument] = form.as_dict()
        self._history.choose(self.instrument, form)
        self.accept()

    def _remove(self):
        """Take the chosen sessions out, after asking."""
        keys = self._chosen()
        what = "this session" if len(keys) == 1 else f"these {len(keys)} sessions"
        answer = QMessageBox.question(self, "Remove Sessions", f"Remove {what} from the history?\n\nWhen the project is "
                                      "opened again, its limits are added again. To keep a session out of the fit, "
                                      "take its tick away instead.")
        if answer == QMessageBox.StandardButton.Yes:
            self._history.remove(keys)
            self._days, self.fit = self._history.days(), None
            self._fill()
            self._show()

    def _export(self):
        """Save every limit of the history as a CSV file."""
        path, _ = QFileDialog.getSaveFileName(self, "Export Saturation History", "saturation_history.csv",
                                              "CSV files (*.csv)")
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8") as file:
                writer = csv.writer(file)
                writer.writerow(FIELDS)
                writer.writerows(
                    (record["date"], record["project"], record["sample"], INSTRUMENTS.get(day.instrument, day.instrument),
                     record["dwell"], element, one["mass"], one["limit"], one["error"], one["particles"])
                    for day in self._days for record in day.records for element, one in record["limits"].items())
        except OSError as error:
            _itk_log.exception("Could not export the saturation history")
            QMessageBox.critical(self, "Export Error", f"The file could not be written:\n{error}")

    def apply_theme(self, *_):
        """Use the colours of the current theme, also in the plots."""
        super().apply_theme()
        p, tick = theme.palette, check_icon("#ffffff")
        self.setStyleSheet(self.styleSheet() + tiles_qss(p) + f"""
            QTableWidget::indicator {{ width: 14px; height: 14px; border-radius: 4px; border: 1px solid {p.text_muted};
                background: {p.bg_secondary}; }}
            QTableWidget::indicator:checked {{ background: {p.accent}; border-color: {p.accent}; image: url({tick}); }}
        """)
        if hasattr(self, "use_button"):
            self._fill()
            self._draw()
