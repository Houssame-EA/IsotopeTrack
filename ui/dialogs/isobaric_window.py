"""The window that corrects isotopes for others of the same mass."""
from __future__ import annotations

import logging

import numpy as np
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QTableWidget,
    QTableWidgetItem,
)

from app.isobaric import corrected, measured_signals
from app.isobaric_equations import Equations
from tools.theme import theme
from ui.dialogs import isobaric, isotope_masses
from ui.widgets.signal_curves import add_line
from widget.custom_plot_widget import StyledPlotWidget
from widget.page_window import PageWindow, button, label, set_up_table

_itk_log = logging.getLogger("IsotopeTrack.ui.dialogs.isobaric_window")

USE, ISOTOPE, EQUATION, STATE = range(4)
MEASURED, CORRECTED = (220, 50, 50), (50, 120, 220)
"""Colours of the signal before and after the correction."""


class _Preview(StyledPlotWidget):
    """The signal of an isotope before and after its correction."""

    look_kind = "time"
    usual = {"size": 13, "legend_size": 12}
    ticks_away = 6
    axis_names = {"left": ("Counts", None), "bottom": ("Time (s)", None)}


class IsobaricCorrectionDialog(PageWindow):
    """Shows the equation of each isotope with a preview, and applies those with a tick.

    One window is used again and again, see :func:`ui.dialogs.isobaric.open_dialog`.
    """

    def __init__(self, main_window, parent=None):
        """Build the window for the isotopes of a project.

        Args:
            main_window (MainWindow): Window holding the project.
            parent (QWidget | None): The window that it is shown over.
        """
        super().__init__("Isobaric Correction", "Each isotope that shares its mass with another element is corrected "
                         "with an equation. Nothing changes before you click Apply.", parent or main_window)
        self.mw, self.equations = main_window, None
        self._filling = False
        self.resize(1080, 700)
        self.setMinimumSize(900, 520)
        columns = QHBoxLayout()
        columns.setSpacing(10)
        self.page.addLayout(columns, 1)
        self._build_list(columns)
        self._build_equation(columns)
        self._build_buttons()
        self.reload()

    # ── Its parts ──────────────────────────────────────────────────────

    def _build_list(self, columns):
        """The isotopes with their equations."""
        card = self.add_card()
        columns.addWidget(card.parentWidget(), 5)
        card.setContentsMargins(6, 4, 6, 6)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["", "Isotope", "Equation", "State"])
        set_up_table(self.table, (48, 70, 190, 130), stretched=EQUATION, row_height=32)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self._show_chosen)
        self._none = label("No chosen isotope shares its mass with another element.", "pageAbout", wrap=True)
        self._none.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card.addWidget(self.table)
        card.addWidget(self._none, 1)

    def _build_equation(self, columns):
        """The preview, and the equation that the user can change."""
        card = self.add_card()
        columns.addWidget(card.parentWidget(), 6)
        self._name = label("", "cardTitle")
        self.sample_combo = QComboBox()
        self.sample_combo.setMinimumWidth(200)
        self.sample_combo.currentTextChanged.connect(self._sample_changed)
        head = QHBoxLayout()
        head.addWidget(self._name)
        head.addStretch(1)
        head.addWidget(QLabel("Sample"))
        head.addWidget(self.sample_combo)
        card.addLayout(head)
        self.plot = _Preview()
        self.plot.setMinimumHeight(220)
        card.addWidget(self.plot, 1)
        self.expr_edit = QLineEdit()
        self.expr_edit.setToolTip(
            "raw is the signal of the isotope itself. Others are written like Hg202 or Ca44.\n"
            "You can use numbers, + - * / ** ( ), and log, log10, sqrt, exp, abs.")
        self.expr_edit.textEdited.connect(self._equation_edited)
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(QLabel("Corrected  =  max("))
        row.addWidget(self.expr_edit, 1)
        row.addWidget(QLabel(",  0 )"))
        card.addLayout(row)
        self.state_label = label("", "cardNote", wrap=True)
        self.add_isotope = button("", self._add_missing, "linkBtn")
        self.reset_btn = button("Back to default", self._back_to_usual, "linkBtn")
        row = QHBoxLayout()
        row.addWidget(self.state_label, 1)
        row.addWidget(self.add_isotope)
        row.addWidget(self.reset_btn)
        card.addLayout(row)

    def _build_buttons(self):
        """Which samples are corrected, and the buttons."""
        self.status_label = label("", "pageAbout")
        self.scope_combo = QComboBox()
        self.scope_combo.addItems(["This sample", "All samples"])
        self.scope_combo.currentIndexChanged.connect(self._say_state)
        self.revert_btn = button("Take back", self._on_revert, tip="Use the measured signals again")
        self.apply_btn = button("Apply", self._on_apply, "primaryBtn")
        masses = button("Isotope Masses…", self._open_masses,
                        tip="Which measured mass each isotope takes")
        self.add_buttons([masses, self.status_label],
                         [QLabel("Apply to"), self.scope_combo, self.revert_btn, button("Close", self.accept),
                          self.apply_btn])

    # ── What it shows ──────────────────────────────────────────────────

    def reload(self):
        """Show the project as it is now, when the window is opened again."""
        window, samples = self.mw, self.mw.samples.names()
        self.equations = Equations(window)
        self.sample_combo.blockSignals(True)
        self.sample_combo.clear()
        self.sample_combo.addItems(samples)
        if window.current_sample in samples:
            self.sample_combo.setCurrentText(window.current_sample)
        self.sample_combo.blockSignals(False)
        self._name_scope()
        self._fill_table()
        self._say_state()

    def _fill_table(self, row=None):
        """List the isotopes again."""
        if row is None:
            row = next((number for number, each in enumerate(self.equations.all) if each.ready), 0)
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        self.table.setRowCount(len(self.equations.all))
        for number, equation in enumerate(self.equations.all):
            tick = QCheckBox()
            tick.setChecked(equation.used)
            tick.setToolTip("Correct this isotope")
            tick.toggled.connect(lambda on, equation=equation: self._use(equation, on))
            tick.setStyleSheet("QCheckBox { margin-left: 12px; background: transparent; }")
            self.table.setCellWidget(number, USE, tick)
            for column in (ISOTOPE, EQUATION, STATE):
                self.table.setItem(number, column, QTableWidgetItem())
            self._write_row(number)
        self.table.blockSignals(False)
        self.table.setVisible(bool(self.equations.all))
        self._none.setVisible(not self.equations.all)
        if self.equations.all:
            self.table.selectRow(min(row, len(self.equations.all) - 1))
        self._show_chosen()

    def _write_row(self, number):
        """Write the equation of an isotope and whether it can be used."""
        equation, p = self.equations.all[number], theme.palette
        state = (equation.problem or ("own equation" if equation.is_own else "ready")) if equation.used else "not used"
        for column, text in ((ISOTOPE, equation.isotope.superscript), (EQUATION, equation.text), (STATE, state)):
            item = self.table.item(number, column)
            item.setText(text)
            item.setToolTip(text)
            quiet = not equation.used or column == STATE
            item.setForeground(QColor(p.warning if column == STATE and equation.used and equation.problem
                                      else p.text_muted if quiet else p.text_primary))

    def _chosen(self):
        """The equation of the row that is chosen, None when there is none."""
        rows = self.table.selectionModel().selectedRows()
        return self.equations.all[rows[0].row()] if rows else None

    def _show_chosen(self):
        """Show the equation of the chosen isotope, and what it does."""
        equation = self._chosen()
        self._name.setText(equation.isotope.superscript if equation else "")
        self.expr_edit.setEnabled(equation is not None)
        self.expr_edit.setText(equation.text if equation else "")
        self._say_problem(equation.problem if equation else "", equation.text if equation else "")
        self._draw()

    def _say_problem(self, problem, text):
        """Say whether an equation can be calculated, and what to do when it cannot."""
        equation, p = self._chosen(), theme.palette
        missing = self.equations.measured(self.equations.missing(text)) if problem else []
        self.state_label.setText(
            "" if equation is None else f"This equation {problem}." if problem.startswith("needs")
            else f"Not used: {problem}." if problem else "Your own equation." if equation.is_own
            else "The equation of the reference table.")
        self.state_label.setStyleSheet(f"color: {p.warning};" if problem else "")
        self.add_isotope.setText(f"Add {', '.join(isotope.superscript for isotope in missing)}")
        self.add_isotope.setToolTip("It was measured, but is not chosen in the periodic table")
        self.add_isotope.setVisible(bool(missing))
        self.reset_btn.setVisible(equation is not None and (equation.is_own or text != equation.usual))

    def _draw(self):
        """Draw the signal of the chosen isotope, before and after the correction."""
        equation, sample = self._chosen(), self.sample_combo.currentText()
        self.plot.clear()
        signals = measured_signals(self.mw, sample) if equation and sample else {}
        signal = signals.get(equation.isotope.name) if equation else None
        if signal is not None:
            time = self.mw.time_array_by_sample.get(sample)
            time = np.arange(len(signal)) if time is None else time
            add_line(self.plot, time, np.asarray(signal, dtype=float), "Measured", MEASURED)
            after = corrected(signals, self.equations.corrections([equation])).get(equation.isotope.name)
            if after is not None:
                add_line(self.plot, time, np.asarray(after, dtype=float), "Corrected", CORRECTED)
        self.plot.wear_look()
        self.plot.enableAutoRange()

    def apply_theme(self, *_):
        """Use the colours of the current theme, also in the list."""
        super().apply_theme()
        if getattr(self, "equations", None) is not None:
            for number in range(self.table.rowCount()):
                self._write_row(number)

    # ── What the user changes ──────────────────────────────────────────

    def _equation_edited(self, text):
        """Use the equation that the user types, as soon as it can be calculated."""
        equation = self._chosen()
        if equation is not None:
            self.equations.change(equation, text=text)
            self._equation_changed(text)

    def _equation_changed(self, text):
        self._write_row(self.equations.all.index(self._chosen()))
        self._say_problem(self._chosen().problem, text)
        self._draw()
        self._say_state()

    def _back_to_usual(self):
        """Use the equation of the reference table again."""
        equation = self._chosen()
        self.equations.change(equation, text=equation.usual)
        self.expr_edit.setText(equation.text)
        self._equation_changed(equation.text)

    def _use(self, equation, on):
        """Correct an isotope, or leave it as it is."""
        self.equations.change(equation, used=on)
        self._write_row(self.equations.all.index(equation))
        self._say_state()

    def _add_missing(self):
        """Add the isotopes that the equation needs to the project."""
        from ui import importing
        window, equation = self.mw, self._chosen()
        chosen = {element: list(masses) for element, masses in window.selected_isotopes.items()}
        for isotope in self.equations.measured(self.equations.missing(self.expr_edit.text())):
            chosen.setdefault(isotope.element, []).append(isotope.mass)
        importing.change_isotopes(window, chosen)
        window.isotope_chooser.mark_selection()
        self.reload()
        names = [each.isotope for each in self.equations.all]
        if equation.isotope in names:
            self.table.selectRow(names.index(equation.isotope))

    def _open_masses(self):
        """Open the masses of the isotopes, and show their signals again after a change."""
        before = self.mw.mass_rules
        isotope_masses.open_isotope_masses(self.mw, self)
        if self.mw.mass_rules != before:
            self.reload()

    # ── Apply and take back ────────────────────────────────────────────

    def _targets(self):
        """list[str]: The samples that Apply and Take back are for."""
        if self.scope_combo.currentIndex() == 1:
            return self.mw.samples.names()
        return [self.sample_combo.currentText()] if self.sample_combo.currentText() else []

    def _corrected_targets(self):
        """Those of them that are corrected now."""
        done = set(self.mw.isobaric_corrector.applied_samples())
        return [sample for sample in self._targets() if sample in done]

    def _name_scope(self):
        sample = self.sample_combo.currentText()
        self.scope_combo.setItemText(0, f"This sample ({sample})" if sample else "This sample")

    def _sample_changed(self, _name):
        self._name_scope()
        self._draw()
        self._say_state()

    def _on_apply(self):
        """Correct the samples. One that is corrected already starts from its measured signals."""
        targets, already = self._targets(), self._corrected_targets()
        try:
            if already:
                isobaric.revert(self.mw, already)
            changed = isobaric.apply(self.mw, targets, self.equations.corrections())
        except Exception as error:
            _itk_log.exception("Could not apply the isobaric correction")
            QMessageBox.critical(self, "Isobaric Correction", f"The correction could not be applied:\n{error}")
            return
        self._say_state()
        self.status_label.setText(f"Corrected {changed} signal{'' if changed == 1 else 's'}. "
                                  "Detect the peaks again." if changed else "Nothing was changed.")

    def _on_revert(self):
        """Use the measured signals of the samples again."""
        isobaric.revert(self.mw, self._corrected_targets())
        self._say_state()
        self.status_label.setText("The measured signals are back. Detect the peaks again.")

    def _say_state(self, *_):
        """Say which samples are corrected, and allow what can be done."""
        done, ready = self.mw.isobaric_corrector.applied_samples(), any(each.ready for each in self.equations.all)
        self.apply_btn.setEnabled(ready and bool(self._targets()))
        self.revert_btn.setEnabled(bool(self._corrected_targets()))
        names = ", ".join(done) if len(done) <= 2 else f"{len(done)} samples"
        self.status_label.setText(f"Corrected now: {names}" if done else "")

    def changeEvent(self, event):
        """Keep the font of the equation when the style changes."""
        super().changeEvent(event)
        if event.type() == QEvent.Type.StyleChange and hasattr(self, "expr_edit"):
            self.expr_edit.setStyleSheet("QLineEdit { font-family: Menlo, Consolas, monospace; font-size: 12px; }")
