"""The window that calculates limits of the detector from a light, a middle and a heavy isotope."""
from __future__ import annotations

import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from app.limit_history import TOFWERK, LimitHistory
from app.three_isotopes import (
    as_limits,
    calculate_for,
    choices,
    day_of,
    isotopes_in,
    measured_in,
)
from core.checks.three_isotopes import HEAVY, LIGHT, MIDDLE, PARTS
from core.model import Isotope
from tools.theme import theme
from widget.page_window import PageWindow, button, label, make_card, set_up_table

FONT = "Times New Roman"

RANGES = {LIGHT: "Light, up to 60 u", MIDDLE: "Middle, 60 to 140 u", HEAVY: "Heavy, above 140 u"}

ABOUT = ("Dev new, still in development. Particles above the limit of the detector (ADC) are counted too low. "
         "Three isotopes of this sample tell the limits of those that do not show their own.")


def _superscript(name):
    return Isotope.named(name).superscript


class _Tile(QFrame):
    """The isotope that stands for a part of the mass range."""

    def __init__(self, part, found, changed):
        super().__init__()
        self.setObjectName("limitTile")
        self.setProperty("found", bool(found))
        self._found = found
        inside = QVBoxLayout(self)
        inside.setContentsMargins(12, 8, 12, 9)
        inside.setSpacing(3)
        inside.addWidget(label(RANGES[part], "cardNote"))
        self.choice = QComboBox()
        for name in found:
            self.choice.addItem(_superscript(name), name)
        if not found:
            self.choice.addItem("None found")
            self.choice.setEnabled(False)
        inside.addWidget(self.choice)
        self.told = label("", "cardTitle" if found else "cardNote", wrap=True)
        inside.addWidget(self.told)
        self.choice.currentIndexChanged.connect(lambda _index: (self._tell(), changed()))
        self._tell()

    @property
    def isotope(self):
        """str | None: The chosen one."""
        return self.choice.currentData()

    def _tell(self):
        self.told.setText(f"✓  limit {self._found[self.isotope]:,.0f} counts" if self._found
                          else "No isotope shows its limit here, so none is calculated in this range.")


