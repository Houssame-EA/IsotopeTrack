"""The decimals and the notation of the Settings, in the tables and the figures."""
from __future__ import annotations

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication
from test_figure_base import open_figure

from results.figures.base.names import Renderer, chosen_number, short_number
from results.figures.base.per_ml import format_per_ml
from ui.dialogs.settings_dialog import SettingsWindow
from utils import notation
from utils.unit import ExportUnits, units

SCIENTIFIC = ExportUnits(number_format="scientific")
ONE_DECIMAL = ExportUnits(mass_decimals=1, counts_decimals=1)


@pytest.fixture(autouse=True)
def app():
    """The running QApplication, created if needed."""
    return QApplication.instance() or QApplication([])


def test_what_follows_the_notation():
    kinds = {name: notation.kind_of_name(name) for name in (
        "Counts", "Signal [cps]", "Particles/mL", "Element Mass (fg)", "56Fe · Element Moles (fmol)",
        "Concentration [ppb]", "Number of Particles", "Time (s)", "Element Mass %", "Counts (%)", "", None)}
    assert list(kinds.values()) == ["counts", "counts", "counts", "mass", "moles", "concentration"] + [None] * 6
    units.set(ExportUnits(mass_unit="pg"))
    assert notation.kind_of_name("Element Mass (pg)") == "mass"


def test_the_numbers_at_an_axis():
    assert notation.tick_texts([0, 100, 200, 1000, 1100], 100) == ["0", "1×10²", "2×10²", "1.0×10³", "1.1×10³"]
    assert notation.tick_texts([0, 0.5, 1, 1.5], 0.5) == ["0", "5×10⁻¹", "1.0", "1.5"]
    assert notation.tick_texts([-0.025], 0.005) == ["-2.5×10⁻²"]
    assert notation.tick_texts([250, 500, 1000, 1250], 250) == ["2.5×10²", "5×10²", "1.0×10³", "1.25×10³"]


def test_a_number_in_a_figure():
    assert chosen_number(1234.5, "mass", "usual") == "usual" and short_number(1234.5, "mass") == "1,230"
    units.set(ONE_DECIMAL)
    assert short_number(1234.56, "mass") == "1234.6" and short_number(1234.56, "moles") == "1,230"
    units.set(SCIENTIFIC)
    assert chosen_number(0.001234, "mass", "", Renderer.HTML) == "1.23×10<sup>\u22123</sup>"
    assert chosen_number(1234.5, "mass", "") == r"1.23 $\times$ 10$^{3}$"
    assert chosen_number(1234.5, None, "usual") == "usual" and chosen_number(0, "mass", "") == "0"
    assert chosen_number(5.094, "mass", "") == "5.09"


def test_particles_per_ml_have_a_power_of_ten_in_every_notation():
    assert format_per_ml(9.999e6) == "1.00×10<sup>7</sup>"
    units.set(ExportUnits(number_format="scientific", counts_decimals=1))
    assert format_per_ml(9.12e6) == "9.1×10<sup>6</sup>"


def ticks(plot, side):
    """The numbers at the axis of a plot."""
    axis = plot.getAxis(side)
    low, high = axis.range
    spacing, values = axis.tickValues(low, high, 300)[0]
    return [getattr(text, "html", text) for text in axis.tickStrings(values, 1.0, spacing)]


def test_the_axes_of_the_figures():
    """The masses follow the notation, and the number of particles does not."""
    units.set(SCIENTIFIC)
    window = open_figure("histogram_plot", data_type_display="Element Mass (fg)", log_x=False)
    plot = window.pw.plots()[0]
    assert any("<sup>" in text for text in ticks(plot, "bottom"))
    assert not any("<sup>" in text for text in ticks(plot, "left"))
    window.close()


def test_the_numbers_in_a_heatmap():
    window = open_figure("heatmap_plot", data_type_display="Element Mass (fg)", show_numbers=True)
    units.set(ExportUnits(mass_decimals=3))
    from results.figures.heatmap.data import number_text, spread_text
    assert number_text(1234.5, "mass") == "1234.500" and number_text(1234.5) == "1234"
    assert spread_text(np.array([1.0, 3.0]), "SD", "mass") == "\n± 1.000"
    assert spread_text(np.array([1.0, 3.0]), "CV (%)", "mass") == "\n(50%)"
    window.close()


def test_the_results_of_the_main_window(project_window):
    """A new choice changes the open tables at once."""
    project_window.detect_particles()
    table = project_window.results_panel.peaks_table
    before = [table.model().index(0, column).data() for column in range(5)]
    units.set(ExportUnits(counts_decimals=2))
    after = [table.model().index(0, column).data() for column in range(5)]
    assert all(len(text.split(".")[1]) == 2 for text in after[2:4])
    assert (after[:2], after[4]) == (before[:2], before[4])
    units.set(SCIENTIFIC)
    assert "e+" in table.model().index(0, 2).data()
    assert "e+" in project_window.summary_panel.label.text()


def test_the_page_of_the_settings():
    """The fields follow the choice, and "Reset" leaves the decimals to the app again."""
    window = SettingsWindow()
    fields = window._unit_decimals
    assert {field.text() for field in fields.values()} == {"Automatic"}
    fields["mass"].setValue(3)
    window._format_combo.setCurrentIndex(1)
    window._commit_units()
    assert units.current == ExportUnits(mass_decimals=3, number_format="scientific")
    assert window._preview_values["mass"].text() == "1.234e+03 fg"
    window._load_units(ExportUnits(), commit=True)
    assert units.current == ExportUnits() and window._preview_values["mass"].text() == "1234.5 fg"
    window.close()


def test_the_unit_of_an_axis_is_that_of_the_settings():
    """The window for the name of an axis has no unit; a unit of the figure stays with its axis."""
    from results.figures.base.editors import AxisLabelEditorDialog
    units.set(ExportUnits(mass_unit="pg"))
    window = open_figure("histogram_plot", data_type_display="Element Mass (fg)")
    plot = window.pw.plots()[0]
    plot.setLabel("bottom", "Mass", units="pg")

    class Area:
        """What the window needs of the drawing area."""

        custom_axis_labels = {}
        getPlotItem = staticmethod(lambda: plot)

    plot._axis_label_editor_options = {}
    dialog = AxisLabelEditorDialog(Area, "bottom", window)
    names = [dialog.form.itemAt(row, dialog.form.ItemRole.LabelRole) for row in range(dialog.form.rowCount())]
    assert "Unit" not in [item.widget().text() for item in names if item]
    dialog.label_edit.setText("Iron")
    dialog.apply()
    axis = plot.getAxis("bottom")
    assert (axis.labelText, axis.labelUnits) == ("Iron", "pg") and Area.custom_axis_labels["bottom"]["units"] == "fg"
    window.close()
