"""Boxes with settings that several figures have.

Each box is made with the settings as they are now; ``build()`` gives the
widget and ``collect()`` what the user chose.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from results import classifier_view
from results.figures.base.defaults import EXPORT
from results.figures.base.fonts import FAMILIES, font_of
from results.figures.base.palette import isotope_colors
from results.figures.base.particles import is_multi, sample_names, single_sample_name
from widget.color_picker import pick_color_hex


def note(text, warning=False):
    """A small text that explains a setting, in the colours of the app.

    Args:
        text (str): The text.
        warning (bool): Whether it warns the user of something.

    Returns:
        QLabel: The text, which goes over several lines when it is long.
    """
    label = QLabel(text)
    label.setWordWrap(True)
    label.setObjectName("warningNote" if warning else "note")
    return label


class ColorButton(QPushButton):
    """A button that shows a colour and lets the user choose another one."""

    def __init__(self, color, title="Choose Color", parent=None):
        """Show a colour.

        Args:
            color (str): The colour, such as ``"#3B82F6"``.
            title (str): Title of the window in which another one is chosen.
            parent (QWidget | None): Parent widget.
        """
        super().__init__(parent)
        self._title = title
        self.setFixedSize(30, 22)
        self.color = color
        self.clicked.connect(self._choose)

    @property
    def color(self):
        """str: The colour that the button shows."""
        return self._shown

    @color.setter
    def color(self, color):
        self._shown = color
        self.setStyleSheet(f"QPushButton {{ background-color: {color}; border: 1px solid #888; border-radius: 3px; }}")

    def _choose(self):
        """Let the user choose another colour."""
        chosen = pick_color_hex(self._shown, owner=self, title=self._title)
        if chosen:
            self.color = chosen


class NameBox:
    """The names that samples or isotopes have in a figure, and their colours.

    Args:
        config (dict): The settings of the figure.
        names (list[str]): What can get another name.
        setting (str): Where the figure keeps the names that the user gave.
        colors (dict | None): The colours that each has: the name of the
            setting and its label.
        default (callable | None): Gives the colour of one for which none was
            chosen, from the setting, the name and its place in *names*. Such a
            colour is not kept, so that it follows the figure.
        title (str): Title of the box.
    """

    def __init__(self, config, names, setting, colors=None, default=None, title=""):
        self._config = config
        self._setting = setting
        self._title = title
        self._kinds = colors or {}
        self._default = default
        self.names = list(names)
        self._edits, self._buttons = {}, {}

    def build(self):
        """Make the box, with a row for each name."""
        box = QGroupBox(self._title)
        rows = QVBoxLayout(box)
        shown = self._config.get(self._setting) or {}
        for place, name in enumerate(self.names):
            row = QHBoxLayout()
            edit = self._edits[name] = QLineEdit(shown.get(name) or name)
            edit.setPlaceholderText(name)
            edit.setToolTip(f"Name of {name} in this figure")
            row.addWidget(edit, 1)
            reset = QPushButton("Reset")
            reset.setToolTip(f"Call it {name} again")
            reset.clicked.connect(lambda _, edit=edit, name=name: edit.setText(name))
            row.addWidget(reset)
            for setting, label in self._kinds.items():
                usual = self._default(setting, name, place)
                button = ColorButton((self._config.get(setting) or {}).get(name) or usual, title=f"{label} of {name}")
                self._buttons[setting, name] = button, usual
                row.addSpacing(8)
                row.addWidget(QLabel(label))
                row.addWidget(button)
            rows.addLayout(row)
        return box

    def collect(self):
        """The names and colours that the user chose."""
        typed = {name: edit.text().strip() for name, edit in self._edits.items()}
        chosen = {self._setting: {name: text for name, text in typed.items() if text and text != name}}
        for setting in self._kinds:
            chosen[setting] = dict(self._config.get(setting) or {})
        for (setting, name), (button, usual) in self._buttons.items():
            chosen[setting].pop(name, None)
            if button.color != usual:
                chosen[setting][name] = button.color
        return chosen


class SampleBox(NameBox):
    """The names that the samples have in a figure, and their colours.

    Args:
        config (dict): The settings of the figure.
        input_data (dict | None): The particles that the figure shows.
        colors (dict | None): See :class:`NameBox`.
        default (callable | None): See :class:`NameBox`.
        title (str): Title of the box.
    """

    def __init__(self, config, input_data, colors=None, default=None, title="Samples"):
        names = sample_names(input_data)
        if not is_multi(input_data):
            only = single_sample_name(input_data)
            names = [only] if only else []
        super().__init__(config, names, "sample_name_mappings", colors, default, title)


class IsotopeBox(NameBox):
    """The names that the isotopes have in a figure, and their colours.

    Args:
        config (dict): The settings of the figure.
        input_data (dict | None): The particles that the figure shows.
        names (list[str]): The isotopes, or the groups that are shown for them.
        title (str): Title of the box.
    """

    def __init__(self, config, input_data, names, title="Isotopes"):
        usual = isotope_colors(names, input_data, config, chosen=False)
        super().__init__(config, names, "element_name_mappings", {"element_colors": "Color"},
                         lambda _, name, place: usual[name], title)


class SampleOrder:
    """The order of the samples in a figure.

    Args:
        config (dict): The settings of the figure.
        samples (list): The names of the samples.
    """

    def __init__(self, config, samples):
        chosen = [name for name in config.get("sample_order") or [] if name in samples]
        self._names = chosen + [name for name in samples if name not in chosen]
        self.list = None

    def build(self):
        """Make the box, with a list whose rows can be dragged."""
        box = QGroupBox("Sample Display Order")
        layout = QVBoxLayout(box)
        layout.addWidget(note("Drag or use Up/Down to set order; useful for time series."))
        self.list = QListWidget()
        self.list.setMaximumHeight(130)
        self.list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list.addItems(self._names)
        layout.addWidget(self.list)
        row = QHBoxLayout()
        for text, step in (("Up", -1), ("Down", 1)):
            button = QPushButton(text)
            button.setFixedWidth(72)
            button.clicked.connect(lambda _, step=step: self._move(step))
            row.addWidget(button)
        row.addStretch()
        layout.addLayout(row)
        return box

    def _move(self, step):
        """Move the chosen sample up or down."""
        place = self.list.currentRow()
        if place >= 0 and 0 <= place + step < self.list.count():
            self.list.insertItem(place + step, self.list.takeItem(place))
            self.list.setCurrentRow(place + step)

    def collect(self):
        """The samples in their order."""
        return {"sample_order": [self.list.item(row).text() for row in range(self.list.count())]}


class FontBox:
    """The font of a figure, with its size and colour.

    Args:
        config (dict): The settings of the figure.
    """

    def __init__(self, config):
        self._font = font_of(config)

    def build(self, on_change=None):
        """Make the box.

        Args:
            on_change (callable | None): Called when the user changes the font.
        """
        box = QGroupBox("Font Settings")
        form = QFormLayout(box)
        self.family, self.size = QComboBox(), QSpinBox()
        self.family.addItems(FAMILIES)
        self.family.setCurrentText(self._font.family)
        self.size.setRange(6, 72)
        self.size.setValue(int(self._font.size))
        self.bold, self.italic = QCheckBox("Bold"), QCheckBox("Italic")
        self.bold.setChecked(bool(self._font.bold))
        self.italic.setChecked(bool(self._font.italic))
        self.color = ColorButton(self._font.color, title="Select font colour")
        style = QHBoxLayout()
        for field in (self.bold, self.italic):
            style.addWidget(field)
        style.addStretch()
        for label, field in (("Font Family:", self.family), ("Font Size:", self.size), ("Style:", style),
                             ("Color:", self.color)):
            form.addRow(label, field)
        if on_change is not None:
            for changed in (self.family.currentTextChanged, self.size.valueChanged, self.bold.toggled,
                            self.italic.toggled, self.color.clicked):
                changed.connect(on_change)
        return box

    def collect(self):
        """The font that the user chose."""
        return {"font_family": self.family.currentText(), "font_size": self.size.value(),
                "font_bold": self.bold.isChecked(), "font_italic": self.italic.isChecked(),
                "font_color": self.color.color}


class ExportBox:
    """The background of a Matplotlib figure, its size, and the kind of file that it is saved in.

    Args:
        config (dict): The settings of the figure.
    """

    FORMATS = ("SVG", "PDF", "PNG")

    def __init__(self, config):
        self._config = {**EXPORT, **config}

    def build(self):
        """Make the box."""
        box = QGroupBox("Export && Appearance")
        form = QFormLayout(box)
        self.background = ColorButton(self._config["bg_color"], title="Select background colour")
        form.addRow("Background:", self.background)
        self.format, self.dpi = QComboBox(), QSpinBox()
        self.format.addItems(self.FORMATS)
        self.format.setCurrentText(str(self._config["export_format"]).upper())
        form.addRow("Format:", self.format)
        self.dpi.setRange(72, 1200)
        self.dpi.setSuffix(" dpi")
        self.dpi.setValue(self._config["export_dpi"])
        form.addRow("DPI:", self.dpi)
        self.custom = QCheckBox("Custom Figure Size")
        self.custom.setChecked(bool(self._config["use_custom_figsize"]))
        form.addRow("", self.custom)
        self.size = QDoubleSpinBox(), QDoubleSpinBox()
        row = QHBoxLayout()
        for name, field, key in zip(("W:", "H:"), self.size, ("figsize_w", "figsize_h")):
            field.setRange(2.0, 40.0)
            field.setSingleStep(0.5)
            field.setDecimals(1)
            field.setSuffix(" in")
            field.setValue(self._config[key])
            field.setEnabled(self.custom.isChecked())
            self.custom.toggled.connect(field.setEnabled)
            row.addWidget(QLabel(name))
            row.addWidget(field)
        form.addRow("Figure Size:", row)
        return box

    def collect(self):
        """What the user chose."""
        width, height = self.size
        return {"bg_color": self.background.color, "export_format": self.format.currentText().lower(),
                "export_dpi": self.dpi.value(), "use_custom_figsize": self.custom.isChecked(),
                "figsize_w": width.value(), "figsize_h": height.value()}


ONLY_GROUPS = ("Only applies under GROUPS -- every other role already shows real isotopes directly, "
               "with no single bucket value for this choice to change.")


class ClassifierBox:
    """How the groups of a Particle Classifier are shown.

    Without a classifier before the figure the box says so, and nothing is
    collected, so that the figure keeps what was chosen for the next one.

    Args:
        config (dict): The settings of the figure.
        input_data (dict | None): The particles that the figure shows.
        arity (str): What the figure can show, a ``classifier_view.ARITY_…``.
        disabled_roles (dict | None): Ways that it cannot show the groups in
            at the moment, and why; they stay in the list with the reason.
    """

    def __init__(self, config, input_data, arity, disabled_roles=None):
        self._config, self._input_data = config, input_data
        self._arity = arity
        self._disabled = disabled_roles or {}
        self.role_combo = self.scope_combo = None

    def build(self):
        """Make the box."""
        box = QGroupBox("Classifier Groups")
        layout = QVBoxLayout(box)
        if not classifier_view.is_classifier_stream(self._input_data):
            layout.addWidget(note("N/A — no Particle Classifier connected upstream."))
            return box
        layout.addWidget(self._roles())
        layout.addWidget(QLabel("Group value comes from:"))
        layout.addWidget(self._scopes())
        groups = classifier_view.bucket_registry(self._input_data)
        if groups:
            layout.addWidget(note("\n".join(
                f"• {classifier_view.bucket_caption(self._input_data, name)}" for name in groups)))
        if not classifier_view.has_multiple_buckets(self._input_data):
            layout.addWidget(note("Only one group is defined — panels/colors by group will not differentiate anything.",
                                  warning=True))
        return box

    def _roles(self):
        """The field for the way in which the groups are shown."""
        field = self.role_combo = QComboBox()
        for role in classifier_view.available_roles(self._arity):
            label, reason = classifier_view.ROLE_LABELS.get(role, role), self._disabled.get(role)
            field.addItem(f"{label} (disabled for this node: {reason})" if reason else label, role)
            if reason:
                field.model().item(field.count() - 1).setEnabled(False)
                field.setItemData(field.count() - 1, f"Disabled for this node: {reason}", Qt.ItemDataRole.ToolTipRole)
        chosen = classifier_view.effective_role(self._config, self._input_data, self._arity)
        if chosen in self._disabled:
            chosen = classifier_view.default_role(self._arity)
        field.setCurrentIndex(max(0, field.findData(chosen)))
        return field

    def _scopes(self):
        """The field for the isotopes of a particle that count for its group; only the role GROUPS needs it."""
        field = self.scope_combo = QComboBox()
        for scope in (classifier_view.SCOPE_DEFINITION, classifier_view.SCOPE_TOTAL_PARTICLE):
            field.addItem(classifier_view.SCOPE_LABELS.get(scope, scope), scope)
        chosen = classifier_view.effective_scope(self._config, self._input_data)
        field.setCurrentIndex(max(0, field.findData(chosen)))

        def follow():
            used = self.role_combo.currentData() == classifier_view.ROLE_SERIES
            field.setEnabled(used)
            field.setToolTip("" if used else ONLY_GROUPS)

        self.role_combo.currentIndexChanged.connect(follow)
        follow()
        return field

    def collect(self):
        """What the user chose, or nothing without a classifier."""
        if self.role_combo is None:
            return {}
        return {classifier_view.ROLE_CONFIG_KEY: self.role_combo.currentData(),
                classifier_view.SCOPE_CONFIG_KEY: self.scope_combo.currentData()}
