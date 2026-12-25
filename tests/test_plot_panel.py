"""The plots of the open sample: the signal over time, the mean counts and the spectrum."""
from __future__ import annotations

import numpy as np
import pyqtgraph as pg
import pytest
from plotted import drawn, items, legend, view
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from app import detection
from app.results import mean_counts
from core.detection.points import highest_points, integrated_points
from core.model import ParticleTable
from tools.theme import theme
from ui.panels.count_plot import NO_DATA
from ui.panels.spectrum_plot import NO_SPECTRUM

pytestmark = pytest.mark.usefixtures("no_errors")

WHOLE_LEGEND = ["Background Level", "Detection Threshold", "Integrated points", "Peak Maximum"]


@pytest.fixture
def window(project_window):
    """Two detected samples, on the iron of the first one, in the light theme."""
    before = theme.palette.name
    theme.set_theme("light")
    project_window.detect_particles()
    yield project_window
    theme.set_theme(before)


def open_sample(window, number):
    window.on_sample_selected(window.sample_table.item(number, 0))


def forget(window, sample, name):
    """Make an isotope one that was never detected in a sample."""
    window.sample_detected_peaks[sample].pop(name)


def spectrum(window, height):
    """A spectrum with a peak for each isotope."""
    axis = np.linspace(20, 215, 60_000)
    masses = [isotope.mass for isotope in window.isotopes]
    return {"source": "tofwerk", "masses": axis, "single_ion_area": 1.0,
            "spectrum": sum(height * np.exp(-((axis - mass) / 0.05) ** 2) for mass in masses) + 5,
            "windows": [(mass - 0.3, mass + 0.3, mass) for mass in masses]}


def test_the_signal_and_its_peaks(window):
    """The line is the signal, and the points are those that the detection used."""
    plot, sample = window.plot_widget, window.current_sample
    time = window.time_array
    signal = window.data[window.find_closest_isotope(55.9349)]
    peaks = window.detected_peaks["56Fe"]
    levels = window.element_thresholds[sample]["56Fe"]
    assert legend(plot) == ["Mass ⁵⁶Fe", *WHOLE_LEGEND]
    x, y = drawn(plot, "Mass ⁵⁶Fe")
    assert np.interp(time, x, y) == pytest.approx(signal)
    assert drawn(plot, "Detection Threshold")[1].tolist() == [levels["threshold"]] * 2
    for name, points in (("Peak Maximum", highest_points(signal, peaks)),
                         ("Integrated points", integrated_points(
                             signal, peaks, levels["background"], levels["threshold"]))):
        x, y = drawn(plot, name)
        assert len(points) and np.array_equal(x, time[points]) and np.array_equal(y, signal[points])


def test_a_signal_that_is_not_detected_yet(window):
    """Only the signal is shown, also in place of a particle."""
    plot = window.plot_widget
    window.results_panel.particles_tab.setChecked(True)
    window.results_panel.particles_table.selectRow(0)
    assert plot.shows_particle
    forget(window, window.current_sample, "56Fe")
    window.results_panel.peaks_tab.setChecked(True)
    assert legend(plot) == ["Raw Signal ⁵⁶Fe"] and not plot.shows_particle


def test_the_zoom_stays_until_a_sample_is_new(window):
    """Another isotope or a known sample keeps it, a new sample is shown as a whole."""
    plot = window.plot_widget
    part = [[0.01, 0.02], [0.0, 30.0]]
    plot.setXRange(*part[0], padding=0)
    plot.setYRange(*part[1], padding=0)
    window.open_isotope_named("197Au")
    assert view(plot) == part
    assert window.samples.names()[1] not in window._view_fitted_samples
    open_sample(window, 1)
    assert view(plot)[0][1] > window.time_array[-1]
    plot.setXRange(*part[0], padding=0)
    plot.setYRange(*part[1], padding=0)
    open_sample(window, 0)
    assert view(plot) == part


