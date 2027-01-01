"""The table with the detection settings of the samples in a Transport Rate window."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QTableWidget,
    QWidget,
)

from calibration_methods.te_common import fixed_item
from core.detection.settings import default_settings
from processing import detection_registry
from ui.widgets.no_wheel import NoWheelComboBox, NoWheelIntSpinBox, NoWheelSpinBox
from ui.widgets.tight_table import TightTable

WATERSHED = "1D Watershed"
"""The way to split peaks that uses the valley ratio."""

WINDOW_POINTS = 500, 100_000
"""Fewest and most points of the moving window for the background."""

COLUMNS = (
    ("Sample Name", 150, ""),
    ("Element", 120, ""),
    ("Detection Method", 130, ""),
    ("Manual Threshold", 120, ""),
    ("Min Points", 100, ""),
    ("Alpha", 100, ""),
    ("Sigma", 75, "Sigma for Compound Poisson LogNormal threshold calculation"),
    ("Iterative", 75, "Enable iterative background estimation (recommended)"),
    ("Window Size", 240, "Enable / set a custom rolling-window size for background estimation"),
    ("Integration Method", 140, "How particle counts are integrated (Background / Threshold / Midpoint)"),
    ("Split Method", 130, "Peak-splitting algorithm applied to overlapping particles"),
    ("Valley Ratio", 105, "Valley-to-peak ratio for 1D Watershed splitting (lower = fewer splits); "
                          "Auto Watershed (Dev new) sets the split itself"),
)
"""Title, width and tooltip of each column."""


class DetectionSettingsTable(QTableWidget):
    """A row for each sample, with the settings that its particles are detected with.

    The settings are dictionaries, with some of the names of
    :func:`core.detection.settings.default_settings`. A sample is told by the
    path of its run.
    """

    def __init__(self, parent=None):
        """Build the table, still without samples.

        Args:
            parent (QWidget | None): Parent widget.
        """
        super().__init__(0, len(COLUMNS), parent)
        self._editors = {}
        self._isotope = None
        self.setHorizontalHeaderLabels([title for title, _, _ in COLUMNS])
        for column, (_, width, tip) in enumerate(COLUMNS):
            self.setColumnWidth(column, width)
            self.horizontalHeaderItem(column).setToolTip(tip)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.setAlternatingRowColors(True)
        TightTable(self)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)

    def show_samples(self, runs, isotope):
        """Give each sample a row.

        The settings are the default ones, or those that the sample had for the
        same isotope before.

        Args:
            runs (list[Run]): The samples.
            isotope (Isotope): The chosen isotope.
        """
        before = self.settings() if isotope == self._isotope else {}
        self._isotope, self._editors = isotope, {}
        self.setRowCount(len(runs))
        for row, run in enumerate(runs):
            self.setItem(row, 0, fixed_item(run.name, run.path))
            self.setItem(row, 1, fixed_item(isotope.name))
            self._editors[run.path] = self._add_editors(row)
            self.change(run.path, {**default_settings(), **before.get(run.path, {})})

    def _add_editors(self, row):
        """Put the widgets of a row in the table.

        Returns:
            dict[str, QWidget]: The widget of each setting.
        """
        editors = _editors()
        window = QWidget()
        layout = QHBoxLayout(window)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(3)
        layout.addWidget(editors["use_window_size"])
        layout.addWidget(editors["window_size"])
        layout.addWidget(editors["follow_spikes"])
        cells = {**editors, "use_window_size": window}
        del cells["window_size"], cells["follow_spikes"]
        for column, widget in enumerate(cells.values(), 2):
            self.setCellWidget(row, column, widget)
        return editors

    def settings(self):
        """The settings of all samples.

        Returns:
            dict[str, dict]: Settings by the path of the sample.
        """
        return {path: self.settings_of(path) for path in self._editors}

    def settings_of(self, path):
        """The settings of a sample.

        Args:
            path (str): Path of its run.

        Returns:
            dict: The settings.
        """
        return {name: _value(editor) for name, editor in self._editors[path].items()}

    def change(self, path, settings):
        """Change settings of a sample.

        Args:
            path (str): Path of its run.
            settings (dict): The new values; other settings stay as they are.
        """
        for name, editor in self._editors[path].items():
            if settings.get(name) is not None:
                _set_value(editor, settings[name])

    def use_method(self, method):
        """Give all samples the same detection method.

        Args:
            method (str): Name of the method.
        """
        for path in self._editors:
            self.change(path, {"method": method})

    def chosen(self):
        """The sample whose row the user clicked.

        Returns:
            str | None: Path of its run.
        """
        item = self.item(self.currentRow(), 0)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def choose(self, path):
        """Select the row of a sample, when it has one.

        Args:
            path (str): Path of its run.
        """
        if path in self._editors:
            self.selectRow(list(self._editors).index(path))

    def remove(self, path):
        """Take out the row of a sample, when it has one.

        Args:
            path (str): Path of its run.
        """
        if path in self._editors:
            self.removeRow(list(self._editors).index(path))
            del self._editors[path]


def _editors():
    """New widgets for the settings of a sample.

    Returns:
        dict[str, QWidget]: By the name of the setting, in the order of the columns.
    """
    editors = {
        "method": _choice(detection_registry.selectable_labels()),
        "manual_threshold": _number(0.0, 1e9, 2, 1.0),
        "min_continuous": _whole(1, 50, 1),
        "alpha": _number(1e-8, 0.1, 8, 1e-6),
        "sigma": _number(0.01, 2.0, 3, 0.01,
                         "Sigma for Compound Poisson LogNormal threshold calculation.\n"
                         "Typical range: 0.3 – 0.8 depending on instrument noise."),
        "iterative": _check("Enable iterative background estimation.\nRecommended for most data sets."),
        "use_window_size": _check("Enable a custom rolling-window size for background estimation"),
        "window_size": _whole(*WINDOW_POINTS, 100, "Number of points used for the rolling background window"),
        "follow_spikes": _check("Give short spikes of the background a level of their own.\n"
                                "The rest of the run stays as it is.", "Spikes"),
        "integration_method": _choice(["Background", "Threshold", "Midpoint"],
                                      "How particle signal is integrated:\n"
                                      "  Background – subtract background level\n"
                                      "  Threshold  – subtract threshold level\n"
                                      "  Midpoint   – subtract midpoint level"),
        "split_method": _choice(["No Splitting", WATERSHED, "Auto Watershed (Dev new)"],
                                "Algorithm used to split overlapping peaks:\n"
                                "  No Splitting – keep merged peaks as-is\n"
                                "  1D Watershed – split at valleys between peaks\n"
                                "  Auto Watershed (Dev new) – split when the valley dip is larger than\n"
                                "    the counting noise, then share the counts with fitted peak shapes"),
        "valley_ratio": _number(0.01, 0.99, 2, 0.05,
                                "Valley-to-peak ratio for 1D Watershed splitting.\n"
                                "Lower = only split very deep valleys (fewer splits).\n"
                                "Higher = split shallower valleys (more splits).\n"
                                "Default: 0.50"),
    }
    threshold, size, valley = (editors[name] for name in ("manual_threshold", "window_size", "valley_ratio"))
    for editor in (threshold, size, valley):
        editor.setEnabled(False)
    editors["method"].currentTextChanged.connect(
        lambda text: threshold.setEnabled(detection_registry.get(text).is_manual))
    editors["use_window_size"].toggled.connect(lambda on: size.setEnabled(on))
    editors["split_method"].currentTextChanged.connect(lambda text: valley.setEnabled(text == WATERSHED))
    return editors


def _choice(texts, tip=""):
    box = NoWheelComboBox()
    box.addItems(texts)
    box.setToolTip(tip)
    return box


def _number(low, high, decimals, step, tip=""):
    box = NoWheelSpinBox()
    box.setRange(low, high)
    box.setDecimals(decimals)
    box.setSingleStep(step)
    box.setToolTip(tip)
    return box


def _whole(low, high, step, tip=""):
    box = NoWheelIntSpinBox()
    box.setRange(low, high)
    box.setSingleStep(step)
    box.setToolTip(tip)
    return box


def _check(tip, text=""):
    box = QCheckBox(text)
    box.setToolTip(tip)
    return box


def _value(editor):
    """What the user chose in a widget."""
    if isinstance(editor, QCheckBox):
        return editor.isChecked()
    return editor.currentText() if isinstance(editor, QComboBox) else editor.value()


def _set_value(editor, value):
    """Show a value in a widget."""
    if isinstance(editor, QCheckBox):
        editor.setChecked(bool(value))
    elif isinstance(editor, QComboBox):
        editor.setCurrentText(value)
    else:
        editor.setValue(value)
