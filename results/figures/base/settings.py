"""The windows with the settings of a figure."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from results.figures.base.boxes import (
    ClassifierBox,
    ColorButton,
    ExportBox,
    FontBox,
    SampleBox,
    note,
)
from results.figures.base.cut_box import CutBox
from results.figures.base.marks import LINE_STYLES, TYPED
from results.figures.base.names import LABEL_MODES
from results.figures.base.palette import get_sample_color
from results.figures.base.particles import is_multi
from results.figures.base.per_ml import conc_meta_available
from results.figures.base.window import FORMAT, QUANTITIES
from utils.unit import units
from widget.unit_combo import UnitComboBox


class SettingsWindow(QDialog):
    """Half of the settings of a figure in boxes, with Apply, Done and Cancel.

    A figure gives the boxes of each half in :meth:`_add_format_boxes` and
    :meth:`_add_quantity_boxes`. A setting that is added with :meth:`_check`,
    :meth:`_choice`, :meth:`_number` or :meth:`_color` is shown and collected
    by its name, and so is a box with ``build()`` and ``collect()`` that is
    added with :meth:`_add`. Only the settings of the half that is open are
    changed.
    """

    preview_requested = Signal(dict)
    """The settings to draw the figure with while the window stays open."""

    TITLES = {FORMAT: "", QUANTITIES: ""}
    """Title of the window with each half of the settings."""

    DEFAULTS = {}
    """The settings of a new figure, for those that an older project does not have."""

    WIDTH = 480
    """Smallest width of the window."""

    def __init__(self, config, input_data, parent=None, scope=QUANTITIES):
        """Make the window.

        Args:
            config (dict): The settings as they are now.
            input_data (dict | None): The particles that the figure shows.
            parent (QWidget | None): The window of the figure.
            scope (str): ``FORMAT`` or ``QUANTITIES``.
        """
        super().__init__(parent)
        self._cfg = dict(config)
        self._input_data = input_data
        self._scope = scope
        self._fields = {}
        self._parts = []
        self._kinds = {}
        self.classifier = None
        self.setWindowTitle(self.TITLES[scope])
        self.setMinimumWidth(self.WIDTH)
        self._begin()
        self._build_ui()

    def _begin(self):
        """Keep what the figure needs for its boxes, before they are made."""

    # ── The window ─────────────────────────────────────────────────────

    def _build_ui(self):
        """Put the boxes on a page that scrolls, above the buttons."""
        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        page = QWidget()
        self._boxes = QVBoxLayout(page)
        scroll.setWidget(page)
        outer.addWidget(scroll)
        self._add_boxes()
        outer.addLayout(self._button_row())

    def _add_boxes(self):
        """Add the settings of the half that is open."""
        if self._scope == FORMAT:
            self._add_format_boxes()
        else:
            self._add_quantity_boxes()

    def _add_format_boxes(self):
        """Add the settings of how the figure looks."""

    def _add_quantity_boxes(self):
        """Add the settings of what the figure shows."""

    def _button_row(self):
        """The buttons below the settings.

        Returns:
            QHBoxLayout: The row with Apply, Done and Cancel.
        """
        row = QHBoxLayout()
        row.addStretch()
        for text, action in (("Apply", self._apply), ("Done", self.accept), ("Cancel", self.reject)):
            button = QPushButton(text)
            button.clicked.connect(action)
            row.addWidget(button)
        return row

    def _apply(self):
        """Draw the figure with the settings, and stay open."""
        self.preview_requested.emit(self.collect())

    def collect(self):
        """The settings that the user chose.

        Returns:
            dict: The settings to change, by their name.
        """
        chosen = {key: _value_of(field) for key, field in self._fields.items()}
        chosen.update({key: units.saved_for(chosen[key], kind) for key, kind in self._kinds.items()})
        for part in self._parts:
            chosen.update(part.collect())
        return chosen

    def collect_one(self, key):
        """What the user chose for one setting."""
        return _value_of(self._fields[key])

    def field(self, key):
        """The field of a setting, or None when it is in the other half."""
        return self._fields.get(key)

    # ── The boxes ──────────────────────────────────────────────────────

    def _box(self, title):
        """Add an empty box.

        Args:
            title (str): Its title.

        Returns:
            QFormLayout: Where its settings go.
        """
        box = QGroupBox(title.replace("&", "&&"))
        self._boxes.addWidget(box)
        return QFormLayout(box)

    def _add(self, part):
        """Add a box that figures share, such as the font or the names of the samples.

        Args:
            part: What has the box in ``build()`` and its settings in ``collect()``.

        Returns:
            The same *part*.
        """
        self._boxes.addWidget(part.build())
        self._parts.append(part)
        return part

    def _add_classifier(self, arity, disabled_roles=None):
        """Add how the groups of a Particle Classifier are shown.

        Args:
            arity (str): What the figure can show, a ``classifier_view.ARITY_…``.
            disabled_roles (dict | None): Ways that it cannot show them in, and why.
        """
        self.classifier = self._add(ClassifierBox(
            self._cfg, self._input_data, arity, disabled_roles=disabled_roles))

    def _sample_colors(self):
        """Add the names of the samples and their colours, when there are several."""
        if is_multi(self._input_data):
            self._add(SampleBox(self._cfg, self._input_data, colors={"sample_colors": "Color"},
                                default=lambda _, name, place: get_sample_color(name, place, {})))

    def _font_and_export(self):
        """Add the font, and how the figure is exported."""
        self._add(FontBox(self._cfg))
        self._add(ExportBox(self._cfg))

    @staticmethod
    def _only_with(choice, field, counts, reason):
        """Turn a field off while it does nothing for what is chosen in another one.

        Args:
            choice (QComboBox): The other field.
            field (QWidget): The field.
            counts (callable): Whether the field counts for the value of *choice*.
            reason (str): What is shown when the mouse is on the field that is off.
        """
        usual, form = field.toolTip(), field.parentWidget().layout()
        name = form.labelForField(field) if isinstance(form, QFormLayout) else None

        def follow():
            used = counts(choice.currentData() if choice.currentData() is not None else choice.currentText())
            for part in filter(None, (field, name)):
                part.setEnabled(used)
                part.setToolTip(usual if used else reason)

        choice.currentIndexChanged.connect(follow)
        follow()

    # ── The settings in a box ──────────────────────────────────────────

    def _value(self, key):
        """A setting as it is now, or as in a new figure."""
        return self._cfg.get(key, self.DEFAULTS.get(key))

    def _field(self, form, key, label, field, hint=""):
        """Add the field of a setting to a box."""
        if hint:
            field.setToolTip(hint)
        form.addRow(label, field)
        self._fields[key] = field
        return field

    def _check(self, form, key, label, hint=""):
        """Add a setting that is on or off.

        Args:
            form (QFormLayout): The box.
            key (str): Name of the setting.
            label (str): What stands next to it.
            hint (str): What it does, shown when the mouse is on it.

        Returns:
            QCheckBox: The field.
        """
        field = QCheckBox()
        field.setChecked(bool(self._value(key)))
        return self._field(form, key, label, field, hint)

    def _choice(self, form, key, label, options, hint="", quantities=False):
        """Add a setting that is one of several values.

        Args:
            form (QFormLayout): The box.
            key (str): Name of the setting.
            label (str): What stands next to it.
            options: The values, or a dictionary of the values and their labels.
            hint (str): What it does, shown when the mouse is on it.
            quantities (bool): Whether the values are kinds of data, which are
                shown in the units that the user chose.

        Returns:
            QComboBox: The field.
        """
        field = UnitComboBox() if quantities else QComboBox()
        if isinstance(options, dict):
            for value, text in options.items():
                field.addItem(text, value)
            field.setCurrentIndex(max(0, field.findData(self._value(key))))
        else:
            field.addItems(list(options))
            field.setCurrentText(str(self._value(key)))
        return self._field(form, key, label, field, hint)

    def _number(self, form, key, label, low, high, step=1, decimals=0, suffix="", at_lowest="", hint="", kind=None):
        """Add a setting that is a number.

        Args:
            form (QFormLayout): The box.
            key (str): Name of the setting.
            label (str): What stands next to it.
            low (float): The lowest value.
            high (float): The highest value.
            step (float): What an arrow of the field adds.
            decimals (int): Digits after the point; 0 for whole numbers.
            suffix (str): What stands behind the number, such as a unit.
            at_lowest (str): What is shown in place of the lowest value.
            hint (str): What it does, shown when the mouse is on it.
            kind (str | None): The kind of data that the number is of, when it
                is shown in the unit that the user chose.

        Returns:
            QSpinBox | QDoubleSpinBox: The field.
        """
        field = QDoubleSpinBox() if decimals else QSpinBox()
        if decimals:
            field.setDecimals(decimals)
        field.setRange(low, high)
        field.setSingleStep(step)
        field.setSuffix(suffix)
        field.setSpecialValueText(at_lowest)
        value = self._in_unit(key, kind) or 0
        field.setValue(float(value) if decimals else int(value))
        return self._field(form, key, label, field, hint)

    def _in_unit(self, key, kind):
        """A number in the unit that the user chose; the settings keep it in the unit it is stored in."""
        if kind is None:
            return self._value(key)
        self._kinds[key] = kind
        return units.setting_for(self._value(key), kind)

    def _color(self, form, key, label, hint=""):
        """Add a setting that is a colour.

        Args:
            form (QFormLayout): The box.
            key (str): Name of the setting.
            label (str): What stands next to it.
            hint (str): What it does, shown when the mouse is on it.

        Returns:
            ColorButton: The field.
        """
        return self._field(form, key, label, ColorButton(self._value(key)), hint)

    def _line(self, form, label, shown, name):
        """Add a line that is drawn over the data: whether it is there, its colour, style and width.

        Args:
            form (QFormLayout): The box.
            label (str): What stands next to it.
            shown (str): The setting for whether it is there.
            name (str): How its other settings begin, such as ``"median_line"``.
        """
        check, color = QCheckBox(), ColorButton(self._value(f"{name}_color"), title=f"{label.strip(':')} Color")
        check.setChecked(bool(self._value(shown)))
        style, width = QComboBox(), QSpinBox()
        style.addItems(LINE_STYLES)
        style.setCurrentText(str(self._value(f"{name}_style")))
        width.setRange(1, 5)
        width.setValue(int(self._value(f"{name}_width") or 2))
        width.setSuffix(" px")
        self._row(form, label, check, color, style, width)
        self._fields.update({shown: check, f"{name}_color": color, f"{name}_style": style, f"{name}_width": width})

    def _range(self, form, label, axis, decimals=4, kind=None):
        """Add from where to where an axis goes, unless it follows the data.

        Args:
            form (QFormLayout): The box.
            label (str): What stands next to it.
            axis (str): ``"x"`` or ``"y"``.
            decimals (int): Digits after the point.
            kind (str | None): See :meth:`_number`.
        """
        ends = QDoubleSpinBox(), QDoubleSpinBox()
        for end, name in zip(ends, ("min", "max")):
            end.setDecimals(decimals)
            end.setRange(-1e9, 1e9)
            end.setValue(float(self._in_unit(f"{axis}_{name}", kind) or 0))
            self._fields[f"{axis}_{name}"] = end
        auto = self._fields[f"auto_{axis}"] = QCheckBox("Auto")
        auto.toggled.connect(lambda on: [end.setEnabled(not on) for end in ends])
        auto.setChecked(bool(self._value(f"auto_{axis}")))
        self._row(form, label, ends[0], QLabel("to"), ends[1], auto)

    @staticmethod
    def _row(form, label, *widgets):
        """Add several fields next to each other."""
        row = QHBoxLayout()
        for widget in widgets:
            row.addWidget(widget)
        row.addStretch()
        form.addRow(label, row)

    def _add_axis_boxes(self, log_x="Log X:", log_y="Log Y:", decimals=4, kind=None, cut=True):
        """Add the kind and the range of both axes, and the part of the y axis that is left out.

        Args:
            log_x (str): What stands next to the setting for a logarithmic x
                axis, or empty for none.
            log_y (str): The same for the y axis.
            decimals (int): Digits after the point of the ranges.
            kind (str | None): The kind of data on the x axis, see :meth:`_number`.
            cut (bool): Whether the figure can leave out a part of the y axis.
        """
        box = self._box("Axes")
        if log_x:
            self._check(box, "log_x", log_x)
        log = self._check(box, "log_y", log_y) if log_y else None
        if "auto_x" in self.DEFAULTS:
            self._range(box, "X Range:", "x", decimals, kind)
        self._range(box, "Y Range:", "y", decimals)
        if cut:
            self._add(CutBox(self._cfg, log))

    def _frame(self, form):
        """Add whether the plots have a frame, and on which side the ticks are."""
        self._check(form, "show_box", "Figure Box (frame):")
        self._check(form, "ticks_inside", "Ticks Inside:", "Draw the axis ticks inside the plot instead of outside")

    def _grid(self, whole=1.0):
        """Add the box with the background and the lines of the grid.

        Args:
            whole (float): The strength of the strongest lines, 1 or 255.
        """
        box = self._box("Grid & Background")
        self._field(box, "bg_color", "Background:", ColorButton(self._value("bg_color") or "#FFFFFF"))
        self._check(box, "show_x_grid", "Show X Grid:")
        self._check(box, "show_y_grid", "Show Y Grid:")
        if whole == 1:
            self._number(box, "grid_alpha", "Grid Opacity:", 0.05, 1.0, step=0.05, decimals=2)
        else:
            self._number(box, "grid_alpha", f"Grid Opacity (0-{whole}):", 0, whole)

    def _statistics(self, form):
        """Add the lines at the median, the mean and the mode."""
        self._line(form, "Median Line:", "show_median_line", "median_line")
        self._line(form, "Mean Line:", "show_mean_line", "mean_line")
        self._line(form, "Mode Marker:", "show_mode_marker", "mode_line")

    def _band(self, form, options, label="Shaded Region:"):
        """Add the region that is shaded.

        Args:
            form (QFormLayout): The box.
            options: The regions, see :meth:`_choice`.
            label (str): What stands next to it.
        """
        kind = self._choice(form, "shade_type", label, options)
        color = ColorButton(self._value("shade_color"), title="Shade Color")
        strength = QDoubleSpinBox()
        strength.setRange(0.01, 1.0)
        strength.setSingleStep(0.05)
        strength.setValue(float(self._value("shade_alpha")))
        self._row(form, "Shade Color / \u03b1:", color, strength)
        self._fields.update({"shade_color": color, "shade_alpha": strength})
        if TYPED in options:
            for key, name in (("shade_min", "From:"), ("shade_max", "To:")):
                end = self._number(form, key, name, -1e9, 1e9, decimals=4)
                self._only_with(kind, end, lambda chosen: chosen == TYPED, f"For the {TYPED.lower()}")

    def _saturation(self, form):
        """Add whether the particles that saturate the detector are left out."""
        self._check(form, "filter_saturated", "Filter Saturated:", "Leave out particles with more counts of any isotope")
        self._number(form, "saturation_threshold", "Saturation Threshold:", 1, 99999999, step=1000, suffix=" counts")

    def _markers(self, form, largest=30):
        """Add how the dots look.

        Args:
            form (QFormLayout): The box.
            largest (int): The largest size.
        """
        self._number(form, "marker_size", "Marker Size:", 1, largest)
        self._number(form, "marker_alpha", "Marker Transparency:", 0.1, 1.0, step=0.1, decimals=1)

    def _limit(self, kind=None):
        """Add the box with the line at a detection limit that the user types.

        Args:
            kind (str | None): The kind of data that the limit is of, see :meth:`_number`.
        """
        box = self._box("Detection Limit")
        self._line(box, "Line:", "show_det_limit", "det_limit")
        self._number(box, "det_limit_value", "Value:", 0.0, 1e9, decimals=6, kind=kind)
        self._text(box, "det_limit_label", "Label:", empty="Auto  (e.g.  DL: 1.0)")

    def _outliers(self, form):
        """Add whether the lowest and highest values are left out."""
        self._check(form, "filter_outliers", "Filter Outliers:")
        self._number(form, "outlier_percentile", "Keep Below Percentile:", 90.0, 99.9, step=0.1, decimals=1)

    def _bins(self, form, low, high, step, decimals=2, kind=None):
        """Add the bins of a histogram.

        Args:
            form (QFormLayout): The box.
            low (float): The smallest width.
            high (float): The largest width.
            step (float): What an arrow of the field adds.
            decimals (int): Digits after the point.
            kind (str | None): The kind of data on the x axis, see :meth:`_number`.
        """
        self._number(form, "bin_width", "Bin Width:", low, high, step=step, decimals=decimals, kind=kind, hint=(
            "Width of each bin.\n"
            "Geometric: in powers of ten, such as 0.25 for four bins in each decade.\n"
            "Linear: in the unit of the x axis.\n"
            "All samples have the same bins, so that their bars can be compared."))
        self._choice(form, "bin_mode", "Bin Mode:", {"geometric": "Geometric", "linear": "Linear"}, hint=(
            "Geometric: the bins are even on a logarithmic x axis.\n"
            "Linear: the bins are even on a linear x axis.\n"
            "Both can be used with both kinds of axes."))

    def _count_unit(self, form):
        """Add whether the particles are counted, or given per mL of the sample.

        Args:
            form (QFormLayout): The box.
        """
        field = self._choice(form, "y_axis_unit", "Count Unit:", {"count": "Particle", "per_ml": "Particle per mL"})
        if not conc_meta_available(self._input_data):
            field.model().item(1).setEnabled(False)
            field.setCurrentIndex(0)
            form.addRow(note("Particle per mL requires Transport Rate calibration"))

    def _text(self, form, key, label, empty="", hint=""):
        """Add a setting that is a text.

        Args:
            form (QFormLayout): The box.
            key (str): Name of the setting.
            label (str): What stands next to it.
            empty (str): What is shown in the field while it is empty.
            hint (str): What it does, shown when the mouse is on it.

        Returns:
            QLineEdit: The field.
        """
        field = QLineEdit(str(self._value(key) or ""))
        field.setPlaceholderText(empty)
        return self._field(form, key, label, field, hint)

    def _label_modes(self, form):
        """Add the ways to write the isotopes."""
        return self._choice(form, "label_mode", "Isotope Label:", LABEL_MODES)


def _value_of(field):
    """What the user chose in a field."""
    if isinstance(field, QCheckBox):
        return field.isChecked()
    if isinstance(field, QComboBox):
        value = field.currentData()
        return field.currentText() if value is None else value
    if isinstance(field, ColorButton):
        return field.color
    if isinstance(field, QLineEdit):
        return field.text().strip()
    return field.value()
