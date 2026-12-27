"""The mass fraction calculator: which compound each element of the project is in."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFileDialog, QHBoxLayout

from tools.mass_fraction_calculator_widgets import MassFractionTableWidget
from tools.mass_fraction_table_model import MassFractionTableModel
from tools.theme import theme
from ui.widgets.choice_list import ChoiceList, choice_qss
from widget.page_window import PageWindow, button, label, page_qss


class MassFractionCalculator(PageWindow):
    """Shows the compounds that the chosen samples have, and changes them on Apply.

    Attributes:
        mass_fractions_updated (Signal): What the user applied, as
            :func:`app.calibration.take_compounds` takes it.
    """

    mass_fractions_updated = Signal(dict)

    def __init__(self, window):
        """Build the window.

        Args:
            window (MainWindow): Window holding the project.
        """
        super().__init__("Mass Fractions", "The compound of each element gives its mass fraction and the density "
                         "for masses and diameters. Click a compound to change it.", window)
        self.resize(1320, 700)
        self.setMinimumSize(1000, 460)
        self._service, self._database = window.mass_fraction_service, window.compound_db
        self._database.init_with_analysed_elements(list(window.selected_isotopes))
        self.samples = ChoiceList("Samples", "Search samples…", colored=False)
        self.samples.setFixedWidth(250)
        self.samples.fill((name, "#000000", True) for name in window.samples.names())
        self.model = MassFractionTableModel(window.selected_isotopes, window.periodic_table_info, self)
        self.table_widget = MassFractionTableWidget(self.model, self._database, self)
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(self.samples)
        card = self.add_card()
        card.setContentsMargins(6, 4, 6, 6)
        card.addWidget(self.table_widget)
        row.addWidget(card.parentWidget(), 1)
        self.page.addLayout(row, 1)
        self.note = label("", "pageNote", wrap=True)
        self.page.addWidget(self.note)
        self.reset_button = button("All pure elements", self.model.reset_to_pure_elements)
        self.database_label = label("", "cardNote")
        self.load_button = button("Load a database…", self._load_database, "linkBtn")
        self.apply_button = button("Apply", self._apply, "primaryBtn")
        self.add_buttons([self.reset_button, self.database_label, self.load_button],
                         [button("Cancel", self.reject), self.apply_button])
        self._current = window.current_sample
        self._show_database()
        self._show_compounds()
        self.model.dataChanged.connect(self._changed)
        self.samples.changed.connect(self._samples_changed)
        self._touched = False
        self._say()

    def apply_theme(self, *_):
        """Use the colours of the current theme, also for the list of the samples."""
        self.setStyleSheet(page_qss(theme.palette) + choice_qss(theme.palette))

    def chosen_samples(self):
        """list[str]: The samples that Apply is for."""
        return [name for name, _ in self.samples.chosen()]

    def _show_compounds(self):
        """Show what the chosen samples have now, that of the open one when they differ."""
        samples, service = self.chosen_samples(), self._service
        first = self._current if self._current in samples or not samples else samples[0]
        values = {}
        for row in self.model.rows:
            found = [(service.get_formula(row.element, sample), service.get_mass_fraction(row.element, sample),
                      service.get_molecular_weight(row.element, sample),
                      service.get_element_density(row.element, sample)) for sample in [first, *samples]]
            values[row.element] = *found[0], len(set(found)) > 1
        self.model.use(values)

    def _samples_changed(self):
        """Show the compounds of the samples, as long as the user has not changed any."""
        if not self._touched:
            self._show_compounds()
            self._touched = False
        self._say()

    def _changed(self, *_):
        self._touched = True
        self._say()

    def _say(self):
        """Say for which samples the compounds are, or why they cannot be used."""
        samples, wrong = self.chosen_samples(), self.model.problems()
        everything = len(samples) == self.samples.list.count()
        if wrong:
            text = f"Correct the formula of {', '.join(wrong)} first."
        elif not samples:
            text = "Choose at least one sample."
        elif everything:
            text = "Apply uses these compounds for <b>all samples</b>, also for those that you add later."
        else:
            text = f"Apply uses these compounds for <b>{len(samples)} sample{'' if len(samples) == 1 else 's'}</b>."
        self.note.setText(text)
        self.apply_button.setEnabled(bool(samples) and not wrong)

    def _show_database(self):
        """Say how many compounds the user can choose from."""
        loaded = self._database.is_loaded
        self.database_label.setText(f"{self._database.row_count():,} compounds to choose from" if loaded
                                    else "No database of compounds found")
        self.load_button.setVisible(not loaded)

    def _load_database(self):
        path, _ = QFileDialog.getOpenFileName(self, "Database of Compounds", "", "CSV files (*.csv *.csv.gz)")
        if path and self._database.load_csv(path):
            self._show_database()

    def _apply(self):
        """Give the compounds to the samples."""
        samples = self.chosen_samples()
        everything = len(samples) == self.samples.list.count()
        self.mass_fractions_updated.emit({
            **self.model.export_values(), "apply_to_all": everything,
            "selected_samples": [] if everything else samples})
        self.accept()
