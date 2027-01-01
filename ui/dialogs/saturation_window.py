"""The window with the limits of the detector in a sample, and what happens to the particles above them."""
from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QCheckBox,
    QHBoxLayout,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from app.limit_history import instrument_of
from app.saturation import SOURCE_CURVE, SOURCE_MEASURED, SOURCE_NONE, SOURCE_TYPED
from calibration_methods.result_tiles import ResultTiles
from core.detection.saturation import merge_time_windows
from core.model import Isotope
from tools.theme import theme
from ui.dialogs.saturation_history import FONT, SaturationHistoryWindow, draw_axes, tiles_qss
from widget.page_window import PageWindow, button, label, make_card, set_up_table
from widget.windows import release_window

ABOUT = ("Dev new. Above its limit, the detector (ADC) counts an isotope too low. The limit goes up "
         "with the mass. How high it is comes from this sample, from the elements that have rarer isotopes.")

SOURCE_TEXT = {
    SOURCE_MEASURED: "measured here",
    SOURCE_CURVE: "mass curve",
    SOURCE_TYPED: "typed",
    SOURCE_NONE: "not found",
}
"""How each source of a limit is shown."""

LEGEND = {
    SOURCE_MEASURED: "measured in this sample",
    SOURCE_CURVE: "from the mass curve",
    SOURCE_TYPED: "typed",
}

ON_CURVE, BACK = "Put all points on the curve", "Back to the measured limits"
"""What the button below the plot does, before and after it was pressed."""

ISOTOPE, LIMIT, SOURCE, ABOVE = range(4)

MOST_NAMED = 7
"""Elements that are listed by name; more are only counted."""

BESIDE_MASS, BESIDE_LIMIT = 9.0, 0.07
"""Points closer than this, in u and as a part of the plot, share a name in the plot."""


def parse_limit(text):
    """The limit that a user typed.

    Args:
        text (str | None): Such as ``"1,500"``.

    Returns:
        float | None: None when it is not a number above zero.
    """
    text = (text or "").replace(",", "").replace(" ", "").strip()
    try:
        value = float(text)
    except ValueError:
        return None
    return value if 0 < value < float("inf") else None


def _superscript(name):
    return Isotope.named(name).superscript


