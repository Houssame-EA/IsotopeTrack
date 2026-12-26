"""The mass-bias setup as a settings section: reference, standards and the samples it corrects.

Shows, for every sample, which reference it uses (spike, standards around it,
one standard, typed value), the measured reference ratio and the factor K of
the node's ratio, and lets the user leave samples out. See
:mod:`results.mass_bias` for the rule.
"""

from __future__ import annotations

import math

import pandas as pd
import pyqtgraph as pg
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from results import mass_bias as mb
from results.figures.base.axes import show_grid
from results.figures.base.export import copy_figure_to_clipboard, export_plots
from results.figures.base.fonts import font_of
from results.figures.base.plot_canvas import EnhancedGraphicsLayoutWidget
from results.figures.base.typed_texts import show_axis_labels
from results.utils_sort import sort_isotopes_by_mass
from widget.plot_text import write_axis_name

TEXT_SIZE = 10
"""Size of the texts of the plot until the user chooses another, in points."""

METHODS = {"none": "None", "exponential": "Exponential law (Russell et al., 1978)"}
"""Corrections offered."""

COLUMNS = ("", "Sample", "Reference used", "Measured", "K")
"""Columns of the sample table."""


def indicator_qss(p) -> str:
    """Tick boxes drawn inside the table and the list, in the theme's colours.

    Without it, macOS draws them only on the row under the pointer once the
    app's style sheet styles the rows.
    """
    return f"""
        QTableWidget::indicator, QListWidget::indicator {{
            width: 14px;
            height: 14px;
            border-radius: 3px;
        }}
        QTableWidget::indicator:unchecked, QListWidget::indicator:unchecked {{
            border: 1px solid {p.border};
            background-color: {p.bg_tertiary};
        }}
        QTableWidget::indicator:checked, QListWidget::indicator:checked {{
            border: 1px solid {p.accent};
            background-color: {p.accent};
        }}
        QTableWidget::indicator:disabled, QListWidget::indicator:disabled {{
            border: 1px solid {p.border};
            background-color: transparent;
        }}
    """


def gather(samples, mean_signals=None, windows=()) -> tuple[dict, dict]:
    """Mean signals and analysis times of *samples*, from the canvas data and the open windows.

    A sample renamed by a Particle Filter or a Batch Windows node is also
    looked up under its earlier names.

    Args:
        samples: Sample names as the particles carry them.
        mean_signals: The canvas ``mean_signal`` entry, ``{sample: {label: mean}}``.
        windows: Main windows, each with ``sample_mean_signal`` and
            ``sample_analysis_dates``.

    Returns:
        ``(means, times)``, both keyed by the names in *samples*.
    """
    from utils.signal_stats import _BATCH_SUFFIX_RE, _FILT_SUFFIX_RE
    means, times = {}, {}
    for name in samples:
        base = _FILT_SUFFIX_RE.sub("", str(name))
        candidates = list(dict.fromkeys((str(name), base, _BATCH_SUFFIX_RE.sub("", base))))
        sources = [mean_signals or {}] + [getattr(w, "sample_mean_signal", None) or {}
                                          for w in windows]
        for source in sources:
            found = next((source[c] for c in candidates if source.get(c)), None)
            if found:
                means[name] = found
                break
        for w in windows:
            dates = getattr(w, "sample_analysis_dates", None) or {}
            found = next((dates[c] for c in candidates if dates.get(c)), None)
            if found:
                times[name] = found
                break
    return means, times


MARKERS = {"spike": ("o", "accent"), "standard": ("s", "warning"),
           "between": ("t", "success"), "nearest": ("t", "success"),
           "standards": ("t", "success"), "typed": ("d", "text_secondary")}
"""Symbol and palette colour of each kind of reference in the plot."""

GLYPHS = {"o": "●", "s": "■", "t": "▼", "d": "◆"}
"""Text glyph of each plot symbol, for the key under the plot."""

KIND_NAMES = {"spike": "spike", "standard": "standard", "between": "from standards",
              "nearest": "from standards", "standards": "from standards", "typed": "typed"}
"""Legend name of each kind of reference."""


