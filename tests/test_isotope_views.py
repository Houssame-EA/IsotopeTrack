"""The main window shows the isotope that was chosen, in each of its views."""
from __future__ import annotations

import numpy as np
import pytest

from core.model import ParticleTable
from mainwindow import superscript_mass


def shown(window):
    """Names of the curves on the signal plot.

    Args:
        window (MainWindow): The main window.

    Returns:
        list[str]: In the order of the legend.
    """
    return [label.text for _, label in window.plot_widget.getPlotItem().legend.items]


def test_a_click_opens_the_isotope(project_window):
    """Its element, its mass and its own signal."""
    window = project_window
    assert window.parameters_table.rowCount() == len(window.isotopes)
    for row in range(window.parameters_table.rowCount()):
        window.parameters_table_clicked(row, 0)
        isotope = window.isotope_named(window.parameters_table.item(row, 0).text())
        assert (window.current_element, window.current_isotope) == isotope.pair
        assert shown(window)[0] == f"Mass {superscript_mass(isotope.name)}"
    assert window.isotope_named("999Xx") is None


def test_a_chosen_particle_is_highlighted(project_window):
    """The part of the signal between its start and its end."""
    window = project_window
    window.show_element_results_checkbox.setChecked(True)
    window.parameters_table_clicked(window.parameters_table.currentRow(), 0)
    window.results_table.selectRow(2)
    window.highlight_selected_particle()
    curve = next(item for item in window.plot_widget.getPlotItem().listDataItems()
                 if item.name() == "Highlighted Peak")
    start, end = (float(window.results_table.cell_value(2, col)) for col in (1, 2))
    times, _ = curve.getData()
    step = window.time_array[1] - window.time_array[0]
    assert abs(times[0] - start) <= step and abs(times[-1] - end) <= step


def test_a_particle_of_several_isotopes_shows_them_all(project_window):
    """One curve for each isotope that it has, with its counts."""
    window = project_window
    window.multi_element_particles = ParticleTable.from_dicts([
        {"start_time": 0.1, "end_time": 0.102, "elements": {"48Ti": 30.0}},
        {"start_time": 0.2, "end_time": 0.203, "elements": {"56Fe": 80.0, "197Au": 41.0}}])
    window.show_particle_results_checkbox.setChecked(True)
    window.update_multi_element_table()
    window.multi_element_table.selectRow(1)
    window.highlight_multi_element_particle()
    assert shown(window) == ["⁵⁶Fe (80 counts)", "¹⁹⁷Au (41 counts)"]


@pytest.mark.parametrize("name", ["56Fe", "197Au"])
def test_the_spectrum_view_names_the_isotope(project_window, name):
    """And looks for what interferes with it."""
    window = project_window
    axis = np.linspace(20, 215, 60_000)
    masses = [isotope.mass for isotope in window.isotopes]
    window._raw_spectrum_for = lambda sample: {
        "source": "tofwerk", "masses": axis, "single_ion_area": 1.0,
        "spectrum": sum(2000 * np.exp(-((axis - mass) / 0.05) ** 2) for mass in masses) + 5,
        "windows": [(mass - 0.3, mass + 0.3, mass) for mass in masses]}
    names = [window.parameters_table.item(r, 0).text()
             for r in range(window.parameters_table.rowCount())]
    window.parameters_table_clicked(names.index(name), 0)
    window.switch_plot_view("spectrum")
    plot = window._spec_plot
    assert plot._target == window.isotope_named(name).mass
    assert plot._info_rows[0] == ("Isotope", superscript_mass(name), False)
    assert plot._info_rows[1] == ("Peak in window", "yes", False)
    assert len(plot._info_rows) > 2


def test_the_sigma_of_one_isotope(project_window):
    """Only that isotope gets it, and waits for a new detection."""
    window = project_window
    sample = window.current_sample
    names = [window.parameters_table.item(r, 0).text()
             for r in range(window.parameters_table.rowCount())]
    before = {key: values["sigma"] for key, values in window.sample_parameters[sample].items()}
    states = dict(window.detection_states.get(sample, {}))
    window.parameters_table.set_row_field(names.index("197Au"), "sigma", 0.71)
    window._on_per_element_sigma_changed(names.index("197Au"), 0.71)
    after = {key: values["sigma"] for key, values in window.sample_parameters[sample].items()}
    gold = window.isotope_named("197Au").key
    assert after == {**before, gold: 0.71}
    assert window.detection_states[sample] == {**states, gold: "changed"}
