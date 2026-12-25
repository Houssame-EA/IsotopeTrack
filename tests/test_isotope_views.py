"""The main window shows the isotope that was chosen, in each of its views."""
from __future__ import annotations

import numpy as np
import pytest
from plotted import drawn, legend

from core.model import Isotope, ParticleTable


def test_the_name_of_an_isotope_on_a_plot():
    assert Isotope(106.905, "Ag").superscript == "¹⁰⁷Ag"
    assert Isotope.named("56Fe").superscript == "⁵⁶Fe"


def test_a_click_opens_the_isotope(project_window):
    """Its element, its mass and its own signal."""
    window = project_window
    assert window.parameters_table.rowCount() == len(window.isotopes)
    for row in range(window.parameters_table.rowCount()):
        window.parameters_table_clicked(row, 0)
        isotope = window.isotope_named(window.parameters_table.item(row, 0).text())
        assert window.open_isotope == isotope
        assert legend(window.plot_widget)[0] == f"Mass {isotope.superscript}"
    assert window.isotope_named("999Xx") is None


def test_a_chosen_particle_is_highlighted(project_window):
    """The part of the signal between its start and its end, or next to its only point."""
    window = project_window
    table = window.results_panel.peaks_table
    window.parameters_table_clicked(window.parameters_table.currentRow(), 0)
    table.selectRow(2)
    start, end = (float(table.cell_value(2, column)) for column in (0, 1))
    times, _ = drawn(window.plot_widget, "Highlighted Peak")
    step = 1.01 * (window.time_array[1] - window.time_array[0])
    assert abs(times[0] - start) <= step and abs(times[-1] - end) <= step


def test_a_particle_of_several_isotopes_shows_them_all(project_window):
    """One curve for each isotope that it has, with its counts."""
    window = project_window
    window.sample_particle_data[window.current_sample] = ParticleTable.from_dicts([
        {"start_time": 0.1, "end_time": 0.102, "elements": {"48Ti": 30.0}},
        {"start_time": 0.2, "end_time": 0.203, "elements": {"56Fe": 80.0, "197Au": 41.0}}])
    window.results_panel.particles_tab.setChecked(True)
    window.results_panel.particles_table.selectRow(1)
    assert legend(window.plot_widget) == ["⁵⁶Fe (80 counts)", "¹⁹⁷Au (41 counts)"]


@pytest.mark.parametrize("name", ["56Fe", "197Au"])
def test_the_spectrum_view_names_the_isotope(project_window, name):
    """And looks for what interferes with it."""
    window = project_window
    axis = np.linspace(20, 215, 60_000)
    masses = [isotope.mass for isotope in window.isotopes]
    window.sample_raw_spectrum[window.current_sample] = {
        "source": "tofwerk", "masses": axis, "single_ion_area": 1.0,
        "spectrum": sum(2000 * np.exp(-((axis - mass) / 0.05) ** 2) for mass in masses) + 5,
        "windows": [(mass - 0.3, mass + 0.3, mass) for mass in masses]}
    window.open_isotope_named(name)
    window.plot_panel.show_view("spectrum")
    plot = window.plot_panel.spectrum_plot
    isotope = window.isotope_named(name)
    assert plot._target == isotope.mass
    assert plot._info_rows[0] == ("Isotope", isotope.superscript, False)
    assert plot._info_rows[1] == ("Peak in window", "yes", False)
    assert len(plot._info_rows) > 2
