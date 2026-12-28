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
WINDOW = "window"
"""The moving window for the background as one number, which the settings keep as two."""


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


class WindowSize(QSpinBox):
    """Size of the moving window for the background. Its lowest value is the whole run."""

    USUAL, LEAST = 5000, 10

    def __init__(self):
        """Make the field, with the whole run."""
        super().__init__()
        self.setRange(0, 100_000)
        self.setSingleStep(100)
        self.setSpecialValueText("Whole run")
        self.setSuffix(" points")
        self.editingFinished.connect(lambda: self.setValue(self.value()))

    def stepBy(self, steps):
        """Go from the whole run to the usual size, and back below the smallest one."""
        if self.value() == 0 and steps > 0:
            self.setValue(self.USUAL)
        else:
            super().stepBy(steps)

    def value(self):
        """int: Points in the window, 0 for the whole run."""
        points = super().value()
        return max(points, self.LEAST) if points else 0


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
    (WINDOW, "Background window", WindowSize,
     "Calculate the background from the whole run, or in a moving window of this many points."),
    ("integration_method", "Integration", lambda: _pick(INTEGRATION_METHODS),
     "What is subtracted from the points of a particle."),
    ("split_method", "Split overlapping particles", lambda: _pick(SPLIT_OPTIONS), ""),
    ("valley_ratio", "Valley ratio", lambda: _number(0.01, 0.99, 0.05, 2),
     "For 1D Watershed. Lower splits only deep valleys, higher also shallow ones."),
    ("share_split_counts", "Correct split counts", lambda: _pick([YES, NO]),
     "Give each particle of a split the counts that are hidden under its neighbor."),
)
"""Name, text, field and tip of each setting."""


MANUAL, WATERSHED, WHOLE = "Manual", "1D Watershed", "No Splitting"

ONLY_WITH = {
    "manual_threshold": ("method", lambda method: method == MANUAL),
    "alpha": ("method", lambda method: method != MANUAL),
    "iterative": ("method", lambda method: method != MANUAL),
    "valley_ratio": ("split_method", lambda split: split == WATERSHED),
    "share_split_counts": ("split_method", lambda split: split != WHOLE),
}
"""Settings that only count with some values of another one, so that a manual and
an automatic threshold are never chosen together."""


