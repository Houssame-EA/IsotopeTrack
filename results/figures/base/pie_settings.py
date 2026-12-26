"""The settings that all figures with pies have."""

from PySide6.QtWidgets import QDoubleSpinBox, QGridLayout, QGroupBox, QLabel

from results.figures.base.boxes import ColorButton
from results.figures.base.settings import SettingsWindow

LINE_STYLES = {"-": "Solid", "--": "Dashed", "-.": "Dash-dot", ":": "Dotted"}

LEGEND_PLACES = ("best", "upper right", "upper left", "lower left", "lower right", "center left", "center right",
                 "lower center", "upper center", "center")


class PieSettings(SettingsWindow):
    """The settings of a figure with pies."""

    def _add_pie_boxes(self):
        """Add how the pies, their labels and the legend look."""
        box = self._box("Pie / Donut Style")
        self._check(box, "donut", "Donut Mode:")
        self._number(box, "donut_hole_size", "Hole Size:", 0.10, 0.85, step=0.05, decimals=2)
        self._text(box, "donut_center_text", "Centre Label:", empty="e.g.  n = 250")
        self._number(box, "start_angle", "Start Angle:", 0, 360, step=5, suffix="°")
        self._check(box, "shadow", "Shadow:")
        self._color(box, "edge_color", "Edge Colour:")
        self._number(box, "edge_width", "Edge Width:", 0.0, 5.0, step=0.5, decimals=1)
        box = self._box("Labels && Connection Lines")
        self._number(box, "label_distance", "Label Distance:", 1.0, 2.5, step=0.05, decimals=2)
        self._check(box, "label_bbox", "Label Background Box:")
        self._check(box, "show_connection_lines", "Show Connection Lines:")
        self._choice(box, "connection_line_style", "Line Style:", LINE_STYLES)
        self._color(box, "connection_line_color", "Line Colour:")
        box = self._box("Legend")
        self._check(box, "legend_show", "Show Legend:")
        self._choice(box, "legend_position", "Position:", LEGEND_PLACES, hint=(
            "The legend stands beside, above or below the pies, on the chosen side."))


class SliceBox:
    """The colour of each slice, and how far it stands out of the pie.

    Only what the user changes is kept, so that the rest follows the figure.

    Args:
        config (dict): The settings of the figure.
        slices (dict): What the slices stand for → the colour that each has
            unless the user chooses one.
        colors (str): The setting that keeps the chosen colours.
        title (str): Title of the box.
        heading (str): What the slices stand for, above their names.
    """

    def __init__(self, config, slices, colors, title, heading):
        self._config, self._slices, self._setting = config, slices, colors
        self._title, self._heading = title, heading
        self._buttons, self._steps = {}, {}

    def build(self):
        """Make the box, with a row for each slice."""
        box = QGroupBox(self._title)
        grid = QGridLayout(box)
        grid.setColumnStretch(0, 1)
        for column, text in enumerate((self._heading, "Colour", "Explode")):
            grid.addWidget(QLabel(f"<b>{text}</b>"), 0, column)
        for row, (key, usual) in enumerate(self._slices.items(), start=1):
            name = QLabel(key if len(key) <= 40 else f"{key[:38]}…")
            name.setToolTip(key)
            button = self._buttons[key] = ColorButton(self._chosen(self._setting).get(key, usual))
            step = self._steps[key] = QDoubleSpinBox()
            step.setRange(0.0, 0.30)
            step.setSingleStep(0.02)
            step.setValue(self._chosen("explode").get(key, 0.0))
            for column, field in enumerate((name, button, step)):
                grid.addWidget(field, row, column)
        return box

    def _chosen(self, setting):
        """What the user chose for the slices, by what they stand for."""
        return dict(self._config.get(setting) or {})

    def collect(self):
        """The colours and distances that the user chose."""
        colors, out = self._chosen(self._setting), self._chosen("explode")
        for key, usual in self._slices.items():
            colors.pop(key, None)
            out.pop(key, None)
            if self._buttons[key].color != usual:
                colors[key] = self._buttons[key].color
            if self._steps[key].value():
                out[key] = self._steps[key].value()
        return {self._setting: colors, "explode": out}