def test_a_chosen_peak_is_shown_until_another_isotope_is_opened(window):
    """The view stays at the peak, to compare the isotopes there."""
    plot, table = window.plot_widget, window.results_panel.peaks_table
    table.selectRow(2)
    start, end = table.cell_value(2, 0), table.cell_value(2, 1)
    x, _ = drawn(plot, "Highlighted Peak")
    assert (x[0], x[-1]) == (start, end)
    across, _ = view(plot)
    assert across[0] < start and end < across[1]
    table.selectRow(5)
    assert legend(plot).count("Highlighted Peak") == 1
    peak = view(plot)
    window.open_isotope_named("197Au")
    assert drawn(plot, "Highlighted Peak") is None and view(plot) == peak
    assert table.selected_row() == 5
    window.results_panel.particles_tab.setChecked(True)
    window.results_panel.peaks_tab.setChecked(True)
    assert drawn(plot, "Highlighted Peak")[0][0] == table.cell_value(5, 0)


def show_one_particle(window, *names):
    """Show a particle that has the first two peaks of some isotopes, and return it."""
    time = window.time_array
    peaks = [peak for name in names for peak in window.detected_peaks[name][:2]]
    window.sample_particle_data[window.current_sample] = ParticleTable.from_dicts([{
        "start_time": float(min(time[peak["left_idx"]] for peak in peaks)),
        "end_time": float(max(time[peak["right_idx"]] for peak in peaks)),
        "elements": {name: sum(peak["total_counts"] for peak in window.detected_peaks[name][:2])
                     for name in names}}])
    panel = window.results_panel
    panel.particles_tab.setChecked(True)
    panel.show_particles()
    panel.particles_table.clearSelection()
    panel.particles_table.selectRow(0)
    return panel.particles_table


def texts(plot):
    """What the user can read at the highest point of each peak of a particle."""
    return [text for item in items(plot, pg.ScatterPlotItem) if item.opts["hoverable"]
            for text in item.data["data"]]


def test_a_particle_shows_its_isotopes_and_what_each_peak_is(window):
    """Two peaks of one isotope each say their own height."""
    plot = window.plot_widget
    peaks = window.detected_peaks["56Fe"][:2]
    show_one_particle(window, "56Fe")
    assert [name.split(" (")[0] for name in legend(plot)] == ["⁵⁶Fe"]
    heights = [f"Peak Height: {peak['max_height']:.0f} counts" for peak in peaks]
    found = texts(plot)
    assert [text.splitlines()[1] for text in found][:2] == heights
    assert found[0].startswith("Element: ⁵⁶Fe\n")


def test_a_particle_with_a_threshold_that_changes_over_time(window):
    """A detection window gives each point its own background and threshold."""
    sample = window.current_sample
    for name in ("56Fe", "197Au"):
        detection.change_settings(window, sample, name, {"use_window_size": True, "window_size": 500})
    window.detect_particles()
    levels = window.element_thresholds[sample]["56Fe"]
    assert np.ndim(levels["threshold"]) == 1
    show_one_particle(window, "56Fe", "197Au")
    assert len(legend(window.plot_widget)) == 2
    top = highest_points(window.data[window.find_closest_isotope(55.9349)],
                         window.detected_peaks["56Fe"][:1])[0]
    assert f"Threshold: {levels['threshold'][top]:.1f} counts" in texts(window.plot_widget)[0]


def test_the_edges_of_a_particle_follow_the_theme(window):
    """Also when the theme changes while another view is shown."""
    plot = window.plot_widget
    show_one_particle(window, "56Fe")
    window.plot_panel.show_view("count")
    theme.set_theme("dark")
    window.plot_panel.show_view("time")
    edges = [line for line in items(plot, pg.InfiniteLine)
             if line.pen.style() == Qt.PenStyle.DashLine]
    assert len(edges) == 2
    assert {line.pen.color().name() for line in edges} == {theme.palette.plot_fg.lower()}


def test_own_styles_stay_when_the_plot_is_drawn_again(window):
    """The colours, sizes and symbols that the user chose in the dialogs of the plot."""
    from widget.custom_plot_widget import ScatterEditorDialog
    plot = window.plot_widget
    for name in ("Integrated points", "Peak Maximum"):
        item = next(i for i in items(plot, pg.ScatterPlotItem) if i.opts["name"] == name)
        dialog = ScatterEditorDialog(item, plot)
        dialog.symbol_combo.setCurrentText("Star")
        dialog.size_spin.setValue(15)
        dialog._apply()
    window.open_isotope_named("197Au")
    points = items(plot, pg.ScatterPlotItem)
    assert [(i.opts["name"], i.opts["symbol"], i.opts["size"]) for i in points] == [
        ("Integrated points", "star", 15), ("Peak Maximum", "star", 15)]