def mode_draws(setup: dict) -> bool:
    """Whether any sample has a measured reference to plot."""
    return any((e or {}).get("measured") is not None
               for e in (setup.get("resolved") or {}).values())


class FactorAxis(pg.AxisItem):
    """Right-hand axis that reads a measured reference ratio as the factor K it gives."""

    def __init__(self, to_factor, **kw):
        super().__init__("right", **kw)
        self._to_factor = to_factor

    def tickStrings(self, values, scale, spacing):
        """Write each tick as K instead of the measured ratio."""
        out = []
        for v in values:
            k = self._to_factor(v * scale)
            out.append(f"{k:.4f}" if k is not None and math.isfinite(k) else "")
        return out


class ReferencePlot(EnhancedGraphicsLayoutWidget):
    """Every sample's measured reference ratio, with the certified and the mean value.

    It is the app's figure widget: double-click an axis or the background to
    edit them, as in the other figures. Those edits are kept in :attr:`config`,
    saved with the setup, and not in the node's own figure.

    The left axis is the measured ratio, the right axis the factor K it gives
    for the node's ratio. Samples are in run order when their analysis times
    are known. The view is zoomed on the samples, so the certified line shows
    only when it is close to them; its value is always in the key.
    """

    configuration_changed = Signal()
    """The user changed :attr:`config`, and the plot has to be drawn again."""

    def __init__(self, config=None, parent=None):
        self.key_text = ""
        self.config = dict(config or {})
        self._setup = {}
        self._ratio = ("", "")
        self._factor_axis = FactorAxis(self._factor)
        super().__init__(parent)
        self.item = self.addPlot(axisItems={"right": self._factor_axis})
        self.setMinimumHeight(260)
        self.item.showAxis("right")
        self.item.setMenuEnabled(False)
        self.item.setMouseEnabled(x=False, y=False)
        self.item.hideButtons()

    def _owner_node(self):
        """Keep inline edits in this figure's own settings."""
        return self

    def getPlotItem(self):
        """The one plot of the figure, for the shared editors and exporters."""
        return self.item

    def _factor(self, measured):
        num, den = self._ratio
        if not (num and den) or measured is None or measured <= 0:
            return None
        return mb.factor(self._setup, num, den, measured)

    def show_setup(self, setup: dict, samples, times, ratio, palette):
        """Draw the samples of *setup* in the colours of *palette*."""
        self._setup, self._ratio = setup, ratio
        item = self.item
        item.clear()
        self.setBackground(self.config.get("bg_color") or palette.bg_secondary)
        order = sorted(range(len(samples)),
                       key=lambda i: (mb.seconds(times.get(samples[i])) is None,
                                      mb.seconds(times.get(samples[i])) or 0, i))
        skip = set(setup.get("skip") or [])
        used = []
        keys = {}
        for kind, (symbol, colour) in MARKERS.items():
            xs, ys = [], []
            for x, i in enumerate(order):
                entry = (setup.get("resolved") or {}).get(samples[i]) or {}
                if entry.get("kind") == kind and entry.get("measured") is not None:
                    xs.append(x)
                    ys.append(float(entry["measured"]))
                    if samples[i] not in skip:
                        used.append(float(entry["measured"]))
            if xs:
                keys.setdefault(KIND_NAMES[kind], (GLYPHS[symbol], getattr(palette, colour)))
                item.plot(xs, ys, pen=None, symbol=symbol, symbolSize=8,
                          symbolBrush=pg.mkBrush(getattr(palette, colour)),
                          symbolPen=pg.mkPen(palette.bg_secondary))
        parts = [f'<span style="color:{c}">{g}</span> {n}' for n, (g, c) in keys.items()]
        certified = float(setup.get("certified") or 0)
        if certified > 0:
            item.addItem(pg.InfiniteLine(certified, angle=0,
                                         pen=pg.mkPen(palette.text_secondary, style=Qt.DashLine)))
            parts.append(f'<span style="color:{palette.text_secondary}">- - -</span> '
                         f'certified {certified:.5g}')
        if used:
            mean = sum(used) / len(used)
            item.addItem(pg.InfiniteLine(mean, angle=0, pen=pg.mkPen(palette.accent, width=1.5)))
            k = self._factor(mean)
            parts.append(f'<span style="color:{palette.accent}">———</span> mean measured '
                         f'{mean:.5g}' + (f", K {k:.4f}" if k else ""))
        self.key_text = "&nbsp;&nbsp;&nbsp;".join(parts)
        labels = [(x, samples[i]) for x, i in enumerate(order)]
        step = max(1, math.ceil(len(labels) / 5))
        item.getAxis("bottom").setTicks([labels[::step]])
        num, den = self._ratio
        ref = f"{setup.get('ref_num', '')}/{setup.get('ref_den', '')}"
        style = font_of({"font_family": self.font().family(), "font_size": TEXT_SIZE,
                         "font_color": palette.text_primary, **self.config})
        show_axis_labels(item, self.config, "combined:reference",
                         "sample, in run order" if times else "sample", f"measured {ref}", style=style)
        write_axis_name(item, "right", f"K for {num}/{den}" if num and den else "K", style)
        for side in ("left", "bottom", "right"):
            axis = item.getAxis(side)
            axis.setPen(pg.mkPen(palette.text_secondary))
            axis.setTextPen(style.color)
            axis.setStyle(tickFont=style.font())
        show_grid(item, self.config)
        values = [float(e["measured"]) for e in (setup.get("resolved") or {}).values()
                  if (e or {}).get("measured") is not None]
        if values:
            lo, hi = min(values), max(values)
            pad = max((hi - lo) * 0.15, abs(hi) * 0.002)
            item.setXRange(-0.5, len(order) - 0.5, padding=0)
            item.setYRange(lo - pad, hi + pad, padding=0)

    def table(self, setup: dict, samples) -> list[dict]:
        """The plotted values as rows, for the CSV export."""
        num, den = self._ratio
        rows = []
        for name in samples:
            entry = (setup.get("resolved") or {}).get(name) or {}
            measured = entry.get("measured")
            k = self._factor(measured) if measured is not None else None
            rows.append({"sample": name, "reference used": entry.get("text", ""),
                         "measured": measured, f"K {num}/{den}": k,
                         "corrected": name not in set(setup.get("skip") or [])})
        return rows