class SaturationWindow(PageWindow):
    """The limits of the open sample, over the mass, and what to do with the particles above them.

    Nothing is changed before :meth:`keep`.

    Args:
        window (MainWindow): The window, with a sample open.
    """

    def __init__(self, window):
        super().__init__("Detector saturation", ABOUT, window)
        self.resize(1120, 860)
        self._filter, self.sample = window.saturation_filter, window.current_sample
        self._before = {**self._filter.overrides, **(self._filter.sample_overrides.get(self.sample) or {})}
        self.typed = dict(self._before)
        self._shapes_before = self._filter.shapes
        names = {*(window.sample_detected_peaks.get(self.sample) or {}),
                 *(window.saturation_filtered_peaks.get(self.sample) or {})}
        self.curve = self._filter.curve.curve(self.sample)
        self._why_not = self._filter.curve.why_not(self.sample)
        self.on_curve = self._filter.on_curve
        self._automatic = {name: self._look_up(name) for name in names}
        self._too_high = {name: self._particles_above(name) for name in names}
        self._names = sorted(names, key=lambda name: (not self._too_high[name], Isotope.named(name)))
        self.tiles = ResultTiles()
        self.page.addWidget(self.tiles)
        row = QHBoxLayout()
        row.setSpacing(10)
        left = QVBoxLayout()
        left.setSpacing(10)
        left.addWidget(self._limits_card(), 1)
        left.addWidget(self._choice_card())
        row.addLayout(left, 10)
        row.addWidget(self._plot_card(), 11)
        self.page.addLayout(row, 1)
        self.highlight = QCheckBox("Show them in the signal plot")
        self.highlight.setChecked(self._filter.highlight)
        self.everywhere = QCheckBox("Use the limits that I type for all samples")
        self.reset_button = button("Reset limits", self._reset, tip="Take every typed limit away")
        self.history_button = button("History…", self._open_history, tip="The limits of earlier sessions, and the fit "
                                     "of the curve from them")
        self.add_buttons([self.highlight, self.everywhere],
                         [self.history_button, self.reset_button, button("Cancel", self.reject),
                          button("Apply", self.accept, "primaryBtn")])
        self._show()

    def _open_history(self):
        """Open the history. A curve that is chosen there is shown here at once, and used with Apply."""
        dialog = SaturationHistoryWindow(self._filter.shapes, self, instrument_of(self.parent(), self.sample))
        dialog.exec()
        if dialog.shapes != self._filter.shapes:
            self._filter.shapes = dialog.shapes
            self.curve = self._filter.curve.curve(self.sample)
            self._why_not = self._filter.curve.why_not(self.sample)
            self.curve_button.setEnabled(self.curve is not None)
            self._look_again()
        release_window(dialog)

    def reject(self):
        """Close the window, with the curve that was used before."""
        if self._filter.shapes != self._shapes_before:
            self._filter.shapes = self._shapes_before
            self._filter.forget_events()
        super().reject()

    def _look_again(self):
        """Work out every limit again, and the particles above it."""
        self._automatic = {name: self._look_up(name) for name in self._names}
        self._too_high = {name: self._particles_above(name) for name in self._names}
        self._show()

    def _limits_card(self):
        card, inside = make_card("Limits in this sample")
        self.table = QTableWidget(len(self._names), 4)
        self.table.setHorizontalHeaderLabels(["Isotope", "Limit (counts)", "Limit from", "Saturated particles"])
        set_up_table(self.table, (90, 110, 130, 130), stretched=ABOVE, row_height=27)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked
                                   | QAbstractItemView.EditTrigger.EditKeyPressed)
        self.table.itemChanged.connect(self._edited)
        inside.addWidget(self.table)
        inside.addWidget(label("Double-click a limit to type your own. Clear it to go back.", "cardNote"))
        return card

    def _choice_card(self):
        card, inside = make_card("Particles above the limit")
        self.keep_them = QRadioButton("Keep what was measured, and mark them")
        self.leave_out = QRadioButton("Leave them out for all isotopes, with their time")
        self._choice = QButtonGroup(self)
        for choice in (self.keep_them, self.leave_out):
            self._choice.addButton(choice)
            inside.addWidget(choice)
        (self.leave_out if self._filter.remove else self.keep_them).setChecked(True)
        return card

    def _plot_card(self):
        card, inside = make_card("Limit over the mass")
        self.plot = pg.PlotWidget()
        self.plot.setMenuEnabled(False)
        self.legend = self.plot.addLegend(offset=(14, 8))
        inside.addWidget(self.plot, 1)
        self.note = label("", "cardNote", wrap=True)
        self.curve_button = button(ON_CURVE, self._change_curve,
                                   tip="Every isotope gets the limit of the curve at its mass, in all samples")
        self.curve_button.setEnabled(self.curve is not None)
        row = QHBoxLayout()
        row.addWidget(self.note, 1)
        row.addWidget(self.curve_button)
        inside.addLayout(row)
        return card

    def _about_curve(self):
        """What stands below the plot."""
        if self.curve is None:
            return self._why_not or "No element shows its limit in this sample, so there is no curve."
        if not self.on_curve:
            form = self.curve.form
            shape = (f"The shape of the curve comes from {form.sessions} sessions of the history ({form.day})."
                     if form.sessions else "The shape of the curve is always the same.")
            return (f"{shape} Its height is the middle one of {', '.join(self.curve.elements)} in this sample. "
                    f"It is right within about {100 * self.curve.error:.0f} %.")
        beside = {name: net / self.curve.limit(Isotope.named(name).mass) - 1 for name, net in self._measured().items()}
        if not beside:
            return "Every limit is on the curve."
        name = max(beside, key=lambda one: abs(beside[one]))
        return (f"Every limit is on the curve. The farthest was {Isotope.named(name).element}, measured "
                f"{100 * abs(beside[name]):.0f} % {'above' if beside[name] > 0 else 'below'} it.")

    def _change_curve(self):
        """Put every limit on the curve, or go back to those that were measured. Typed ones stay."""
        self.on_curve = not self.on_curve
        self._look_again()

    def _measured(self):
        """dict[str, float]: The limits that this sample shows, above the background."""
        found = {name: self._filter.measured.known(self.sample, Isotope.named(name).element) for name in self._names}
        return {name: one.limit_at(Isotope.named(name).mass) - (one.limit - one.net)
                for name, one in found.items() if one is not None}

    def _look_up(self, name):
        """The limit of an isotope when none is typed.

        Returns:
            tuple[float | None, str, float | None]: The limit, where it comes
            from, and the limit without the background.
        """
        isotope = Isotope.named(name)
        on_curve = self.on_curve and self.curve is not None
        found = None if on_curve else self._filter.measured.known(self.sample, isotope.element)
        if found is not None:
            whole = found.limit_at(isotope.mass)
            return whole, SOURCE_MEASURED, whole - (found.limit - found.net)
        if self.curve is not None:
            return (self._filter.curve.limit(self.curve, self.sample, name, on_curve), SOURCE_CURVE,
                    self.curve.limit(isotope.mass, "" if on_curve else isotope.element))
        return None, SOURCE_NONE, None

    def limit_of(self, name):
        """The limit of an isotope as the window shows it.

        Args:
            name (str): The isotope.

        Returns:
            tuple[float | None, str]: In counts per point, and where it comes from.
        """
        return (self.typed[name], SOURCE_TYPED) if name in self.typed else self._automatic[name][:2]

    def _particles_above(self, name):
        """The particles of an isotope above its limit, by their first and last point."""
        limit, _ = self.limit_of(name)
        if limit is None:
            return []
        return [(particle["left_idx"], particle["right_idx"])
                for particle in self._filter.particles_above(self.sample, name, limit)]

    def _events(self, names):
        """How many particles are above the limit of any of some isotopes; one with several counts once."""
        return len(merge_time_windows([event for name in names for event in self._too_high[name]]))

    def _show(self):
        self.table.blockSignals(True)
        for row, name in enumerate(self._names):
            limit, source = self.limit_of(name)
            count = len(self._too_high[name])
            whole = self._filter.count_of(self.sample, name)
            texts = (_superscript(name), "" if limit is None else f"{limit:,.0f}", SOURCE_TEXT[source],
                     f"{count:,}  ({100 * count / whole:.1f} %)" if count else "–" if limit is None else "0")
            for column, text in enumerate(texts):
                item = QTableWidgetItem(text)
                item.setData(Qt.ItemDataRole.UserRole, name)
                if column != LIMIT:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if column == SOURCE and source != SOURCE_MEASURED or column == ABOVE and not count:
                    item.setForeground(QColor(theme.palette.text_secondary))
                self.table.setItem(row, column, item)
        self.table.blockSignals(False)
        self._tell()
        self._draw()

    def _tell(self):
        self.curve_button.setText(BACK if self.on_curve else ON_CURVE)
        self.note.setText(self._about_curve())
        results = [(f"Saturated in {self.sample}", f"{self._events(self._names):,}", "particles")]
        if self.curve is not None:
            by_curve = [Isotope.named(name).element for name in self._names
                        if self._too_high[name] and self.limit_of(name)[1] == SOURCE_CURVE]
            by_curve = list(dict.fromkeys(by_curve))
            results += [("Saturated elements with the mass curve", f"{len(by_curve)}", self._listed(by_curve)),
                        ("Limit at mass 60", f"{self.curve.height:,.0f}", f"counts, from {self._listed(self.curve.elements)}")]
        self.tiles.show_results(results)

    @staticmethod
    def _listed(elements):
        return ", ".join(elements) if len(elements) <= MOST_NAMED else "elements"

    def _draw(self):
        p, plot = theme.palette, self.plot
        plot.clear()
        self.legend.clear()
        self.legend.setLabelTextColor(p.text_primary)
        self.legend.setLabelTextSize("11pt")
        draw_axes(plot, "Limit above the background (counts)", "Mass (u)")
        points = {source: [] for source in LEGEND}
        measured = self._measured() if self.on_curve else {}
        for name in self._names:
            limit, source = self.limit_of(name)
            if limit is not None and (self._too_high[name] or source != SOURCE_CURVE or name in measured):
                net = self._automatic[name][2] if source != SOURCE_TYPED else limit
                points[source].append((Isotope.named(name).mass, net, name))
        everything = [point for part in points.values() for point in part]
        if not everything:
            return
        masses = [mass for mass, _, _ in everything]
        if self.curve is not None:
            line = np.linspace(min(masses) * 0.95, max(masses) * 1.03, 200)
            plot.plot(line, [self.curve.limit(mass) for mass in line], pen=pg.mkPen(p.accent, width=2), antialias=True)
        if measured:
            item = plot.plot([Isotope.named(name).mass for name in measured], list(measured.values()), pen=None,
                             symbol="o", symbolSize=6, symbolBrush=p.text_secondary, symbolPen=None)
            self.legend.addItem(item, "measured, not used")
        for source, brush, pen in ((SOURCE_CURVE, p.bg_secondary, p.accent), (SOURCE_MEASURED, p.accent, p.accent),
                                   (SOURCE_TYPED, p.text_secondary, p.text_secondary)):
            if points[source]:
                item = plot.plot([mass for mass, _, _ in points[source]], [limit for _, limit, _ in points[source]], pen=None,
                                 symbol="o", symbolSize=10, symbolBrush=brush, symbolPen=pg.mkPen(pen, width=2))
                self.legend.addItem(item, LEGEND[source])
        self._name_points(everything)
        plot.autoRange(padding=0.08)

    def _name_points(self, points):
        """Write the names beside the points, first of those with the most particles above the limit."""
        limits = [limit for _, limit, _ in points]
        reach = max(max(limits) - min(limits), 1.0)
        named = []
        for mass, limit, name in sorted(points, key=lambda one: (-len(self._too_high[one[2]]), one[0])):
            below = self.curve is not None and limit < 0.98 * self.curve.limit(mass)
            if not self._too_high[name] or any(
                    abs(mass - other) < BESIDE_MASS and abs(limit - height) < BESIDE_LIMIT * reach and below == under
                    for other, height, under in named):
                continue
            named.append((mass, limit, below))
            text = pg.TextItem(_superscript(name), color=theme.palette.text_primary, anchor=(0.1, -0.15) if below else (0.9, 1.1))
            text.setFont(QFont(FONT, 13))
            text.setPos(mass, limit)
            self.plot.addItem(text)

    def _edited(self, item):
        if item.column() != LIMIT:
            return
        name, limit = item.data(Qt.ItemDataRole.UserRole), parse_limit(item.text())
        automatic = self._automatic[name][0]
        if limit is None or automatic is not None and round(limit) == round(automatic):
            self.typed.pop(name, None)
        else:
            self.typed[name] = limit
        self._too_high[name] = self._particles_above(name)
        self._show()

    def _reset(self):
        self.typed.clear()
        self._too_high = {name: self._particles_above(name) for name in self._names}
        self._show()

    def keep(self):
        """Give the filter what was typed and chosen."""
        linear, everywhere = self._filter, self.everywhere.isChecked()
        for name in {*self._before, *self.typed}:
            limit = self.typed.get(name)
            if limit == self._before.get(name) and not everywhere:
                continue
            if limit is None or everywhere:
                linear.overrides.pop(name, None)
            if everywhere and limit is not None:
                linear.overrides[name] = limit
                for other in list(linear.sample_overrides):
                    linear.set_limit(other, name, None)
            else:
                linear.set_limit(self.sample, name, limit)
        linear.remove, linear.highlight = self.leave_out.isChecked(), self.highlight.isChecked()
        linear.on_curve = self.on_curve
        linear.forget_events()
        linear.save_settings()

    def apply_theme(self, *_):
        """Use the colours of the current theme."""
        super().apply_theme()
        self.setStyleSheet(self.styleSheet() + tiles_qss(theme.palette))
        if hasattr(self, "reset_button"):
            self._show()
