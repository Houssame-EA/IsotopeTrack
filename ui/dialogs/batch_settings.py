"""The window that changes detection settings of several isotopes in several samples."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QSpinBox,
)

from core.detection.settings import AUTOMATIC, OFTEN_MISSING, default_settings
from processing.peak_detection import INTEGRATION_METHODS
from tools.parameters_table import METHOD_OPTIONS, SPLIT_OPTIONS
from tools.theme import theme
from ui.widgets.choice_list import ChoiceList, choice_qss
from widget.page_window import PageWindow, button, label, page_qss

YES, NO = "Yes", "No"


def _pick(texts):
    box = QComboBox()
    box.addItems(texts)
    return box


def _number(low, high, step, decimals=0):
    box = QDoubleSpinBox() if decimals else QSpinBox()
    if decimals:
        box.setDecimals(decimals)
    box.setRange(low, high)
    box.setSingleStep(step)
    return box


ROWS = (
    ("include", "Include in the analysis", lambda: _pick([YES, NO]), "Isotopes that are not included are not detected."),
    ("method", "Detection method", lambda: _pick(METHOD_OPTIONS),
     "Automatic takes the formula and the alpha that suit the background of each isotope."),
    ("manual_threshold", "Manual threshold (counts)", lambda: _number(0, 999_999, 10, 2),
     "Only used with the method Manual."),
    ("min_continuous", "Minimum points", lambda: _number(1, 50, 1),
     "How many points in a row have to be above the threshold."),
    ("alpha", "Alpha (error rate)", lambda: _number(1e-8, 0.1, 1e-6, 8),
     "How often the background may look like a particle. With the method Automatic the app chooses it, "
     "until you change it here."),
    ("iterative", "Iterative threshold", lambda: _pick([YES, NO]),
     "Calculate the background again without the particles that were found."),
    ("use_window_size", "Own background window", lambda: _pick([NO, YES]),
     "Calculate the background in a moving window instead of the whole run."),
    ("window_size", "Window size (points)", lambda: _number(10, 100_000, 100), "Only used with an own window."),
    ("integration_method", "Integration", lambda: _pick(INTEGRATION_METHODS),
     "What is subtracted from the points of a particle."),
    ("split_method", "Split overlapping particles", lambda: _pick(SPLIT_OPTIONS), ""),
    ("valley_ratio", "Valley ratio", lambda: _number(0.01, 0.99, 0.05, 2),
     "For 1D Watershed. Lower splits only deep valleys, higher also shallow ones."),
    ("share_split_counts", "Correct split counts", lambda: _pick([YES, NO]),
     "Give each particle of a split the counts that are hidden under its neighbor."),
)
"""Name, text, field and tip of each setting."""


class BatchSettingsDialog(PageWindow):
    """Shows what the chosen isotopes have now, and changes only what the user ticks.

    Attributes:
        fields (dict[str, QWidget]): The field of each setting, by its name.
        ticks (dict[str, QCheckBox]): Whether each setting is changed.
    """

    def __init__(self, parent, isotopes, samples, settings, sample=None, isotope=None):
        """Build the window.

        Args:
            parent (QWidget): The window that it is shown over.
            isotopes (list[Isotope]): The isotopes of the project.
            samples (list[str]): Its samples.
            settings (dict): The detection settings by sample and isotope.
            sample (str | None): The open sample, chosen first.
            isotope (str | None): Name of the open isotope, chosen first.
        """
        super().__init__("Batch Parameters", "Choose samples and isotopes. Only the settings with a tick are "
                         "changed, the others stay as they are.", parent)
        self.resize(940, 640)
        self._settings, self._names = settings, {isotope.superscript: isotope.name for isotope in isotopes}
        self.samples = ChoiceList("Samples", "Search samples…", colored=False)
        self.isotopes = ChoiceList("Isotopes", "Search isotopes…", colored=False)
        self.samples.fill((name, "#000000", name == sample) for name in samples)
        self.isotopes.fill((name, "#000000", plain == isotope) for name, plain in self._names.items())
        self.fields, self.ticks, self._now, self._filling = {}, {}, {}, False
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(self.samples, 3)
        row.addWidget(self.isotopes, 2)
        self.page.addLayout(row, 1)
        card = self.add_card()
        row.addWidget(card.parentWidget(), 4)
        card.addLayout(self._build_rows())
        card.addStretch(1)
        self.note = label("", "pageNote", wrap=True)
        self.page.addWidget(self.note)
        self.apply_button = button("Apply", self.accept, "primaryBtn")
        self.add_buttons([], [button("Cancel", self.reject), self.apply_button])
        for choice in (self.samples, self.isotopes):
            choice.changed.connect(self._show_values)
        self._show_values()

    def apply_theme(self, *_):
        """Use the colours of the current theme, also for the two lists."""
        self.setStyleSheet(page_qss(theme.palette) + choice_qss(theme.palette))

    def _build_rows(self):
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(7)
        grid.setColumnStretch(3, 1)
        grid.addWidget(label("Settings", "cardTitle"), 0, 0, 1, 4)
        for row, (name, text, make, tip) in enumerate(ROWS, 1):
            field, tick, now = make(), QCheckBox(), label("", "cardNote")
            field.setFixedWidth(176)
            tick.setToolTip("Change this setting")
            title = QLabel(text)
            for widget in (field, title):
                widget.setToolTip(tip)
            changed = field.currentTextChanged if isinstance(field, QComboBox) else field.valueChanged
            changed.connect(lambda _value, name=name: self._edited(name))
            tick.toggled.connect(self._say_what_happens)
            for column, widget in enumerate((tick, title, field, now)):
                grid.addWidget(widget, row, column)
            self.fields[name], self.ticks[name], self._now[name] = field, tick, now
        return grid

    # ── What the chosen isotopes have ──────────────────────────────────

    def chosen(self):
        """What the user wants to change.

        Returns:
            tuple[list[str], list[str]]: Samples, and names of isotopes such as ``"56Fe"``.
        """
        return ([name for name, _ in self.samples.chosen()],
                [self._names[name] for name, _ in self.isotopes.chosen()])

    def _show_values(self):
        """Show the settings that the chosen isotopes have now, except where the user typed another one."""
        samples, isotopes = self.chosen()
        usual = {**OFTEN_MISSING, **default_settings()}
        held = [{**usual, **self._settings.get(sample, {}).get(isotope, {})}
                for sample in samples for isotope in isotopes] or [usual]
        automatic = [settings["method"] == AUTOMATIC and not settings["alpha_user_set"] for settings in held]
        self._filling = True
        for name, field in self.fields.items():
            values = {settings[name] for settings in held}
            if not self.ticks[name].isChecked():
                _show(field, held[0][name])
            self._now[name].setText(
                "chosen by the app" if name == "alpha" and all(automatic) and self._method() == AUTOMATIC
                else f"{len(values)} different values now" if len(values) > 1 else "")
        self._filling = False
        self._say_what_happens()

    def _method(self):
        return self.fields["method"].currentText()

    def _edited(self, name):
        """Tick a setting that the user changed."""
        if not self._filling:
            self.ticks[name].setChecked(True)
            if name == "method":
                self._show_values()
            self._say_what_happens()

    def _say_what_happens(self, *_):
        samples, isotopes = self.chosen()
        texts = {name: text for name, text, *_ in ROWS}
        wanted = [texts[name] for name, tick in self.ticks.items() if tick.isChecked()]
        ready = bool(samples and isotopes and wanted)
        self.apply_button.setEnabled(ready)
        self.note.setText(
            f"Changes <b>{', '.join(wanted)}</b> of {_some(len(isotopes), 'isotope')} in "
            f"{_some(len(samples), 'sample')}. Detect the peaks again after that." if ready
            else "Choose at least one sample and one isotope." if not (samples and isotopes)
            else "Change a setting, or tick one to give all chosen isotopes the value that is shown.")

    def values(self):
        """The settings that the user wants to change.

        Returns:
            dict: New values by name, as :func:`app.detection.change_settings` takes them.
        """
        values = {name: _value(self.fields[name]) for name, tick in self.ticks.items() if tick.isChecked()}
        if "alpha" in values:
            values["alpha_user_set"] = True
        return values


def _some(count, word):
    return f"{count} {word}{'' if count == 1 else 's'}"


def _show(field, value):
    """Show a value in a field."""
    if not isinstance(field, QComboBox):
        field.setValue(value if isinstance(field, QDoubleSpinBox) else int(value))
    elif isinstance(value, bool):
        field.setCurrentText(YES if value else NO)
    elif field.findText(value, Qt.MatchFlag.MatchExactly) >= 0:
        field.setCurrentText(value)


def _value(field):
    """What the user chose in a field."""
    if not isinstance(field, QComboBox):
        return field.value()
    return {YES: True, NO: False}.get(field.currentText(), field.currentText())