class MassBiasSetupWidget(QWidget):
    """Edit a mass-bias setup and see what it does to every sample.

    Args:
        setup: The setup to start from (see :func:`results.mass_bias.setup_of`).
        isotopes: Isotope labels the reference pair can be chosen from.
        samples: Sample (replicate) names, in the order to list them.
        groups: ``{group: members}`` for samples pooled into one plotted sample.
        means: ``{sample: {label: mean signal}}``.
        times: ``{sample: analysis time}``.
        ratio: ``(numerator, denominator)`` of the ratio the factor K is shown for.
    """

    changed = Signal()

    def __init__(self, setup: dict, isotopes, samples, groups=None, means=None, times=None,
                 ratio=("", ""), parent=None):
        super().__init__(parent)
        self._setup = mb.setup_of({"mass_bias": setup})
        self._samples = list(samples)
        self._groups = dict(groups or {})
        self._means = dict(means or {})
        self._times = dict(times or {})
        self._ratio = ratio
        self._skip = set(self._setup.get("skip") or [])
        self._building = True
        self._build(sort_isotopes_by_mass(
            set(isotopes) | {self._setup["ref_num"], self._setup["ref_den"]} - {""}))
        self._building = False
        self._apply_theme()
        from tools.theme import theme
        disconnect = theme.connect_theme(lambda _name: self._apply_theme())
        self.destroyed.connect(lambda *_: disconnect())
        self._refresh()

    def _apply_theme(self):
        """Draw the tick boxes, and the plot, in the current theme."""
        from tools.theme import theme
        self.setStyleSheet(indicator_qss(theme.palette))
        if not self._building and hasattr(self, "plot"):
            self._draw_again()

    def _build(self, isotopes):
        """Lay out the reference fields above the sample table."""
        outer = QVBoxLayout(self)
        form = QFormLayout()
        self.method = QComboBox()
        for key, label in METHODS.items():
            self.method.addItem(label, key)
        self.method.setCurrentIndex(max(0, self.method.findData(self._setup["method"])))
        form.addRow("Correction", self.method)

        self.mode = QComboBox()
        for key, label in mb.MODES.items():
            self.mode.addItem(label, key)
        self.mode.setCurrentIndex(max(0, self.mode.findData(self._setup["mode"])))
        form.addRow("Reference from", self.mode)

        pair = QHBoxLayout()
        self.ref_num, self.ref_den = QComboBox(), QComboBox()
        for box, value in ((self.ref_num, self._setup["ref_num"]),
                           (self.ref_den, self._setup["ref_den"])):
            box.setEditable(True)
            box.addItems(isotopes)
            box.setCurrentText(value)
            pair.addWidget(box, 1)
        pair.insertWidget(1, QLabel("/"))
        form.addRow("Reference pair", pair)

        self.certified = QDoubleSpinBox()
        self.certified.setRange(0.0, 1e6)
        self.certified.setDecimals(6)
        self.certified.setValue(float(self._setup["certified"] or 0))
        form.addRow("Certified ratio", self.certified)

        self.typed = QDoubleSpinBox()
        self.typed.setRange(0.0, 1e6)
        self.typed.setDecimals(6)
        self.typed.setValue(float(self._setup["typed"] or 0))
        self._typed_label = QLabel("Measured value")
        form.addRow(self._typed_label, self.typed)

        self.standards = QListWidget()
        self.standards.setMaximumHeight(110)
        chosen = set(self._setup.get("standards") or [])
        for name in self._samples:
            item = QListWidgetItem(name)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if name in chosen else Qt.Unchecked)
            self.standards.addItem(item)
        self._standards_label = QLabel("Standards")
        form.addRow(self._standards_label, self.standards)
        outer.addLayout(form)

        head = QHBoxLayout()
        title = QLabel("Samples to correct")
        font = title.font()
        font.setBold(True)
        title.setFont(font)
        head.addWidget(title)
        head.addStretch()
        for text, on in (("All", True), ("None", False)):
            button = QPushButton(text)
            button.setFlat(True)
            button.clicked.connect(lambda _=False, v=on: self._tick_all(v))
            head.addWidget(button)
        outer.addLayout(head)

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.setMinimumHeight(150)
        self.table.setMaximumHeight(240)
        outer.addWidget(self.table)

        self.plot = ReferencePlot(self._setup.get("plot"))
        self.plot.configuration_changed.connect(self._draw_again)
        outer.addWidget(self.plot, 1)
        bottom = QHBoxLayout()
        self.key = QLabel()
        self.key.setTextFormat(Qt.RichText)
        self.key.setWordWrap(True)
        bottom.addWidget(self.key, 1)
        self._figure_buttons = []
        for text, slot in (("Copy", self._copy_figure), ("Export figure", self._export_figure)):
            button = QPushButton(text)
            button.clicked.connect(slot)
            bottom.addWidget(button)
            self._figure_buttons.append(button)
        outer.addLayout(bottom)

        self.note = QLabel()
        self.note.setWordWrap(True)
        outer.addWidget(self.note)

        for box in (self.method, self.mode):
            box.currentIndexChanged.connect(self._refresh)
        for box in (self.ref_num, self.ref_den):
            box.currentTextChanged.connect(self._refresh)
        for spin in (self.certified, self.typed):
            spin.valueChanged.connect(self._refresh)
        self.standards.itemChanged.connect(self._refresh)
        self.table.itemChanged.connect(self._on_tick)

    def _tick_all(self, on: bool):
        """Tick or untick every sample that can be corrected."""
        self._skip = set() if on else set(self._samples)
        self._refresh()

    def _export_figure(self):
        """Export the figure, or its values as CSV, with the app's export dialog."""
        export_plots(self.plot, self, "mass_bias_reference",
                     pd.DataFrame(self.plot.table(self.setup(), self._samples)))

    def _copy_figure(self):
        """Copy the figure to the clipboard."""
        copy_figure_to_clipboard(self.plot)

    def _draw_again(self):
        """Draw the plot once a sample is ticked in or out, or its look has changed."""
        self._draw(self.setup(), self.method.currentData() == "exponential")

    def _on_tick(self, item):
        """Follow a sample ticked in or out of the correction."""
        if self._building or item.column() != 0:
            return
        name = self.table.item(item.row(), 1).text()
        if item.checkState() == Qt.Checked:
            self._skip.discard(name)
        else:
            self._skip.add(name)
        self._draw_again()
        self.changed.emit()

    def setup(self) -> dict:
        """The setup as edited, with every sample's reference resolved."""
        out = dict(self._setup)
        out.update({
            "method": self.method.currentData(),
            "mode": self.mode.currentData(),
            "ref_num": self.ref_num.currentText().strip(),
            "ref_den": self.ref_den.currentText().strip(),
            "certified": self.certified.value(),
            "typed": self.typed.value(),
            "standards": [self.standards.item(i).text() for i in range(self.standards.count())
                          if self.standards.item(i).checkState() == Qt.Checked],
            "skip": sorted(self._skip),
            "groups": {g: list(m) for g, m in self._groups.items()},
            "plot": dict(self.plot.config) if hasattr(self, "plot") else self._setup.get("plot", {}),
        })
        out["resolved"] = mb.resolve(out, self._samples, self._means, self._times)
        return out

    def _refresh(self, *_):
        """Show the fields the chosen rule needs and recompute every sample."""
        if self._building:
            return
        on = self.method.currentData() == "exponential"
        mode = self.mode.currentData()
        for widget in (self.mode, self.ref_num, self.ref_den, self.certified, self.table):
            widget.setEnabled(on)
        for widget in (self._typed_label, self.typed):
            widget.setVisible(mode == "value")
        for widget in (self._standards_label, self.standards):
            widget.setVisible(mode != "value")
        setup = self.setup()
        self._fill(setup, on)
        self._draw(setup, on)
        self.changed.emit()

    def _draw(self, setup: dict, on: bool):
        """Plot every sample's measured reference, or hide the plot when nothing is corrected."""
        from tools.theme import theme
        shown = on and mode_draws(setup)
        for widget in [self.plot, self.key] + self._figure_buttons:
            widget.setVisible(shown)
        if shown:
            self.plot.show_setup(setup, self._samples, self._times, self._ratio, theme.palette)
            self.key.setText(self.plot.key_text)

    def _fill(self, setup: dict, on: bool):
        """Write one row per sample: tick, name, reference used, measured value, K."""
        self._building = True
        num, den = self._ratio
        self.table.setRowCount(len(self._samples))
        missing = 0
        for row, name in enumerate(self._samples):
            entry = setup["resolved"].get(name) or {}
            measured = entry.get("measured")
            usable = on and measured is not None
            missing += measured is None
            tick = QTableWidgetItem()
            flags = Qt.ItemIsEnabled | (Qt.ItemIsUserCheckable if usable else Qt.NoItemFlags)
            tick.setFlags(flags)
            tick.setCheckState(Qt.Checked if usable and name not in self._skip else Qt.Unchecked)
            k = mb.factor(setup, num, den, measured) if usable and num and den else None
            cells = [tick, QTableWidgetItem(name), QTableWidgetItem(entry.get("text", "")),
                     QTableWidgetItem(f"{measured:.5f}" if measured is not None else "—"),
                     QTableWidgetItem(f"{k:.5f}" if k is not None and math.isfinite(k) else "—")]
            for col, cell in enumerate(cells):
                if col:
                    cell.setFlags(Qt.ItemIsEnabled if usable else Qt.NoItemFlags)
                self.table.setItem(row, col, cell)
        self._building = False
        if not on:
            self.note.setText("No mass-bias correction.")
        elif not (setup["ref_num"] and setup["ref_den"] and setup["certified"] > 0):
            self.note.setText("Choose the reference pair and its certified ratio.")
        else:
            text = (f"K is shown for {num}/{den}. Unticked samples are drawn uncorrected."
                    if num and den else "Unticked samples are drawn uncorrected.")
            if missing:
                text += (f" {missing} sample{'s' if missing != 1 else ''} cannot be corrected: no "
                         "spike and no standard with a measured reference.")
            self.note.setText(text)
