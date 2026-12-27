"""The small windows in which the user changes a text or the background of a figure."""
from __future__ import annotations

from dataclasses import asdict

import pyqtgraph as pg
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QSpinBox,
)

from widget.page_window import ColorField, PageWindow, button
from widget.plot_settings import get_system_font_families
from widget.plot_text import TextStyle, write_axis_name, write_title


class _Editor(PageWindow):
    """A window with one card of fields, Cancel and Apply."""

    def __init__(self, title, plot, parent=None):
        super().__init__(title, parent=parent)
        self.plot_widget = plot
        self.setFixedWidth(400)
        self.form = QFormLayout()
        self.form.setHorizontalSpacing(12)
        self.form.setVerticalSpacing(8)
        self.form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        self.add_card().addLayout(self.form)
        apply = button("Apply", self.apply, "primaryBtn")
        apply.setDefault(True)
        self.add_buttons([], [button("Cancel", self.reject), apply])

    def _add_style(self, now):
        """Add the fields for a font, its size, style and colour.

        Args:
            now (TextStyle): What they show first.
        """
        self.font_combo = QComboBox()
        self.font_combo.addItems(get_system_font_families())
        if self.font_combo.findText(now.family) < 0:
            self.font_combo.insertItem(0, now.family)
        self.font_combo.setCurrentText(now.family)
        self.font_combo.setMaxVisibleItems(20)
        self.size_spin = QSpinBox()
        self.size_spin.setRange(6, 72)
        self.size_spin.setSuffix(" pt")
        self.size_spin.setValue(round(now.size))
        self.bold_check, self.italic_check = QCheckBox("Bold"), QCheckBox("Italic")
        self.bold_check.setChecked(now.bold)
        self.italic_check.setChecked(now.italic)
        self.color_field = ColorField(now.color, "Text Color")
        style = QHBoxLayout()
        style.addWidget(self.bold_check)
        style.addWidget(self.italic_check)
        style.addStretch(1)
        for text, field in (("Font", self.font_combo), ("Size", self.size_spin), ("Style", style),
                            ("Color", self.color_field)):
            self.form.addRow(text, field)

    def _style(self):
        """TextStyle: What the user chose."""
        return TextStyle(self.font_combo.currentText(), self.size_spin.value(), self.bold_check.isChecked(),
                         self.italic_check.isChecked(), self.color_field.color)

    def apply(self):
        """Change the figure and close the window."""
        self.accept()


class AxisLabelEditorDialog(_Editor):
    """Changes the name of an axis and its unit, and how the texts of the axis look."""

    def __init__(self, plot_widget, axis_name, parent=None):
        """Show what the axis has now.

        Args:
            plot_widget: Gives the plot with ``getPlotItem()``. What the user
                chooses is kept in its ``custom_axis_labels``.
            axis_name (str): ``"left"`` or ``"bottom"``.
            parent (QWidget | None): The window that it is shown over.
        """
        super().__init__("Vertical Axis" if axis_name == "left" else "Horizontal Axis", plot_widget, parent)
        self.axis_name = axis_name
        axis = plot_widget.getPlotItem().getAxis(axis_name)
        self.label_edit, self.units_edit = QLineEdit(axis.labelText or ""), QLineEdit(axis.labelUnits or "")
        self.form.addRow("Name", self.label_edit)
        self.form.addRow("Unit", self.units_edit)
        self._add_style(TextStyle.of_axis(axis, size=20, bold=True))

    def apply(self):
        """Write the name in the style, and give the figure what the user typed."""
        style, plot = self._style(), self.plot_widget.getPlotItem()
        text, units = self.label_edit.text().strip(), self.units_edit.text().strip() or None
        write_axis_name(plot, self.axis_name, text, style, units)
        axis = plot.getAxis(self.axis_name)
        axis.setStyle(tickFont=style.font(), tickTextOffset=10, tickLength=10)
        axis.setTextPen(QColor(style.color))
        axis.setPen(pg.mkPen(style.color, width=1))
        keep = (getattr(plot, "_axis_label_editor_options", None) or {}).get(self.axis_name, {}).get(
            "axis_apply_callback")
        if keep is not None:
            keep(text, units)
        self.plot_widget.custom_axis_labels[self.axis_name] = {"text": text, "units": units, **asdict(style)}
        self.accept()


class TitleEditorDialog(_Editor):
    """Changes the title of a figure."""

    def __init__(self, plot_widget, parent=None, text_only=False, title_apply_callback=None):
        """Show the title that the figure has now.

        Args:
            plot_widget: Gives the plot with ``getPlotItem()``.
            parent (QWidget | None): The window that it is shown over.
            text_only (bool): The style of the title is changed elsewhere.
            title_apply_callback (callable | None): Gets the new title.
        """
        super().__init__("Title", plot_widget, parent)
        self._keep = title_apply_callback
        self._text_only = text_only
        self.title_edit = QLineEdit(plot_widget.getPlotItem().titleLabel.text or "")
        self.form.addRow("Text", self.title_edit)
        if not text_only:
            self._add_style(TextStyle(size=20, bold=True))

    def apply(self):
        """Write the title, and give the figure what the user typed."""
        text = self.title_edit.text().strip()
        if self._keep is not None:
            self._keep(text)
        if not self._text_only:
            write_title(self.plot_widget.getPlotItem(), text, self._style())
        elif self._keep is None:
            self.plot_widget.getPlotItem().setTitle(text)
        self.accept()


class BackgroundEditorDialog(_Editor):
    """Changes the background of a figure and its grid."""

    def __init__(self, plot_widget, parent=None):
        """Show the background that the figure has now.

        Args:
            plot_widget: Gives the plot with ``getPlotItem()``, and has a background.
            parent (QWidget | None): The window that it is shown over.
        """
        super().__init__("Background and Grid", plot_widget, parent)
        self.color_field = ColorField(plot_widget.backgroundBrush().color().name(), "Background Color")
        self.show_x_grid, self.show_y_grid = QCheckBox("Vertical lines"), QCheckBox("Horizontal lines")
        self.form.addRow("Background", self.color_field)
        self.form.addRow("Grid", self.show_x_grid)
        self.form.addRow("", self.show_y_grid)

    @property
    def bg_color(self):
        """QColor: The background that the user chose."""
        return QColor(self.color_field.color)

    def apply(self):
        """Give the figure its background and its grid."""
        self.plot_widget.setBackground(self.bg_color)
        self.plot_widget.getPlotItem().showGrid(
            x=self.show_x_grid.isChecked(), y=self.show_y_grid.isChecked(), alpha=0.2)
        self.accept()