def bars(window):
    return {bar["label"]: bar["height"] for bar in window.plot_panel.count_plot._bar_meta}


def test_the_mean_counts_are_those_of_the_open_sample(window):
    """Also when the sample is not detected yet."""
    window.plot_panel.show_view("count")
    names = window.samples.names()
    for number in (1, 0):
        for isotope in window.isotopes:
            forget(window, names[number], isotope.name)
        open_sample(window, number)
        assert bars(window) == {isotope.name: mean for isotope, mean, _ in
                                mean_counts(window, names[number])}
    axis = window.plot_panel.count_plot.getAxis("bottom")
    assert [text for _, text in axis._tickLevels[0]] == ["⁴⁸Ti", "⁵⁶Fe", "¹⁹⁷Au"]


def test_a_bar_keeps_the_colour_that_the_user_gave_it(window):
    window.plot_panel.show_view("count")
    plot = window.plot_panel.count_plot
    plot._bar_meta[1]["color"] = "#123456"
    window.open_isotope_named("197Au")
    assert [bar["color"] == "#123456" for bar in plot._bar_meta] == [False, True, False]


def test_the_spectrum_of_the_open_sample(window):
    """Each sample has its own, and one that has none says so."""
    first, second = window.samples.names()
    window.sample_raw_spectrum[first] = spectrum(window, 900)
    window.plot_panel.show_view("spectrum")
    plot = window.plot_panel.spectrum_plot
    assert plot._y.max() == pytest.approx(905, abs=1)
    window.sample_raw_spectrum[first] = spectrum(window, 300)
    window.open_isotope_named("197Au")
    assert plot._y.max() == pytest.approx(305, abs=1)
    assert plot._target == window.isotope_named("197Au").mass
    window._raw_spectrum_missing.add(second)
    open_sample(window, 1)
    assert plot._message.isVisible()
    assert plot._message.toPlainText().split() == NO_SPECTRUM.split()


@pytest.mark.parametrize("shown", ["time", "count", "spectrum"])
def test_nothing_is_left_of_samples_that_were_removed(window, monkeypatch, shown):
    """Whatever view was open."""
    for kind in ("question", "information"):
        monkeypatch.setattr(QMessageBox, kind, lambda *a: QMessageBox.StandardButton.Yes)
    window.sample_raw_spectrum[window.current_sample] = spectrum(window, 900)
    window.plot_panel.show_view(shown)
    window.remove_all_samples()
    panel = window.plot_panel
    assert legend(panel.signal_plot) == [] and bars(window) == {}
    if shown == "count":
        text, = items(panel.count_plot, pg.TextItem)
        assert text.toPlainText() == NO_DATA
    if shown == "spectrum":
        assert panel.spectrum_plot._y is None and panel.spectrum_plot._message.isVisible()


def test_the_buttons_choose_the_view(window):
    """One is down at a time, also when it is clicked again."""
    panel = window.plot_panel
    window.show()
    QApplication.processEvents()
    for view_name in ("count", "count", "spectrum", "time"):
        panel.view_buttons[view_name].click()
        assert panel.view == view_name
        assert [name for name, button in panel.view_buttons.items() if button.isChecked()] == [view_name]
        assert [name for name, plot in panel._plots.items() if plot.isVisible()] == [view_name]


def test_the_picker_above_the_plot(window):
    """It opens the next isotope, in the detection settings too."""
    picker = window.element_picker
    names = [isotope.name for isotope in sorted(window.isotopes)]
    assert picker.current_key() == "56Fe"
    picker._step(1)
    following = names[names.index("56Fe") + 1]
    assert window.open_isotope.name == picker.current_key() == following
    assert window.parameters_table.currentRow() == window.parameters_table.row_of(following)