class BatchSettingsDialog(PageWindow):
    """Shows what the chosen isotopes have now, and gives all of them the ticked settings.

    A setting is ticked at first when all chosen isotopes have the same value.
    Where they differ the tick is off, so that nothing is lost by accident.

    Attributes:
        fields (dict[str, QWidget]): The field of each setting, by its name.
        ticks (dict[str, QCheckBox]): Whether all isotopes get this setting.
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
        super().__init__("Batch Parameters", "All chosen isotopes get the settings with a tick. Where they have "
                         "different values now the tick is off, so that nothing is lost.", parent)
        self.resize(940, 640)
        self._settings, self._names = settings, {isotope.superscript: isotope.name for isotope in isotopes}
        self.samples = ChoiceList("Samples", "Search samples…", colored=False)
        self.isotopes = ChoiceList("Isotopes", "Search isotopes…", colored=False)
        self.samples.fill((name, "#000000", name == sample) for name in samples)
        self.isotopes.fill((name, "#000000", plain == isotope) for name, plain in self._names.items())
        self.fields, self.ticks, self._now, self._titles, self._filling = {}, {}, {}, {}, False
        self._typed, self._clicked, self._held = set(), set(), []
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
            tick.setToolTip("Give all chosen isotopes this value")
            title = QLabel(text)
            for widget in (field, title):
                widget.setToolTip(tip)
            changed = field.currentTextChanged if isinstance(field, QComboBox) else field.valueChanged
            changed.connect(lambda _value, name=name: self._edited(name))
            tick.toggled.connect(lambda _on, name=name: self._ticked(name))
            for column, widget in enumerate((tick, title, field, now)):
                grid.addWidget(widget, row, column)
            self.fields[name], self.ticks[name], self._now[name], self._titles[name] = field, tick, now, title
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
        self._held = [_with_window({**usual, **self._settings.get(sample, {}).get(isotope, {})})
                      for sample in samples for isotope in isotopes] or [_with_window(usual)]
        self._typed = {name for name in self._typed if self.ticks[name].isChecked()}
        self._filling = True
        for name, field in self.fields.items():
            if name not in self._typed:
                _show(field, self._held[0][name])
        self._follow()

    def _follow(self):
        """Tick what all chosen isotopes have in common, and turn off what does not count with the other settings."""
        self._filling = True
        for name, _text, *_ in ROWS:
            values = {settings[name] for settings in self._held}
            by_app = name == "alpha" and name not in self._typed and self._alpha_is_automatic()
            typed_before = name != "alpha" or all(settings["alpha_user_set"] for settings in self._held)
            counts = self._counts(name)
            if name not in self._clicked:
                self.ticks[name].setChecked(counts and (name in self._typed or len(values) == 1 and typed_before))
            for widget in (self.ticks[name], self.fields[name], self._titles[name]):
                widget.setEnabled(counts)
            self._now[name].setText("" if not counts else "chosen by the app" if by_app
                                    else f"{len(values)} different values now" if len(values) > 1 else "")
        self._filling = False
        self._say_what_happens()

    def _counts(self, name):
        """Whether a setting is used with the values that the chosen isotopes will have."""
        other, fits = ONLY_WITH.get(name, (None, None))
        if other is None:
            return True
        if self.ticks[other].isChecked():
            return fits(_value(self.fields[other]))
        return any(fits(settings[other]) for settings in self._held)

    def _alpha_is_automatic(self):
        """Whether the app chooses the alpha of all chosen isotopes."""
        method = self.fields["method"].currentText()
        return method == AUTOMATIC and not any(settings["alpha_user_set"] for settings in self._held)

    def _edited(self, name):
        """Tick a setting that the user changed."""
        if self._filling:
            return
        self._typed.add(name)
        self._clicked.discard(name)
        self._follow()

    def _ticked(self, name):
        """Remember a tick that the user set or took away."""
        if self._filling:
            return
        self._clicked.add(name)
        self._follow()

    def _say_what_happens(self):
        samples, isotopes = self.chosen()
        texts = {name: text for name, text, *_ in ROWS}
        wanted = [texts[name] for name in dict.fromkeys(
            WINDOW if name == "use_window_size" else name for name in self.values()) if name in texts]
        ready = bool(samples and isotopes and wanted)
        self.apply_button.setEnabled(ready)
        self.note.setText(
            f"Changes <b>{', '.join(wanted)}</b> of {_some(len(isotopes), 'isotope')} in "
            f"{_some(len(samples), 'sample')}. Detect the peaks again after that." if ready
            else "Choose at least one sample and one isotope." if not (samples and isotopes)
            else "The chosen isotopes have these settings already. Change a setting.")

    def values(self):
        """The ticked settings that are new for at least one chosen isotope.

        Returns:
            dict: New values by name, as :func:`app.detection.change_settings` takes them.
        """
        values = {name: _value(self.fields[name]) for name, tick in self.ticks.items()
                  if tick.isChecked() and self._counts(name)}
        if "alpha" in values:
            values["alpha_user_set"] = True
        new = {name: value for name, value in values.items()
               if any(settings[name] != value for settings in self._held)}
        if "alpha_user_set" in new:
            new["alpha"] = values["alpha"]
        if WINDOW in new:
            points = new.pop(WINDOW)
            new.update({"use_window_size": bool(points), **({"window_size": points} if points else {})})
        return new


def _with_window(settings):
    """The settings of an isotope, with the two of the window as one number."""
    return {**settings, WINDOW: int(settings["window_size"]) if settings["use_window_size"] else 0}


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