class ThreeIsotopesWindow(PageWindow):
    """Three isotopes, the limits that follow from them, and the history of the detector.

    Nothing is used before it is accepted.

    Args:
        window (MainWindow): The window; its open sample is shown.
        history (LimitHistory | None): Another history than that of the user.
    """

    def __init__(self, window, history=None):
        super().__init__("Limits from three isotopes", ABOUT, window)
        self.resize(1060, 840)
        self._window, self.history = window, history or LimitHistory()
        self.sample = window.current_sample
        self.here = day_of(window, self.sample)
        self.calculated = {}
        self._build_tiles()
        self._build_limits()
        self._build_history()
        self._show_limits()
        self._show_history()

    def _build_tiles(self):
        inside = self.add_card(f"1   Three isotopes of {self.sample}")
        row = QHBoxLayout()
        row.setSpacing(10)
        found = choices(self._window, self.sample)
        self.tiles = {part: _Tile(part, found[part], self._show_limits) for part in PARTS}
        for tile in self.tiles.values():
            row.addWidget(tile, 1)
        inside.addLayout(row)
        inside.addWidget(label("An isotope is offered when it shows its own limit: a rarer isotope of the element was "
                               "measured too, and some particles are above the limit.", "cardNote", wrap=True))

    def _build_limits(self):
        row = QHBoxLayout()
        row.setSpacing(10)
        card, inside = make_card("2   Limits in this sample")
        self.limits = QTableWidget(0, 3)
        self.limits.setHorizontalHeaderLabels(["Isotope", "Limit (counts)", "From"])
        set_up_table(self.limits, (85, 110, 200), stretched=2)
        self.limits.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        inside.addWidget(self.limits)
        row.addWidget(card, 1)
        card, inside = make_card("Limit over the mass")
        self.plot = pg.PlotWidget()
        self.plot.setMenuEnabled(False)
        inside.addWidget(self.plot)
        row.addWidget(card, 1)
        self.page.addLayout(row, 1)

    def _build_history(self):
        inside = self.add_card("3   History of the detector")
        self.days = QTableWidget(0, 7)
        self.days.setHorizontalHeaderLabels(["Day", "Instrument", "Dwell time", "Accumulations", LIGHT, MIDDLE, HEAVY])
        set_up_table(self.days, (170, 100, 100, 115, 150, 150, 150), stretched=0, row_height=28)
        self.days.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.days.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.days.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.days.setFixedHeight(36 + 28 * 4)
        inside.addWidget(self.days)
        inside.addWidget(label("Limits without the background. “Use these limits” adds the samples of this project. Nu and "
                               "TOFWERK, and very different dwell times, are never put together.", "cardNote", wrap=True))
        self.everywhere = QCheckBox("Also in the other samples, each with its own limits")
        self.everywhere.setChecked(True)
        self.forget_button = button("Remove the day", self._forget, tip="Take the chosen day out of the history")
        self.add_buttons([self.forget_button, self.everywhere],
                         [button("Cancel", self.reject), button("Use these limits", self.accept, "primaryBtn")])

    def _chosen(self):
        return [tile.isotope for tile in self.tiles.values() if tile.isotope]

    def _show_limits(self):
        window, sample = self._window, self.sample
        measured = window.saturation_filter.measured
        found = calculate_for(window, sample, self._chosen(), self.history)
        whole = as_limits(window, sample, found)
        nu = self.here is None or self.here.instrument != TOFWERK
        names = isotopes_in(window, sample)
        self.limits.setRowCount(len(names))
        for row, name in enumerate(names):
            isotope = Isotope.named(name)
            own = measured.known(sample, isotope.element)
            if own is not None:
                limit, source = own.limit_at(isotope.mass), f"measured here  (± {100 * own.error:.0f} %)"
            elif name in found:
                one = found[name]
                limit = whole[name]
                source = (f"{one.days} day{'s' if one.days > 1 else ''} of the history" if one.days
                          else "between the chosen isotopes") + f"  (± {100 * one.error:.0f} %)"
            else:
                limit, source = None, "not calculated" if nu else "not tested with TOFWERK, only measured or typed"
            texts = isotope.superscript, "–" if limit is None else f"{limit:,.0f}", source
            for column, text in enumerate(texts):
                item = QTableWidgetItem(text)
                if own is None and column:
                    item.setForeground(QColor(theme.palette.text_secondary))
                self.limits.setItem(row, column, item)
        self._draw(found)

    def _draw(self, found):
        p, plot = theme.palette, self.plot
        plot.clear()
        plot.setBackground(p.bg_secondary)
        for side, text in (("left", "Limit (counts)"), ("bottom", "Mass (u)")):
            axis = plot.getAxis(side)
            axis.setPen(p.text_primary)
            axis.setTextPen(p.text_primary)
            axis.setTickFont(QFont(FONT, 12))
            plot.setLabel(side, text, **{"font-family": FONT, "font-size": "13pt", "color": p.text_primary})
        measured, chosen = measured_in(self._window, self.sample), self._chosen()
        everything = {**{name: one.limit for name, one in found.items()}, **measured}
        points = sorted((Isotope.named(name).mass, limit) for name, limit in everything.items())
        if points:
            plot.plot(*map(list, zip(*points)), pen=pg.mkPen(p.accent, width=2))
        earlier = [] if self.here is None else [
            day for day in self.history.like(self.here.instrument, self.here.dwell) if day.key != self.here.key]
        if earlier:
            old = sorted((Isotope.named(name).mass, limit) for name, limit in earlier[0].limits.items())
            plot.plot(*map(list, zip(*old)), pen=pg.mkPen(p.text_muted, width=1.5, style=Qt.PenStyle.DashLine))
            note = pg.TextItem(earlier[0].day, color=p.text_muted, anchor=(0.5, -0.2))
            note.setFont(QFont(FONT, 11))
            note.setPos(*old[-1])
            plot.addItem(note)
        for names, brush in (([name for name in everything if name not in chosen], p.bg_secondary), (chosen, p.accent)):
            plot.plot([Isotope.named(name).mass for name in names], [everything[name] for name in names], pen=None,
                      symbol="o", symbolSize=11, symbolBrush=brush, symbolPen=pg.mkPen(p.accent, width=2))
        for name in chosen:
            text = pg.TextItem(_superscript(name), color=p.text_primary, anchor=(1.1, 1.1))
            text.setFont(QFont(FONT, 12))
            text.setPos(Isotope.named(name).mass, everything[name])
            plot.addItem(text)
        plot.autoRange(padding=0.14)

    def _show_history(self):
        here = self.here if self.here is not None and self.here.samples else None
        self._listed = ([here] if here else []) + [day for day in self.history.days if here is None or day.key != here.key]
        self.days.setRowCount(len(self._listed))
        for row, day in enumerate(self._listed):
            known = choices_of(day)
            texts = (day.day + ("   (this sample)" if day is here else ""), day.instrument, f"{day.dwell:.4g} ms",
                     str(day.accumulations or "–"), *(known[part] for part in PARTS))
            for column, text in enumerate(texts):
                self.days.setItem(row, column, QTableWidgetItem(text))
        self.forget_button.setEnabled(bool(self.history.days))

    def _forget(self):
        row = self.days.currentRow()
        if 0 <= row < len(self._listed):
            self.history.forget(self._listed[row].key)
            self._show_history()
            self._show_limits()

    def accept(self):
        """Keep the limits for the filter, and add the samples of the window to the history."""
        window, elements = self._window, {Isotope.named(name).element for name in self._chosen()}
        self.calculated = dict(window.saturation_filter.calculated)
        for sample in window.sample_detected_peaks if self.everywhere.isChecked() else [self.sample]:
            chosen = self._chosen() if sample == self.sample else self._like(sample, elements)
            self.calculated[sample] = as_limits(window, sample, calculate_for(window, sample, chosen, self.history))
        self.calculated = {sample: limits for sample, limits in self.calculated.items() if limits}
        days = [day_of(window, sample) for sample in window.sample_detected_peaks]
        self.history.remember([day for day in days if day is not None])
        super().accept()

    def _like(self, sample, elements):
        """The isotopes of another sample: the same elements where it shows them, or else its best ones."""
        chosen = []
        for found in choices(self._window, sample).values():
            same = [name for name in found if Isotope.named(name).element in elements]
            chosen += (same or list(found))[:1]
        return chosen

    def apply_theme(self, *_):
        """Use the colours of the current theme."""
        super().apply_theme()
        p = theme.palette
        self.setStyleSheet(self.styleSheet() + f"""
            QFrame#limitTile {{ background: {p.bg_primary}; border: 1px dashed {p.border}; border-radius: 8px; }}
            QFrame#limitTile[found="true"] {{ background: {p.accent_soft}; border: 1px solid {p.accent}; }}""")
        if hasattr(self, "days"):
            self._show_limits()


def choices_of(day):
    """What a day shows for each part of the mass range, as a text.

    Args:
        day (app.limit_history.Day): The day.

    Returns:
        dict[str, str]: By part, such as ``"²⁸Si  708"``; the isotope that most samples show.
    """
    found = {}
    for part, (begin, end) in PARTS.items():
        names = [name for name in day.limits if begin <= Isotope.named(name).mass < end]
        best = max(names, key=lambda name: sum(name in limits for limits in day.samples.values()), default=None)
        found[part] = "–" if best is None else f"{_superscript(best)}  {day.limits[best]:,.0f}"
    return found
